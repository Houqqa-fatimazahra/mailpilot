"""Analyse d'un brouillon pour l'écran de relecture.

Toutes les mesures sont déterministes et calculées à partir du texte de l'email
et de la fiche prospect : elles sont explicables, testables et ne coûtent aucun
appel LLM (même principe que le contrôle qualité de guardrails.py).

Mesures :
  - lisibilité      : formule de Kandel & Moles (français) ou Flesch (anglais)
  - personnalisation: part des informations du prospect réellement utilisées
  - besoins repérés : besoins du prospect repris dans l'email
  - appel à l'action: présence, clarté et engagement demandé
  - risque spam     : mots déclencheurs, majuscules, points d'exclamation, liens
  - suggestions     : actions concrètes déduites des mesures ci-dessus

Volontairement absent : un « taux de réponse estimé ». MailPilot n'a aucune donnée
de réponses réelles ; afficher un pourcentage serait inventer un chiffre.
"""
from __future__ import annotations

import re
import unicodedata

from app.guardrails import CLOSINGS, OPT_OUT, URL

SPAM_WORDS = [
    "gratuit", "gratuitement", "garanti", "garantie", "urgent", "urgence", "exclusif", "exclusive", "promotion",
    "promo", "cliquez ici", "derniere chance", "offre limitee", "sans engagement", "felicitations", "gagnez un", "gagnez une",
    "remise exceptionnelle", "100 %", "100%", "free", "guarantee", "guaranteed", "act now", "click here", "limited time",
    "winner", "congratulations", "risk-free", "no obligation", "special offer", "best price", "cash",
]
# « essai gratuit » est une offre réelle de NovaFlow (voir guardrails v1.5) : non comptée comme spam.
SPAM_ALLOWED = ["essai gratuit", "free trial"]

CTA_ASK = re.compile(
    r"(seriez[- ]vous|souhaitez[- ]vous|voulez[- ]vous|discuter|en parler|êtes[- ]vous|auriez[- ]vous|pourrions[- ]nous|pourriez[- ]vous|accepteriez|disponible|"
    r"would you|interested|are you|could we|can we|open to|available|"
    r"échange|appel|rendez[- ]vous|démo|démonstration|visio|call|chat|meeting|demo)", re.I)
CTA_LOW_COMMITMENT = re.compile(r"\b(1[05]|20|30)\s?(minutes?|min)\b|\bbref\b|\bcourt\b|\bquick\b|\bshort\b|\bbrief\b", re.I)
CTA_TIMEFRAME = re.compile(r"(semaine|mardi|lundi|mercredi|jeudi|vendredi|demain|prochain|ce mois|week|monday|tuesday|"
                           r"wednesday|thursday|friday|tomorrow|next)", re.I)
PAIN_LEXICON = re.compile(
    r"(retards?|délais?|perte de temps|temps perdu|manuel(?:le)?s?|erreurs?|relances?|impayés?|suivi|visibilité|"
    r"réactivité|saisie|tableurs?|excel|ressaisie|doublons?|lenteurs?|late|delays?|manual|errors?|follow[- ]up|"
    r"spreadsheets?|visibility|time[- ]consuming|backlog)", re.I)
STOPWORDS = set("""le la les un une des de du d l et à au aux en pour par sur avec dans chez leur leurs ses son sa
nous vous ils elles on qui que quoi est sont être avoir plus moins très the a an of to in on for with and or their
our your is are be""".split())

SPAM_LEVELS = [(0, "faible"), (3, "modéré"), (6, "élevé")]


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", (s or "").lower()).encode("ascii", "ignore").decode()


def _content(body: str) -> str:
    """Le texte écrit par l'IA, sans la signature ni la ligne de désinscription ajoutées par le code."""
    body = body or ""
    m = CLOSINGS.search(body)
    if m:
        body = body[:m.start()]
    return "\n".join(l for l in body.splitlines() if not OPT_OUT.search(l)).strip()


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n{2,}", text) if re.search(r"\w", s)]


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9'’-]+", text)


