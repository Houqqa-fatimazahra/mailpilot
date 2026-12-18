import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["LLM_PROVIDER"] = "mock"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Chaque test : base SQLite, index et outbox temporaires, fournisseur mock."""
    from app import llm, rag
    from app.config import settings
    monkeypatch.setattr(settings, "db_path", tmp_path / "test.db")
    monkeypatch.setattr(settings, "outbox_dir", tmp_path / "outbox")
    monkeypatch.setattr(settings, "access_token", "")
    monkeypatch.setattr(settings, "rate_limit_per_min", 1000)
    monkeypatch.setattr(settings, "llm_provider", "mock")
    llm.set_provider(llm.MockProvider())
    rag.reset_kb()
    from app.main import _hits
    _hits.clear()
    from app import db
    db.init_db()
    yield
    rag.reset_kb()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


PROSPECT = {"first_name": "Salma", "last_name": "Idrissi", "role": "Directrice financière",
            "company": "Atlas Transports", "sector": "Transport et logistique", "city": "Casablanca",
            "email": "salma@example.com", "pain_points": "retards de paiement", "notes": "", "language": "fr"}
