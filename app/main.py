"""API FastAPI + service de l'interface web MailPilot."""
from __future__ import annotations

import csv
import io
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, analysis, db, mailer
from .config import BASE_DIR, settings
from .llm import LLMError, get_provider
from .rag import get_kb, reset_kb



@asynccontextmanager
async def lifespan(_app):
    db.init_db()
    try:
        get_kb()
    except LLMError:
        pass  # l'index sera construit au premier appel quand Ollama sera disponible
    yield


EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

app = FastAPI(title="MailPilot — Agent IA de prospection NovaFlow", version="1.0.0", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Sécurité : jeton d'accès + limitation de débit
# ---------------------------------------------------------------------------
_hits: dict[str, deque] = defaultdict(deque)


def guard(request: Request, x_access_token: str | None = Header(default=None)):
    if settings.access_token and x_access_token != settings.access_token:
        raise HTTPException(401, "Jeton d'accès invalide ou manquant.")
    ip = request.client.host if request.client else "?"
    q, now = _hits[ip], time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.rate_limit_per_min:
        raise HTTPException(429, "Trop de requêtes : patientez une minute.")
    q.append(now)


@app.exception_handler(LLMError)
async def llm_error_handler(_, exc: LLMError):
    return JSONResponse(status_code=503, content={"detail": f"{exc} Vérifiez qu'Ollama est démarré."})


# ---------------------------------------------------------------------------
# Schémas
# ---------------------------------------------------------------------------
class ChatIn(BaseModel):
    session_id: str | None = None
    message: str = Field(..., max_length=4000)


class Prospect(BaseModel):
    first_name: str = ""
    last_name: str = ""
    role: str = ""
    company: str = ""
    sector: str = ""
    city: str = ""
    email: str = ""
    pain_points: str = ""
    notes: str = ""
    language: str = "fr"


class GenerateIn(BaseModel):
    session_id: str | None = None
    prospect: Prospect


class DraftEdit(BaseModel):
    subject: str | None = Field(None, max_length=200)
    body: str | None = Field(None, max_length=6000)


class RecipientIn(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)


class FeedbackIn(BaseModel):
    session_id: str | None = None
    draft_id: str | None = None
    kind: str = Field("bug", pattern="^(bug|bad_answer|suggestion|other)$")
    message: str = Field(..., min_length=3, max_length=2000)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    kb = None
    try:
        kb = len(get_kb().chunks)
    except LLMError:
        pass
    return {"status": "ok", "llm": get_provider().health(), "kb_chunks": kb, "auth_required": bool(settings.access_token),
            "delivery": "smtp" if settings.smtp_enabled else "outbox"}


@app.post("/api/chat", dependencies=[Depends(guard)])
def chat(body: ChatIn):
    sid = db.get_or_create_session(body.session_id)
    return {"session_id": sid, **agent.handle_message(sid, body.message)}


@app.post("/api/generate", dependencies=[Depends(guard)])
def generate(body: GenerateIn):
    sid = db.get_or_create_session(body.session_id)
    db.add_message(sid, "user", f"[Fiche prospect] {body.prospect.first_name} — {body.prospect.company}")
    res = agent.generate_email(sid, body.prospect.model_dump())
    db.add_message(sid, "assistant", res["message"], "clarification" if res["type"] == "clarification" else "generate_email")
    return {"session_id": sid, **res}


@app.post("/api/generate/batch", dependencies=[Depends(guard)])
async def generate_batch(file: UploadFile = File(...)):
    """CSV : first_name,last_name,role,company,sector,city,email,pain_points,notes,language (max 20 lignes)."""
    raw = (await file.read()).decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(io.StringIO(raw)))
    if not rows:
        raise HTTPException(400, "CSV vide ou mal formé.")
    if len(rows) > 20:
        raise HTTPException(400, "20 prospects maximum par lot.")
    sid = db.get_or_create_session(None)
    results = []
    for r in rows:
        try:
            res = agent.generate_email(sid, r)
            results.append({"prospect": r.get("company"), "type": res["type"],
                            "draft_id": res.get("draft", {}).get("id"), "message": res["message"]})
        except LLMError as e:
            results.append({"prospect": r.get("company"), "type": "error", "message": str(e)})
    return {"session_id": sid, "results": results}