def _syllables(word: str) -> int:
    w = _fold(word)
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and n > 1 and not w.endswith(("le", "ee")):
        n -= 1  # « e » muet final (approximation commune FR/EN)
    return max(1, n)


def readability(text: str, language: str) -> dict:
    sents, words = _sentences(text), _words(text)
    if not words:
        return {"score": 0, "label": "vide", "words": 0, "sentences": 0, "avg_sentence": 0, "reading_seconds": 0}
    asl = len(words) / max(1, len(sents))
    asw = sum(_syllables(w) for w in words) / len(words)
    if language == "en":
        raw = 206.835 - 1.015 * asl - 84.6 * asw         # Flesch Reading Ease
    else:
        raw = 207 - 1.015 * asl - 73.6 * asw             # Kandel & Moles (adaptation française)
    score = round(max(0, min(100, raw)))
    label = "très facile" if score >= 80 else "facile" if score >= 65 else "standard" if score >= 50 else "difficile" if score >= 30 else "très difficile"
    return {"score": score, "label": label, "words": len(words), "sentences": len(sents),
            "avg_sentence": round(asl, 1), "reading_seconds": max(5, round(len(words) / 230 * 60))}


def personalization(text: str, prospect: dict) -> dict:
    t = _fold(text)
    fields = [("first_name", "Prénom", 2), ("company", "Entreprise", 2), ("role", "Poste", 1.5),
              ("sector", "Secteur", 1), ("city", "Ville", 0.5), ("pain_points", "Besoin", 2)]
    items, got, total = [], 0.0, 0.0
    for key, label, w in fields:
        value = str(prospect.get(key) or "").strip()
        if not value:
            continue
        total += w
        if key == "pain_points":
            keys = [k for k in re.findall(r"[a-z0-9]+", _fold(value)) if len(k) > 3 and k not in STOPWORDS]
            found = bool(keys) and sum(k in t for k in keys) >= max(1, len(keys) // 2)
        elif key in ("role", "sector"):
            keys = [k for k in re.findall(r"[a-z0-9]+", _fold(value)) if len(k) > 3 and k not in STOPWORDS]
            # titres courts (DAF, CEO, DG) : on cherche le mot entier
            found = any(k in t for k in keys) if keys else bool(re.search(r"(?<![a-z0-9])" + re.escape(_fold(value)) + r"(?![a-z0-9])", t))
        else:
            found = _fold(value) in t
        got += w if found else 0
        items.append({"field": key, "label": label, "value": value, "found": found})
    score = round(100 * got / total) if total else 0
    return {"score": score, "items": items}


def pains(text: str, prospect: dict) -> dict:
    """Besoins mentionnés dans l'email : ceux de la fiche (repris ou non) et ceux repérés dans le texte."""
    t = _fold(text)
    stated = [p.strip() for p in re.split(r"[;,]| et | and ", str(prospect.get("pain_points") or "")) if p.strip()]
    from_brief = []
    for p in stated:
        keys = [k for k in re.findall(r"[a-z0-9]+", _fold(p)) if len(k) > 3 and k not in STOPWORDS]
        from_brief.append({"text": p, "addressed": bool(keys) and any(k in t for k in keys)})
    seen, detected = set(), []
    for m in PAIN_LEXICON.finditer(text):
        k = _fold(m.group(0))
        if k not in seen:
            seen.add(k)
            detected.append(m.group(0))
    return {"from_brief": from_brief, "detected": detected[:6]}


def cta(text: str) -> dict:
    sents = _sentences(text)
    asks = [s for s in sents if s.endswith("?") and CTA_ASK.search(s)] or [s for s in sents if CTA_ASK.search(s) and "?" in s]
    if not asks:
        return {"strength": "absent", "score": 0, "sentence": "", "reasons": ["Aucune demande claire à la fin de l'email."]}
    s = asks[-1]
    score, reasons = 50, ["Une question claire invite à répondre."]
    if CTA_LOW_COMMITMENT.search(s):
        score += 25; reasons.append("Engagement léger demandé (durée courte).")
    if CTA_TIMEFRAME.search(s):
        score += 15; reasons.append("Échéance proposée.")
    if len(asks) > 1:
        score -= 20; reasons.append(f"{len(asks)} demandes différentes : une seule suffit.")
    if len(_words(s)) > 30:
        score -= 10; reasons.append("Phrase de demande longue.")
    score = max(0, min(100, score))
    return {"strength": "forte" if score >= 75 else "moyenne" if score >= 50 else "faible", "score": score,
            "sentence": s, "reasons": reasons}


def spam(subject: str, text: str) -> dict:
    full = f"{subject}\n{text}"
    f = _fold(full)
    for ok in SPAM_ALLOWED:
        f = f.replace(ok, " ")
    words = sorted({w for w in SPAM_WORDS if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", f)})
    letters = re.findall(r"[A-Za-zÀ-ÿ]", full)
    caps = sum(c.isupper() for c in letters) / max(1, len(letters))
    excl = full.count("!")
    links = len(URL.findall(text))
    points, reasons = len(words) * 2, []
    if words:
        reasons.append("Mots souvent filtrés : " + ", ".join(words) + ".")
    if caps > 0.15:
        points += 2; reasons.append("Beaucoup de majuscules.")
    if excl >= 2:
        points += excl - 1; reasons.append(f"{excl} points d'exclamation.")
    if links > 1:
        points += links; reasons.append(f"{links} liens dans un premier email.")
    if subject and subject.isupper():
        points += 2; reasons.append("Objet entièrement en majuscules.")
    level = [lab for th, lab in SPAM_LEVELS if points >= th][-1]
    return {"level": level, "points": points, "reasons": reasons or ["Aucun signal de spam détecté."]}


def suggestions(read: dict, pers: dict, pn: dict, c: dict, sp: dict, quality: dict) -> list[str]:
    out = []
    for i in (quality or {}).get("issues", [])[:3]:
        out.append(i)
    missing = [it["label"].lower() for it in pers["items"] if not it["found"]]
    if missing:
        out.append(f"Mentionner aussi : {', '.join(missing)}.")
    for p in pn["from_brief"]:
        if not p["addressed"]:
            out.append(f"Le besoin « {p['text']} » n'est pas repris dans l'email.")
    if read["words"] > 150:
        out.append(f"Raccourcir : {read['words']} mots ; un premier email efficace tient souvent en moins de 120.")
    if read["avg_sentence"] > 24:
        out.append(f"Phrases longues ({read['avg_sentence']} mots en moyenne) : couper les plus longues.")
    if c["strength"] in ("absent", "faible"):
        out.append("Terminer par une seule question simple, avec une durée courte (ex. 15 minutes).")
    if sp["level"] != "faible":
        out.append("Réduire les signaux de spam : " + sp["reasons"][0])
    seen, uniq = set(), []
    for s in out:
        if s not in seen:
            seen.add(s); uniq.append(s)
    return uniq[:6]


def analyze(draft: dict) -> dict:
    prospect = draft.get("prospect") or {}
    lang = "en" if str(prospect.get("language", "fr")).startswith("en") else "fr"
    text = _content(draft.get("body", ""))
    read = readability(text, lang)
    pers = personalization(f"{draft.get('subject', '')}\n{text}", prospect)
    pn = pains(text, prospect)
    c = cta(text)
    sp = spam(draft.get("subject", ""), text)
    return {
        "draft_id": draft.get("id"), "version": draft.get("version"), "language": lang,
        "quality": draft.get("quality") or {},
        "readability": read, "personalization": pers, "pains": pn, "cta": c, "spam": sp,
        "suggestions": suggestions(read, pers, pn, c, sp, draft.get("quality") or {}),
        "method": "Mesures calculées à partir du texte (aucun appel au modèle). Pas d'estimation du taux de réponse : "
                  "aucune donnée de réponses réelles n'est disponible.",
    }
