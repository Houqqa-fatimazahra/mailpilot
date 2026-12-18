"""RAG : découpage, indexation et recherche hybride (vectorielle + mots-clés).

Choix : index en mémoire (numpy) persisté en JSON. La base de connaissances d'une PME
fait quelques centaines de chunks : une base vectorielle dédiée (Chroma, Qdrant) n'apporte
rien à cette échelle et ajouterait une dépendance. L'interface `search()` permet d'en
brancher une plus tard sans toucher à l'agent.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .config import settings
from .llm import get_provider

_WORD = re.compile(r"[a-zà-ÿ0-9]+", re.I)
STOPWORDS = set(
    "le la les de des du un une et en au aux pour par sur dans avec est sont que qui quoi quel quelle "
    "ce cet cette ces nos vos votre notre leur leurs pas plus ou the and for with what is are of to a an in "
    "on je tu il nous vous ils elle elles se sa son ses mes mon ma ne y d l s c qu".split()
)


# Expansion de requête (amélioration v2) : comble l'écart lexical entre le vocabulaire
# des commerciaux et celui de la documentation (« prix » vs « tarif »).
SYNONYMS = {
    "prix": "tarif MAD", "coût": "tarif MAD", "cout": "tarif MAD", "combien": "tarif MAD", "price": "tarif MAD",
    "pricing": "tarif MAD", "facturation": "factur factures", "invoicing": "factur factures",
    "paiement": "encaissements relances", "crm": "relation client pipeline", "reporting": "tableaux bord rapports",
    "sécurité": "hébergement chiffrées conformité", "rgpd": "09-08 CNDP conformité", "délai": "mise service jours",
    "intégr": "connecteurs", "integr": "connecteurs", "logiciel": "connecteurs Sage Odoo",
    "horaire": "lundi samedi support", "joindre": "support téléphone", "essai": "essai gratuit", "trial": "essai gratuit",
    # v1.4 : « client » retiré — trop large (« données des clients » partait vers les études de cas)
    "références": "résultat solution", "cas client": "résultat solution", "témoignage": "résultat solution",
    "héberg": "hébergement Maroc", "paie": "non disponibles ne propose pas",
}


def expand_query(q: str) -> str:
    extra = [v for k, v in SYNONYMS.items() if re.search(rf"\b{k}", q, re.I)]
    return q + (" " + " ".join(extra) if extra else "")


def tokens(text: str) -> list[str]:
    return [t for t in _WORD.findall(text.lower()) if t not in STOPWORDS and len(t) > 2]


@dataclass
class Chunk:
    id: str
    source: str
    section: str
    text: str


def split_markdown(path: Path, chunk_size: int, overlap: int) -> list[Chunk]:
    """Découpe par sections (titres markdown) puis par taille, avec chevauchement."""
    raw = path.read_text(encoding="utf-8")
    sections: list[tuple[str, str]] = []
    title, buf = path.stem, []
    for line in raw.splitlines():
        if line.startswith("#"):
            if "".join(buf).strip():
                sections.append((title, "\n".join(buf).strip()))
            title, buf = line.lstrip("#").strip(), []
        else:
            buf.append(line)
    if "".join(buf).strip():
        sections.append((title, "\n".join(buf).strip()))

    chunks: list[Chunk] = []
    for sec_title, body in sections:
        start = 0
        while start < len(body):
            end = min(len(body), start + chunk_size)
            if end < len(body):  # coupe sur une fin de phrase si possible
                cut = body.rfind(". ", start + chunk_size // 2, end)
                end = cut + 1 if cut > 0 else end
            piece = body[start:end].strip()
            if piece:
                cid = hashlib.md5(f"{path.name}:{sec_title}:{start}".encode()).hexdigest()[:10]
                chunks.append(Chunk(cid, path.name, sec_title, f"{sec_title}\n{piece}"))
            if end >= len(body):
                break
            start = max(end - overlap, start + 1)
    return chunks


class KnowledgeBase:
    def __init__(self, kb_dir: Path | None = None, index_path: Path | None = None):
        self.kb_dir = kb_dir or settings.kb_dir
        self.index_path = index_path or (settings.db_path.parent / "kb_index.json")
        self.chunks: list[Chunk] = []
        self.vectors: np.ndarray | None = None
        self.df: Counter = Counter()
        self.signature = ""

    # ---------- indexation ----------
    def _signature(self) -> str:
        h = hashlib.md5()
        for p in sorted(self.kb_dir.glob("*.md")):
            h.update(p.name.encode())
            h.update(p.read_bytes())
        h.update(f"{get_provider().name}:{settings.embed_model}:{settings.chunk_size}:{settings.chunk_overlap}:prefix-v1".encode())
        return h.hexdigest()

    def load_or_build(self) -> dict:
        sig = self._signature()
        if self.index_path.exists():
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            if data.get("signature") == sig:
                self.chunks = [Chunk(**c) for c in data["chunks"]]
                self.vectors = np.array(data["vectors"], dtype=np.float32)
                self.signature = sig
                self._compute_df()
                return {"status": "loaded", "chunks": len(self.chunks)}
        return self.build(sig)

    def build(self, sig: str | None = None) -> dict:
        chunks: list[Chunk] = []
        for p in sorted(self.kb_dir.glob("*.md")):
            chunks.extend(split_markdown(p, settings.chunk_size, settings.chunk_overlap))
        provider = get_provider()
        vecs: list[list[float]] = []
        for i in range(0, len(chunks), 16):
            vecs.extend(provider.embed([c.text for c in chunks[i:i + 16]], kind="document"))
        self.chunks = chunks
        self.vectors = _normalize(np.array(vecs, dtype=np.float32)) if vecs else np.zeros((0, 1), np.float32)
        self.signature = sig or self._signature()
        self._compute_df()
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(json.dumps({
            "signature": self.signature,
            "chunks": [asdict(c) for c in chunks],
            "vectors": self.vectors.tolist(),
        }), encoding="utf-8")
        return {"status": "built", "chunks": len(chunks)}

    def _compute_df(self):
        self.df = Counter()
        for c in self.chunks:
            self.df.update(set(tokens(c.text)))

    # ---------- recherche ----------
    def _keyword_scores(self, query: str) -> np.ndarray:
        q = set(tokens(query))
        n = max(len(self.chunks), 1)
        scores = np.zeros(len(self.chunks), dtype=np.float32)
        if not q:
            return scores
        max_possible = sum(math.log(1 + n / (1 + self.df.get(t, 0))) for t in q) or 1.0
        for i, c in enumerate(self.chunks):
            ct = set(tokens(c.text))
            scores[i] = sum(math.log(1 + n / (1 + self.df.get(t, 0))) for t in q & ct) / max_possible
        return scores

    def search(self, query: str, k: int | None = None, min_score: float | None = None) -> list[dict]:
        if not self.chunks:
            return []
        k = k or settings.top_k
        min_score = settings.min_score if min_score is None else min_score
        if settings.query_expansion:
            query = expand_query(query)
        qv = _normalize(np.array(get_provider().embed([query], kind="query"), dtype=np.float32))[0]
        dense = self.vectors @ qv
        sparse = self._keyword_scores(query)
        score = 0.7 * dense + 0.3 * sparse  # hybride : robustesse aux noms propres / chiffres
        order = np.argsort(-score)[:k]
        return [
            {"id": self.chunks[i].id, "source": self.chunks[i].source, "section": self.chunks[i].section,
             "text": self.chunks[i].text, "score": round(float(score[i]), 3)}
            for i in order if score[i] >= min_score
        ]


def _normalize(m: np.ndarray) -> np.ndarray:
    if m.size == 0:
        return m
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1
    return m / n


_kb: KnowledgeBase | None = None


def get_kb() -> KnowledgeBase:
    global _kb
    if _kb is None:
        _kb = KnowledgeBase()
        _kb.load_or_build()
    return _kb


def reset_kb():
    global _kb
    _kb = None
