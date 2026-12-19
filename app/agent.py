"""Agent MailPilot : routage d'intention → RAG → génération → contrôle qualité → (régénération).

Pipeline de génération :
  1. validation / neutralisation des données prospect (garde-fous)
  2. requête RAG construite à partir du profil prospect (secteur, poste, enjeux)
  3. génération JSON par le LLM avec consignes strictes
  4. contrôle qualité déterministe (score /100) ; si échec → 1 régénération avec les problèmes en consigne
  5. enregistrement du brouillon en statut « pending_review » : validation humaine obligatoire
"""
from __future__ import annotations

import json
import re
import time

from . import db, prompts
from .config import settings
from .guardrails import check_input, evaluate_email, finalize_body, neutralize
from .llm import LLMError, get_provider, parse_json
from .rag import get_kb

REQUIRED_FIELDS = {"first_name": "prénom", "company": "entreprise", "role": "poste"}
VALID_INTENTS = {"generate_email", "refine", "kb_question", "greeting", "out_of_scope"}


# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------
def _format_context(hits: list[dict]) -> str:
    return "\n\n".join(f"[{h['source']} — {h['section']}]\n{h['text']}" for h in hits)


def _rule_intent(message: str, has_draft: bool) -> str:
    m = message.lower()
    if re.fullmatch(r"\s*(bonjour|salut|hello|hi|aide|help|salam)[\s!.?]*", m):
        return "greeting"
    if has_draft and re.search(r"(plus court|plus long|raccourci|formel|ton |reformule|modifie|change|ajoute|enl[eè]ve|retire|objet)", m):
        return "refine"
    if re.search(r"(r[ée]dige|[ée]cris|email|e-mail|mail|courriel)", m):
        return "generate_email"
    if re.search(r"(prix|tarif|co[uû]t|offre|produit|fonctionnalit|r[ée]f[ée]rence|client|int[ée]gr|d[ée]lai|support|novaflow|essai)", m):
        return "kb_question"
    return "out_of_scope"


def classify(message: str, has_draft: bool) -> str:
    """LLM d'abord ; règles en repli si le LLM échoue ou est peu confiant."""
    rule = _rule_intent(message, has_draft)
    if rule == "greeting":
        return rule
    try:
        out = parse_json(get_provider().chat(
            [{"role": "system", "content": prompts.CLASSIFY_SYSTEM.format(has_draft=has_draft, company_name=settings.company_name)},
             {"role": "user", "content": f"<message>{neutralize(message)}</message>"}],
            json_mode=True, temperature=0))
        intent, conf = out.get("intent"), float(out.get("confidence", 0))
        if intent in VALID_INTENTS and conf >= 0.5:
            if intent == "refine" and not has_draft:
                return "generate_email"
            return intent
    except (LLMError, ValueError, TypeError):
        pass
    return rule


def missing_fields(p: dict) -> list[str]:
    return [label for key, label in REQUIRED_FIELDS.items() if not (p.get(key) or "").strip()]


def normalize_prospect(p: dict) -> tuple[dict, list[str]]:
    flags: list[str] = []
    clean = {}
    for k in ("first_name", "last_name", "role", "company", "sector", "city", "email", "pain_points", "notes", "language"):
        v = str(p.get(k) or "").strip()
        res = check_input(v, 600) if v else None
        if res and "prompt_injection" in res.flags:
            flags.append(f"injection:{k}")
        clean[k] = neutralize(res.cleaned) if res else ""
    clean["language"] = "en" if clean["language"].lower().startswith("en") else "fr"
    return clean, flags