@app.get("/api/drafts", dependencies=[Depends(guard)])
def drafts(status: str | None = None):
    return db.list_drafts(status)


@app.get("/api/drafts/{draft_id}", dependencies=[Depends(guard)])
def draft(draft_id: str):
    d = db.get_draft(draft_id)
    if not d:
        raise HTTPException(404, "Brouillon introuvable.")
    return {**d, "history": db.draft_history(draft_id)}


@app.get("/api/drafts/{draft_id}/analysis", dependencies=[Depends(guard)])
def draft_analysis(draft_id: str):
    """Mesures de relecture (lisibilité, personnalisation, CTA, spam…), calculées sans appel LLM."""
    d = db.get_draft(draft_id)
    if not d:
        raise HTTPException(404, "Brouillon introuvable.")
    return analysis.analyze(d)


@app.put("/api/drafts/{draft_id}/recipient", dependencies=[Depends(guard)])
def set_recipient(draft_id: str, body: RecipientIn):
    """Ajoute ou corrige l'adresse du prospect. Le contenu ne change pas, donc la validation est conservée."""
    d = db.get_draft(draft_id)
    if not d:
        raise HTTPException(404, "Brouillon introuvable.")
    if d["status"] == "sent":
        raise HTTPException(409, "Email déjà envoyé : destinataire non modifiable.")
    email = body.email.strip()
    if not EMAIL_RE.fullmatch(email):
        raise HTTPException(400, "Adresse email invalide.")
    return db.set_draft_email(draft_id, email)


@app.patch("/api/drafts/{draft_id}", dependencies=[Depends(guard)])
def edit_draft(draft_id: str, body: DraftEdit):
    d = db.get_draft(draft_id)
    if not d:
        raise HTTPException(404, "Brouillon introuvable.")
    if d["status"] == "sent":
        raise HTTPException(409, "Email déjà envoyé : modification impossible.")
    subject = body.subject if body.subject is not None else d["subject"]
    text = body.body if body.body is not None else d["body"]
    try:  # le contrôle qualité suit le texte modifié à la main
        quality = agent.recheck_quality(d, subject, text)
    except LLMError:
        quality = None
    return db.update_draft(draft_id, subject=body.subject, body=body.body, status="pending_review", quality=quality,
                           action="edited", actor="user")


@app.post("/api/drafts/{draft_id}/{action}", dependencies=[Depends(guard)])
def review(draft_id: str, action: str):
    d = db.get_draft(draft_id)
    if not d:
        raise HTTPException(404, "Brouillon introuvable.")
    if action == "approve":
        if d["status"] == "sent":
            raise HTTPException(409, "Déjà envoyé.")
        return db.update_draft(draft_id, status="approved", action="approved", actor="user")
    if action == "reject":
        if d["status"] == "sent":
            raise HTTPException(409, "Déjà envoyé.")
        return db.update_draft(draft_id, status="rejected", action="rejected", actor="user")
    if action == "send":
        if d["status"] != "approved":  # règle métier : jamais d'envoi sans validation humaine
            raise HTTPException(409, "L'email doit être validé par un humain avant l'envoi.")
        try:
            info = mailer.send(d)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        except OSError as e:
            raise HTTPException(502, f"Échec de l'envoi SMTP : {e}") from e
        return {**db.update_draft(draft_id, status="sent", action=f"sent:{info['mode']}", actor="user"), "delivery": info}
    raise HTTPException(400, "Action inconnue (approve | reject | send).")


@app.post("/api/feedback", dependencies=[Depends(guard)])
def feedback(body: FeedbackIn):
    db.add_feedback(body.session_id, body.draft_id, body.kind, body.message)
    return {"ok": True, "message": "Merci, votre signalement a été enregistré."}


@app.get("/api/admin/feedback", dependencies=[Depends(guard)])
def feedback_list():
    return db.list_feedback()


@app.get("/api/admin/metrics", dependencies=[Depends(guard)])
def metrics():
    return db.metrics_summary()


@app.post("/api/admin/reindex", dependencies=[Depends(guard)])
def reindex():
    reset_kb()
    kb = get_kb()
    return {"chunks": len(kb.chunks)}


@app.get("/api/kb/search", dependencies=[Depends(guard)])
def kb_search(q: str):
    return get_kb().search(q)


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(BASE_DIR / "static" / "index.html")
