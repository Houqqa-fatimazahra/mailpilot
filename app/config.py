"""Configuration centralisée (variables d'environnement, valeurs par défaut sûres)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


@dataclass
class Settings:
    # --- LLM ---
    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "ollama"))  # ollama | mock
    ollama_url: str = field(default_factory=lambda: _env("OLLAMA_URL", "http://localhost:11434"))
    chat_model: str = field(default_factory=lambda: _env("CHAT_MODEL", "qwen2.5:7b"))
    embed_model: str = field(default_factory=lambda: _env("EMBED_MODEL", "nomic-embed-text"))
    temperature: float = field(default_factory=lambda: float(_env("TEMPERATURE", "0.4")))
    llm_timeout: float = field(default_factory=lambda: float(_env("LLM_TIMEOUT", "120")))

    # --- RAG ---
    kb_dir: Path = field(default_factory=lambda: Path(_env("KB_DIR", str(BASE_DIR / "data" / "knowledge_base"))))
    chunk_size: int = field(default_factory=lambda: int(_env("CHUNK_SIZE", "700")))
    chunk_overlap: int = field(default_factory=lambda: int(_env("CHUNK_OVERLAP", "120")))
    top_k: int = field(default_factory=lambda: int(_env("TOP_K", "4")))
    query_expansion: bool = field(default_factory=lambda: _env("QUERY_EXPANSION", "true").lower() == "true")
    min_score: float = field(default_factory=lambda: float(_env("MIN_SCORE", "0.25")))

    # --- Application ---
    company_name: str = field(default_factory=lambda: _env("COMPANY_NAME", "NovaFlow Technologies"))
    db_path: Path = field(default_factory=lambda: Path(_env("DB_PATH", str(BASE_DIR / "data" / "mailpilot.db"))))
    outbox_dir: Path = field(default_factory=lambda: Path(_env("OUTBOX_DIR", str(BASE_DIR / "data" / "outbox"))))
    access_token: str = field(default_factory=lambda: _env("APP_ACCESS_TOKEN", ""))  # vide = pas d'auth (dev)
    history_turns: int = field(default_factory=lambda: int(_env("HISTORY_TURNS", "6")))
    max_input_chars: int = field(default_factory=lambda: int(_env("MAX_INPUT_CHARS", "2000")))
    rate_limit_per_min: int = field(default_factory=lambda: int(_env("RATE_LIMIT_PER_MIN", "30")))
    max_regenerations: int = field(default_factory=lambda: int(_env("MAX_REGENERATIONS", "1")))

    # --- Envoi email (désactivé par défaut : écrit un .eml dans outbox/) ---
    smtp_enabled: bool = field(default_factory=lambda: _env("SMTP_ENABLED", "false").lower() == "true")
    smtp_host: str = field(default_factory=lambda: _env("SMTP_HOST", "localhost"))
    smtp_port: int = field(default_factory=lambda: int(_env("SMTP_PORT", "587")))
    smtp_user: str = field(default_factory=lambda: _env("SMTP_USER", ""))
    smtp_password: str = field(default_factory=lambda: _env("SMTP_PASSWORD", ""))
    sender_email: str = field(default_factory=lambda: _env("SENDER_EMAIL", "commercial@novaflow.ma"))
    sender_name: str = field(default_factory=lambda: _env("SENDER_NAME", "Équipe commerciale NovaFlow"))


settings = Settings()