# ---------------------------------------------------------------------------
# Génération
# ---------------------------------------------------------------------------
def generate_email(session_id: str, prospect: dict) -> dict:
    t0 = time.time()
    prospect, flags = normalize_prospect(prospect)
    miss = missing_fields(prospect)
    if miss:
        return {"type": "clarification",
                "message": f"Pour personnaliser l'email, il me manque : {', '.join(miss)}. Pouvez-vous les préciser ?",
                "missing": miss}

    query = " ".join(filter(None, [prospect["sector"], prospect["role"], prospect["pain_points"], prospect["notes"]]))
    hits = get_kb().search(query or prospect["company"], k=settings.top_k)
    hits += [h for h in get_kb().search("tarifs offres conformité désinscription", k=2) if h["id"] not in {x["id"] for x in hits}]
    context = _format_context(hits)
    language_label = "anglais" if prospect["language"] == "en" else "français"

    feedback, result, report, regenerated = "", None, None, 0
    for attempt in range(settings.max_regenerations + 1):
        raw = get_provider().chat(
            [{"role": "system", "content": prompts.EMAIL_SYSTEM.format(language=language_label, company_name=settings.company_name)},
             {"role": "user", "content": prompts.EMAIL_USER.format(context=context, feedback=feedback,
                                                                     **{k: prospect.get(k) or "—" for k in
                                                                        ("first_name", "last_name", "role", "company", "sector",
                                                                         "city", "pain_points", "notes", "language")})}],
            json_mode=True)
        try:
            result = parse_json(raw)
        except LLMError:
            result = {"subject": "", "body": raw}
        subject = str(result.get("subject", "")).strip()
        body = finalize_body(str(result.get("body", "")), prospect["language"], settings.sender_name)
        report = evaluate_email(subject, body, prospect, context, prospect["language"])
        if report.passed:
            break
        if attempt < settings.max_regenerations:
            regenerated += 1
            feedback = ("\n<corrections>\nLa version précédente a été rejetée par le contrôle qualité. Corrige :\n- "
                        + "\n- ".join(report.issues) + "\n</corrections>")

    quality = {"score": report.score, "passed": report.passed, "issues": report.issues, "checks": report.checks,
               "regenerated": regenerated, "input_flags": flags, "prompt_version": prompts.PROMPT_VERSION}
    sources = sorted({h["source"] for h in hits})
    draft = db.create_draft(session_id, prospect, subject, body, quality, sources, result.get("product", ""))
    db.set_session_state(session_id, prospect=prospect, draft_id=draft["id"])
    db.log_metric(session_id, "generate_email", int((time.time() - t0) * 1000), report.score, regenerated)
    msg = f"Brouillon prêt pour {prospect['first_name']} ({prospect['company']}) — score qualité {report.score}/100."
    if not report.passed:
        msg += " ⚠️ Le contrôle qualité signale des points à vérifier avant validation."
    if flags:
        msg += " ⚠️ Des instructions suspectes dans les données prospect ont été ignorées."
    return {"type": "draft", "message": msg, "draft": draft}


def recheck_quality(d: dict, subject: str, body: str) -> dict:
    """Relance le contrôle qualité après une modification à la main (sans appel au modèle de rédaction)."""
    p = d["prospect"]
    query = " ".join(filter(None, [p.get("sector"), p.get("role"), p.get("pain_points"), p.get("notes")])) or p.get("company", "")
    hits, seen = [], set()
    for q, k in ((query, settings.top_k), (body[:600], 4), ("tarifs offres conformité désinscription", 2)):
        for h in get_kb().search(q, k=k):
            if h["id"] not in seen:
                seen.add(h["id"]); hits.append(h)
    report = evaluate_email(subject, body, p, _format_context(hits), p.get("language", "fr"))
    return {**(d.get("quality") or {}), "score": report.score, "passed": report.passed, "issues": report.issues,
            "checks": report.checks}


def refine_draft(session_id: str, draft_id: str, instruction: str) -> dict:
    t0 = time.time()
    d = db.get_draft(draft_id)
    if not d:
        return {"type": "error", "message": "Aucun brouillon en cours à modifier."}
    if d["status"] == "sent":
        return {"type": "error", "message": "Cet email a déjà été envoyé ; générez un nouveau brouillon."}
    hits = get_kb().search(instruction + " " + (d["prospect"].get("sector") or ""), k=3)
    context = _format_context(hits)
    raw = get_provider().chat(
        [{"role": "system", "content": prompts.REFINE_SYSTEM},
         {"role": "user", "content": prompts.REFINE_USER.format(
             draft=json.dumps({"subject": d["subject"], "body": d["body"]}, ensure_ascii=False),
             instruction=neutralize(instruction), context=context)}],
        json_mode=True)
    out = parse_json(raw)
    subject = str(out.get("subject") or d["subject"])
    body = finalize_body(str(out.get("body") or d["body"]), d["prospect"].get("language", "fr"), settings.sender_name)
    full_ctx = context + "\n" + _format_context(get_kb().search(d["prospect"].get("sector", "") + " offres", k=4))
    report = evaluate_email(subject, body, d["prospect"], full_ctx, d["prospect"].get("language", "fr"))
    quality = {**d["quality"], "score": report.score, "passed": report.passed, "issues": report.issues, "checks": report.checks}
    draft = db.update_draft(draft_id, subject=subject, body=body, status="pending_review", quality=quality,
                            action=f"refined: {instruction[:60]}", actor="agent")
    db.log_metric(session_id, "refine", int((time.time() - t0) * 1000), report.score)
    return {"type": "draft", "message": f"{out.get('change_summary', 'Brouillon modifié.')} Score qualité {report.score}/100.",
            "draft": draft}


