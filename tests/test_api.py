import io

from app import llm
from app.config import settings
from tests.conftest import PROSPECT


def gen(client):
    return client.post("/api/generate", json={"prospect": PROSPECT}).json()


def test_health(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["llm"]["ok"] and h["kb_chunks"] > 0


def test_human_in_the_loop_workflow(client):
    d = gen(client)["draft"]
    assert client.post(f"/api/drafts/{d['id']}/send").status_code == 409  # pas d'envoi sans validation
    assert client.post(f"/api/drafts/{d['id']}/approve").json()["status"] == "approved"
    sent = client.post(f"/api/drafts/{d['id']}/send").json()
    assert sent["status"] == "sent" and sent["delivery"]["mode"] == "outbox"
    assert (settings.outbox_dir / f"{d['id']}.eml").exists()
    assert client.patch(f"/api/drafts/{d['id']}", json={"body": "x"}).status_code == 409


def test_edit_resets_approval_and_versions(client):
    d = gen(client)["draft"]
    client.post(f"/api/drafts/{d['id']}/approve")
    e = client.patch(f"/api/drafts/{d['id']}", json={"subject": "Nouvel objet"}).json()
    assert e["status"] == "pending_review" and e["version"] == 2
    hist = client.get(f"/api/drafts/{d['id']}").json()["history"]
    assert [h["action"] for h in hist] == ["generated", "approved", "edited"]


def test_send_without_email_is_rejected(client):
    d = client.post("/api/generate", json={"prospect": {**PROSPECT, "email": ""}}).json()["draft"]
    client.post(f"/api/drafts/{d['id']}/approve")
    assert client.post(f"/api/drafts/{d['id']}/send").status_code == 400


def test_chat_session_persistence(client):
    r1 = client.post("/api/chat", json={"message": "bonjour"}).json()
    r2 = client.post("/api/chat", json={"session_id": r1["session_id"], "message": "Quel est le tarif du CRM ?"}).json()
    assert r1["session_id"] == r2["session_id"] and r2["intent"] == "kb_question"
    assert "offres.md" in r2["sources"]


def test_validation_errors(client):
    assert client.post("/api/chat", json={"message": "x" * 5000}).status_code == 422
    assert client.post("/api/feedback", json={"message": "ok", "kind": "hack"}).status_code == 422
    assert client.get("/api/drafts/inconnu").status_code == 404
    assert client.post("/api/drafts/inconnu/approve").status_code == 404


def test_feedback_recorded(client):
    assert client.post("/api/feedback", json={"kind": "bad_answer", "message": "Le prix cité est faux"}).json()["ok"]
    assert client.get("/api/admin/feedback").json()[0]["kind"] == "bad_answer"


def test_auth_token(client, monkeypatch):
    monkeypatch.setattr(settings, "access_token", "secret")
    assert client.post("/api/chat", json={"message": "bonjour"}).status_code == 401
    assert client.post("/api/chat", json={"message": "bonjour"}, headers={"X-Access-Token": "secret"}).status_code == 200


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_min", 3)
    codes = [client.post("/api/chat", json={"message": "bonjour"}).status_code for _ in range(5)]
    assert codes.count(429) == 2


def test_batch_csv(client):
    csv_data = ("first_name,role,company,sector,email\n"
                "Salma,DAF,Atlas Transports,Transport et logistique,s@example.com\n"
                "Youssef,,Medi Distribution,Distribution et commerce,y@example.com\n")
    r = client.post("/api/generate/batch", files={"file": ("p.csv", io.BytesIO(csv_data.encode()), "text/csv")}).json()
    assert [x["type"] for x in r["results"]] == ["draft", "clarification"]


def test_metrics(client):
    gen(client)
    m = client.get("/api/admin/metrics").json()
    assert m["requests"] >= 1 and m["drafts_by_status"]["pending_review"] == 1


def test_llm_unavailable_on_generate_returns_503(client):
    gen(client)
    class Down(llm.MockProvider):
        def chat(self, *a, **k):
            raise llm.LLMError("Service LLM indisponible (ConnectError).")
    llm.set_provider(Down())
    r = client.post("/api/generate", json={"prospect": PROSPECT})
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]


def test_frontend_served(client):
    assert "MailPilot" in client.get("/").text


def test_set_recipient_keeps_approval_then_send(client):
    d = client.post("/api/generate", json={"prospect": {**PROSPECT, "email": ""}}).json()["draft"]
    client.post(f"/api/drafts/{d['id']}/approve")
    assert client.put(f"/api/drafts/{d['id']}/recipient", json={"email": "pas-une-adresse"}).status_code == 400
    r = client.put(f"/api/drafts/{d['id']}/recipient", json={"email": "salma@example.com"}).json()
    assert r["prospect"]["email"] == "salma@example.com" and r["status"] == "approved"
    sent = client.post(f"/api/drafts/{d['id']}/send").json()
    assert sent["status"] == "sent" and sent["delivery"]["mode"] == "outbox"
    assert client.put(f"/api/drafts/{d['id']}/recipient", json={"email": "x@example.com"}).status_code == 409


def test_health_reports_delivery_mode(client):
    assert client.get("/api/health").json()["delivery"] == "outbox"


def test_manual_edit_reruns_quality_check(client):
    d = gen(client)["draft"]
    e = client.patch(f"/api/drafts/{d['id']}", json={"subject": "", "body": "Bonjour."}).json()
    assert e["quality"]["score"] < d["quality"]["score"] and e["quality"]["issues"]
