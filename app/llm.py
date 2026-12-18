"""Abstraction du fournisseur LLM.

- OllamaProvider : modèle local via l'API HTTP d'Ollama (chat + embeddings).
- MockProvider   : fournisseur déterministe sans réseau, utilisé pour les tests
                   automatisés, la CI et les démonstrations hors ligne.
Le reste de l'application ne dépend que de l'interface `LLMProvider`.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Protocol

import httpx

from .config import settings


class LLMError(RuntimeError):
    """Erreur côté LLM (service indisponible, délai dépassé, réponse invalide)."""


class LLMProvider(Protocol):
    name: str

    def chat(self, messages: list[dict], json_mode: bool = False, temperature: float | None = None) -> str: ...
    def embed(self, texts: list[str], kind: str = "document") -> list[list[float]]: ...
    def health(self) -> dict: ...


# ---------------------------------------------------------------------------
# Ollama
# ---------------------------------------------------------------------------
class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str | None = None, chat_model: str | None = None, embed_model: str | None = None):
        self.base_url = (base_url or settings.ollama_url).rstrip("/")
        self.chat_model = chat_model or settings.chat_model
        self.embed_model = embed_model or settings.embed_model
        self.client = httpx.Client(timeout=settings.llm_timeout)

    def chat(self, messages, json_mode=False, temperature=None) -> str:
        payload = {
            "model": self.chat_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": settings.temperature if temperature is None else temperature},
        }
        if json_mode:
            payload["format"] = "json"
        try:
            r = self.client.post(f"{self.base_url}/api/chat", json=payload)
            r.raise_for_status()
            return r.json()["message"]["content"]
        except httpx.TimeoutException as e:
            raise LLMError("Le modèle a mis trop de temps à répondre.") from e
        except httpx.HTTPError as e:
            raise LLMError(f"Service LLM indisponible ({e.__class__.__name__}).") from e
        except (KeyError, ValueError) as e:
            raise LLMError("Réponse du LLM illisible.") from e

    def embed(self, texts, kind="document"):
        # v1.4 : nomic-embed-text est entraîné avec des préfixes de tâche ; sans eux, la recherche se dégrade.
        if "nomic" in self.embed_model:
            prefix = "search_query: " if kind == "query" else "search_document: "
            texts = [prefix + t for t in texts]
        try:
            r = self.client.post(f"{self.base_url}/api/embed", json={"model": self.embed_model, "input": texts})
            r.raise_for_status()
            return r.json()["embeddings"]
        except httpx.HTTPError as e:
            raise LLMError(f"Service d'embeddings indisponible ({e.__class__.__name__}).") from e

    def health(self) -> dict:
        try:
            r = self.client.get(f"{self.base_url}/api/tags", timeout=5)
            r.raise_for_status()
            models = [m["name"] for m in r.json().get("models", [])]
            return {
                "provider": self.name,
                "ok": True,
                "chat_model_ready": any(m.startswith(self.chat_model.split(":")[0]) for m in models),
                "embed_model_ready": any(m.startswith(self.embed_model.split(":")[0]) for m in models),
                "models": models,
            }
        except Exception as e:  # noqa: BLE001
            return {"provider": self.name, "ok": False, "error": str(e)}


# ---------------------------------------------------------------------------
# Mock (déterministe, hors ligne)
# ---------------------------------------------------------------------------
_TOKEN = re.compile(r"[a-zà-ÿ0-9]+", re.I)


def hashing_embedding(text: str, dim: int = 384) -> list[float]:
    """Embedding « sac de mots haché » : sans réseau, déterministe, suffisant pour tester le RAG."""
    vec = [0.0] * dim
    for tok in _TOKEN.findall(text.lower()):
        if len(tok) < 3:
            continue
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0 if (h >> 8) % 2 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class MockProvider:
    """Imite les sorties JSON attendues par l'agent à partir du prompt lui-même."""

    name = "mock"

    def chat(self, messages, json_mode=False, temperature=None) -> str:
        system = messages[0]["content"] if messages else ""
        user = messages[-1]["content"] if messages else ""
        if "TASK:CLASSIFY" in system:
            return json.dumps(self._classify(user))
        if "TASK:EXTRACT" in system:
            return json.dumps(self._extract(user))
        if "TASK:EMAIL" in system:
            return json.dumps(self._email(user))
        if "TASK:REFINE" in system:
            return json.dumps(self._refine(user))
        if "TASK:ANSWER" in system:
            ctx = _between(user, "<contexte>", "</contexte>").strip()
            first = ctx.split("\n\n")[0][:400] if ctx else ""
            return first or "Je n'ai pas cette information dans la base de connaissances."
        return "OK"

    def embed(self, texts, kind="document"):
        return [hashing_embedding(t) for t in texts]

    def health(self):
        return {"provider": self.name, "ok": True, "chat_model_ready": True, "embed_model_ready": True}

    # -- helpers --
    @staticmethod
    def _classify(user: str) -> dict:
        msg = _between(user, "<message>", "</message>").lower()
        if re.search(r"(plus court|raccourci|plus formel|moins formel|reformule|modifie|change|ajoute|enlève|retire|ton )", msg):
            return {"intent": "refine", "confidence": 0.8}
        if re.search(r"(email|e-mail|mail|courriel|prospect|rédige|écris)", msg):
            return {"intent": "generate_email", "confidence": 0.8}
        if re.search(r"(prix|tarif|offre|produit|fonctionnalit|client|cas|intégr|délai|support|novaflow)", msg):
            return {"intent": "kb_question", "confidence": 0.7}
        return {"intent": "out_of_scope", "confidence": 0.6}

    @staticmethod
    def _extract(user: str) -> dict:
        out = {k: "" for k in ("first_name", "last_name", "role", "company", "sector", "city", "email", "pain_points")}
        out["language"] = "en" if re.search(r"\b(in english|en anglais)\b", user, re.I) else "fr"
        m = re.search(r"pour ([A-ZÉ][\wéèï-]+)(?: ([A-ZÉ][\wéèï-]+))?", user)
        if m:
            out["first_name"], out["last_name"] = m.group(1), m.group(2) or ""
        m = re.search(r"(?:,|\best)\s*([^,]+?),?\s+(?:chez|at|de la société)\s+([^,.]+)", user)
        if m:
            out["role"], out["company"] = m.group(1).strip(), m.group(2).strip()
        m = re.search(r"secteur\s+([^,.]+)", user, re.I)
        if m:
            out["sector"] = m.group(1).strip()
        return out

    @staticmethod
    def _email(user: str) -> dict:
        def field_(name):
            m = re.search(rf"^- {name} *: *(.+)$", user, re.M)
            return m.group(1).strip() if m else ""

        first = field_("Prénom") or "Madame, Monsieur"
        company = field_("Entreprise")
        role = field_("Poste")
        sector = field_("Secteur")
        lang = field_("Langue").lower()
        ctx = _between(user, "<contexte>", "</contexte>")
        # produit = première offre citée dans le contexte RAG (le plus pertinent en premier)
        m = re.search(r"(NovaFlow (?:CRM|Factur|Insight))|^Offre ([^\n]+)", ctx, re.M)
        product = (m.group(1) or m.group(2)).strip() if m else "notre solution"
        if lang.startswith("en"):
            body = (
                f"Hello {first},\n\nAs {role} at {company}, you are probably looking for ways to save time "
                f"on day-to-day operations in the {sector} sector. {product} helps teams like yours centralise "
                f"their data and automate repetitive tasks.\n\nWould you be open to a 20-minute call next week "
                f"to see whether it fits your needs?\n\nBest regards,\nNovaFlow sales team\n\n"
                f"To stop receiving our emails, simply reply STOP."
            )
            subject = f"{company}: saving time with {product}"
        else:
            body = (
                f"Bonjour {first},\n\nEn tant que {role} chez {company}, vous cherchez sans doute à gagner du temps "
                f"sur les opérations quotidiennes dans le secteur {sector}. {product} aide des équipes comme la vôtre "
                f"à centraliser leurs données et à automatiser les tâches répétitives.\n\n"
                f"Seriez-vous disponible pour un échange de 20 minutes la semaine prochaine afin de voir si "
                f"cela correspond à vos besoins ?\n\nBien cordialement,\nL'équipe commerciale NovaFlow\n\n"
                f"Pour ne plus recevoir nos emails, répondez simplement STOP."
            )
            subject = f"{company} : gagner du temps avec {product}"
        return {"subject": subject, "body": body, "product": product,
                "personalization_points": [role, sector], "sources": ["mock"]}

    @staticmethod
    def _refine(user: str) -> dict:
        draft = _between(user, "<brouillon>", "</brouillon>")
        try:
            d = json.loads(draft)
        except ValueError:
            d = {"subject": "Proposition NovaFlow", "body": draft}
        instr = _between(user, "<instruction>", "</instruction>").lower()
        body = d.get("body", "")
        if "court" in instr:
            paras = [p for p in body.split("\n\n") if p.strip()]
            body = "\n\n".join(paras[:2] + paras[-2:]) if len(paras) > 4 else body
        return {"subject": d.get("subject", ""), "body": body, "change_summary": f"Appliqué : {instr[:80]}"}


def _between(text: str, start: str, end: str) -> str:
    i = text.find(start)
    j = text.find(end, i + len(start)) if i >= 0 else -1
    return text[i + len(start): j] if i >= 0 and j >= 0 else ""


def parse_json(text: str) -> dict:
    """Parse tolérant : extrait le premier objet JSON d'une réponse de LLM."""
    try:
        out = json.loads(text)
        if isinstance(out, dict):
            return out
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                pass
    raise LLMError("Le modèle n'a pas renvoyé un JSON valide.")


_provider: LLMProvider | None = None


def get_provider() -> LLMProvider:
    global _provider
    if _provider is None:
        _provider = MockProvider() if settings.llm_provider == "mock" else OllamaProvider()
    return _provider


def set_provider(p: LLMProvider) -> None:
    global _provider
    _provider = p