def answer_question(session_id: str, question: str) -> dict:
    t0 = time.time()
    hits = get_kb().search(question, k=settings.top_k)
    if not hits:
        db.log_metric(session_id, "kb_question", int((time.time() - t0) * 1000))
        return {"type": "answer", "message": "Je n'ai pas cette information dans la base de connaissances. "
                                             "Je vous conseille de vérifier auprès de l'équipe produit.", "sources": []}
    history = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in db.recent_messages(session_id, settings.history_turns))
    text = get_provider().chat(
        [{"role": "system", "content": prompts.ANSWER_SYSTEM.format(company_name=settings.company_name)},
         {"role": "user", "content": prompts.ANSWER_USER.format(history=history, context=_format_context(hits),
                                                                 question=neutralize(question))}],
        temperature=0.1)
    db.log_metric(session_id, "kb_question", int((time.time() - t0) * 1000))
    return {"type": "answer", "message": text.strip(), "sources": sorted({h["source"] for h in hits})}


# ---------------------------------------------------------------------------
# Point d'entrée conversationnel
# ---------------------------------------------------------------------------
def handle_message(session_id: str, message: str) -> dict:
    check = check_input(message, settings.max_input_chars)
    if not check.ok:
        return {"type": "error", "message": "Message vide."}
    db.add_message(session_id, "user", check.cleaned)
    if "prompt_injection" in check.flags:
        db.add_message(session_id, "assistant", prompts.INJECTION_TEXT, "blocked")
        db.log_metric(session_id, "blocked", 0)
        return {"type": "blocked", "message": prompts.INJECTION_TEXT, "intent": "blocked"}

    state = db.get_session_state(session_id)
    intent = classify(check.cleaned, bool(state["draft_id"]))
    # Gestion du contexte : si l'assistant venait de demander une précision, la réponse la complète.
    last = [m for m in db.recent_messages(session_id, 3) if m["role"] == "assistant"]
    if last and last[-1]["intent"] == "clarification" and intent in ("out_of_scope", "kb_question"):
        intent = "generate_email"
    try:
        if intent == "greeting":
            res = {"type": "answer", "message": prompts.HELP_TEXT}
        elif intent == "out_of_scope":
            res = {"type": "answer", "message": prompts.OUT_OF_SCOPE_TEXT}
        elif intent == "kb_question":
            res = answer_question(session_id, check.cleaned)
        elif intent == "refine":
            res = refine_draft(session_id, state["draft_id"], check.cleaned)
        else:  # generate_email : extraction des infos prospect depuis le texte libre + mémoire de session
            extracted = {}
            try:
                extracted = parse_json(get_provider().chat(
                    [{"role": "system", "content": prompts.EXTRACT_SYSTEM},
                     {"role": "user", "content": neutralize(check.cleaned)}], json_mode=True, temperature=0))
            except LLMError:
                pass
            base = state["prospect"] or {}
            # Nouveau prospect nommé → on repart de zéro, sinon on complète le prospect en mémoire
            if extracted.get("first_name") and extracted.get("first_name") != base.get("first_name"):
                base = {}
            prospect = {**base, **{k: v for k, v in extracted.items() if v}}
            db.set_session_state(session_id, prospect=prospect)
            res = generate_email(session_id, prospect)
    except LLMError as e:
        db.log_metric(session_id, intent, 0, error=str(e))
        res = {"type": "error", "message": f"{e} Réessayez dans un instant ; si le problème persiste, signalez-le."}
    res["intent"] = intent
    db.add_message(session_id, "assistant", res["message"], "clarification" if res["type"] == "clarification" else intent)
    return res
