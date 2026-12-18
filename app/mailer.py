"""Envoi des emails validés. Par défaut (SMTP_ENABLED=false) : écriture d'un fichier .eml
dans data/outbox/ — aucun email réel ne part pendant le développement ou la démo."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from .config import settings


def build_message(to_email: str, to_name: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((settings.sender_name, settings.sender_email))
    msg["To"] = formataddr((to_name, to_email)) if to_name else to_email
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=settings.sender_email.split("@")[-1])
    msg["List-Unsubscribe"] = f"<mailto:{settings.sender_email}?subject=STOP>"
    msg.set_content(body)
    return msg


def send(draft: dict) -> dict:
    p = draft["prospect"]
    to = (p.get("email") or "").strip()
    if not to or "@" not in to:
        raise ValueError("Adresse email du prospect absente ou invalide.")
    msg = build_message(to, f"{p.get('first_name', '')} {p.get('last_name', '')}".strip(), draft["subject"], draft["body"])
    if settings.smtp_enabled:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
            s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
        return {"mode": "smtp", "to": to}
    settings.outbox_dir.mkdir(parents=True, exist_ok=True)
    path = settings.outbox_dir / f"{draft['id']}.eml"
    path.write_bytes(bytes(msg))
    return {"mode": "outbox", "to": to, "file": path.name}
