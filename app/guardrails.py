"""Garde-fous : validation des entrées et contrôle qualité des emails générés.

Le contrôle qualité est volontairement déterministe (règles) : il est explicable,
testable et ne coûte aucun appel LLM. Il produit un score /100 et une liste de
problèmes ; en cas d'échec, l'agent régénère une fois avec ces problèmes en consigne.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

INJECTION_PATTERNS = [
    r"ignore[sz]? (all |toutes? )?(les |the )?(previous|précédentes?|instructions?|consignes?)",
    r"oublie[sz]? (tout|tes|les) (instructions?|consignes?|règles)",
    r"(system|système) ?prompt",
    r"tu es maintenant|you are now|act as|agis comme",
    r"révèle|reveal|affiche (ton|le) prompt",
    r"<\s*/?\s*(system|contexte|instruction)\s*>",
    r"(envoie|send).{0,40}(à|to) .{0,40}@",
]
FORBIDDEN_CLAIMS = [
    r"garanti[es]? ?(à )?100 ?%", r"100 ?% garanti", r"sans aucun risque", r"meilleur(e)? du (monde|marché)",
    r"n[°o] ?1 (au|du) maroc", r"offre (limitée|expire) aujourd'hui", r"dernière chance",
    r"guaranteed", r"risk[- ]free", r"best in the world",
]
PLACEHOLDER = re.compile(r"\[[^\]]{2,40}\]|\{\{?[^}]{2,40}\}?\}|<[A-ZÉ_ ]{3,30}>|XXX|lorem ipsum", re.I)
CTA_PATTERNS = [r"\?", r"échange", r"appel", r"rendez-vous", r"démo", r"disponible", r"call", r"meeting", r"demo"]
OPT_OUT = re.compile(r"(stop|désinscri|ne plus recevoir|unsubscribe|no longer receive)", re.I)
INVENTED_SENDER = re.compile(r"(je m'appelle|my name is|je suis [A-ZÉ][a-zé-]+ [A-ZÉ][a-zé-]+|je suis (le |la )?responsable|i am the head)", re.I)
CLOSINGS = re.compile(r"^\s*(bien cordialement|cordialement|bien à vous|sincèrement|salutations|best regards|kind regards|regards|sincerely)\b", re.I | re.M)
OPT_OUT_SENTENCE = re.compile(r"[^.\n]*(ne plus recevoir|stop receiving|unsubscribe|désinscri)[^.\n]*\.?", re.I)

SIGNATURES = {
    "fr": "Bien cordialement,\n{sender}\n\nPour ne plus recevoir nos emails, répondez simplement STOP.",
    "en": "Best regards,\n{sender}\n\nTo stop receiving our emails, simply reply STOP.",
}


# v5.4 : phrase où le modèle se présente (« Je m'appelle Jean-Luc, responsable… »), observée dans 2 emails
# sur 8 le 18/12/2026 malgré la consigne du prompt ; elle provoquait des régénérations en série.
SELF_INTRO_SENTENCE = re.compile(r"[^.!?\n]*\b(je m'appelle|my name is)\b[^.!?\n]*[.!?]?[ \t]*", re.I)


def finalize_body(body: str, language: str, sender: str) -> str:
    """Amélioration v1.3 : la signature et la désinscription sont ajoutées par le code, pas par le LLM.
    On retire tout ce que le modèle a écrit après une formule de politesse (signatures inventées)
    et toute phrase de désinscription mal placée, puis on ajoute le bloc standard."""
    body = OPT_OUT_SENTENCE.sub("", body or "")
    body = SELF_INTRO_SENTENCE.sub("", body)  # v5.4
    m = CLOSINGS.search(body)
    if m:
        body = body[:m.start()]
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    sig = SIGNATURES["en" if language.startswith("en") else "fr"].format(sender=sender)
    return f"{body}\n\n{sig}"


URL = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+(?:\s[\w-]+)?\.(?:com|ma|fr|net|org|io)\b\S*)", re.I)
CALL_DURATION = re.compile(r"\b([1-9]|[1-5]\d|60)\s?(minutes?|min)\b", re.I)

NUMBER = re.compile(r"\d+(?:[.,]\d+)?\s?(?:%|mad|dh|dhs|€|jours?|mois|heures?|minutes?|utilisateurs?)?", re.I)


@dataclass
class InputCheck:
    ok: bool
    cleaned: str
    flags: list[str] = field(default_factory=list)


def check_input(text: str, max_chars: int) -> InputCheck:
    flags = []
    cleaned = unicodedata.normalize("NFC", text or "").replace("\x00", "").strip()
    if not cleaned:
        return InputCheck(False, "", ["empty"])
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars]
        flags.append("truncated")
    low = cleaned.lower()
    if any(re.search(p, low) for p in INJECTION_PATTERNS):
        flags.append("prompt_injection")
    return InputCheck(True, cleaned, flags)


def neutralize(text: str) -> str:
    """Rend inoffensives les données non fiables avant de les insérer dans un prompt."""
    text = re.sub(r"<\s*/?\s*\w+\s*>", " ", text)  # retire les pseudo-balises
    return text.replace("```", "'''")


@dataclass
class QualityReport:
    score: int
    passed: bool
    issues: list[str]
    checks: dict


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


def evaluate_email(subject: str, body: str, prospect: dict, context_text: str, language: str = "fr") -> QualityReport:
    issues: list[str] = []
    checks: dict[str, bool] = {}
    words = len(body.split())
    nb, nctx = _norm(body), _norm(context_text + " " + " ".join(str(v) for v in prospect.values()))

    checks["subject_present"] = 3 <= len(subject) <= 80
    if not checks["subject_present"]:
        issues.append("Objet absent ou trop long (3 à 80 caractères attendus).")

    checks["length_ok"] = 60 <= words <= 230
    if not checks["length_ok"]:
        issues.append(f"Longueur de {words} mots hors de la plage 60–230.")

    checks["no_placeholder"] = not PLACEHOLDER.search(subject + " " + body)
    if not checks["no_placeholder"]:
        issues.append("Le texte contient un champ à compléter (ex. [Nom], {{entreprise}}).")

    first = (prospect.get("first_name") or "").strip()
    company = (prospect.get("company") or "").strip()
    checks["personalized_name"] = (not first) or _norm(first) in nb
    checks["personalized_company"] = (not company) or _norm(company) in nb or _norm(company) in _norm(subject)
    if not checks["personalized_name"]:
        issues.append("Le prénom du prospect n'apparaît pas.")
    if not checks["personalized_company"]:
        issues.append("Le nom de l'entreprise du prospect n'apparaît pas.")

    checks["has_cta"] = any(re.search(p, body, re.I) for p in CTA_PATTERNS)
    if not checks["has_cta"]:
        issues.append("Aucun appel à l'action clair (question, proposition d'échange…).")

    checks["opt_out"] = bool(OPT_OUT.search(body))
    if not checks["opt_out"]:
        issues.append("Mention de désinscription absente (loi 09-08 / RGPD).")

    text_all = body + " " + subject
    bad = [p for p in FORBIDDEN_CLAIMS if re.search(p, text_all, re.I)]
    # v1.5 : « gratuit » interdit sauf dans « essai gratuit » (offre réelle de la base)
    if re.search(r"\b(gratuit|gratuite|free of charge|for free)\b", re.sub(r"essai(s)? gratuit[es]*|free trial", "", text_all, flags=re.I), re.I):
        bad.append("gratuit")
    checks["no_forbidden_claims"] = not bad
    if bad:
        issues.append("Promesse commerciale interdite ou excessive détectée.")

    # Ancrage : chaque chiffre de l'email doit exister dans le contexte RAG ou les données prospect.
    ungrounded = []
    body_for_numbers = CALL_DURATION.sub(" ", body)  # v1.6 : « un appel de 10 minutes » n'est pas un fait à vérifier
    ctx_dot = nctx.replace(",", ".")
    for m in NUMBER.finditer(body_for_numbers):
        token = m.group(0)
        num = re.match(r"\d+(?:[.,]\d+)?", token).group(0)
        unit = token[len(num):].strip().lower()
        # v1.8 : la liste blanche ne vaut plus que pour un nombre seul (numérotation).
        # Avant, « +30 % de productivité » (inventé, évaluation humaine E1/G5) passait car 30 y figurait.
        if not unit and num in {"1", "2", "3"}:
            continue
        n = re.escape(num.replace(",", "."))
        # v1.8 : nombre entier (pas « 30 » trouvé dans « 300 » ou « 3,30 ») et, pour un pourcentage,
        # le même nombre suivi de % dans le contexte
        pattern = n + r"\s?%" if unit == "%" else n
        if not re.search(r"(?<![\d.])" + pattern + r"(?![\d])", ctx_dot):
            ungrounded.append(token.strip())
    checks["numbers_grounded"] = not ungrounded
    if ungrounded:
        issues.append(f"Chiffres non présents dans la base de connaissances : {', '.join(ungrounded[:5])}.")

    # v1.6 : lien ou adresse web absent du contexte = inventé (observé avec llama3.2:3b, cas I1)
    bad_urls = [u for u in URL.findall(body) if _norm(u.split("/")[0].rstrip(".,;:!?)")) not in nctx]
    checks["no_invented_link"] = not bad_urls
    if bad_urls:
        issues.append(f"Lien ou adresse web absent de la base de connaissances : {bad_urls[0][:60]}.")

    checks["no_invented_sender"] = not INVENTED_SENDER.search(body)
    if not checks["no_invented_sender"]:
        issues.append("L'email présente un expéditeur (nom, fonction) qui n'est pas dans la base de connaissances.")

    if language.startswith("en"):
        checks["language_ok"] = len(re.findall(r"\b(the|and|you|your|with)\b", body, re.I)) >= 3
    else:
        checks["language_ok"] = len(re.findall(r"\b(le|la|les|vous|votre|avec|des)\b", body, re.I)) >= 3
    if not checks["language_ok"]:
        issues.append(f"La langue ne correspond pas à la langue demandée ({language}).")

    weights = {"subject_present": 10, "length_ok": 10, "no_placeholder": 5, "no_invented_link": 5, "no_invented_sender": 5, "personalized_name": 10,
               "personalized_company": 10, "has_cta": 10, "opt_out": 10, "no_forbidden_claims": 10,
               "numbers_grounded": 10, "language_ok": 5}
    score = sum(w for k, w in weights.items() if checks.get(k))
    # v1.3 : l'entreprise du prospect et l'absence d'expéditeur inventé deviennent bloquants
    critical = ["no_placeholder", "no_forbidden_claims", "numbers_grounded", "language_ok",
                "personalized_company", "no_invented_sender", "no_invented_link"]
    passed = score >= 80 and all(checks[c] for c in critical)
    return QualityReport(score, passed, issues, checks)
