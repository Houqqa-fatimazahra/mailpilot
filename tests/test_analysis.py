"""Analyse de relecture : mesures déterministes calculées à partir du texte."""
from app import analysis
from tests.conftest import PROSPECT

SIG = "\n\nBien cordialement,\nÉquipe commerciale NovaFlow\n\nPour ne plus recevoir nos emails, répondez simplement STOP."


def draft(body, subject="Atlas Transports : vos délais de paiement", prospect=None):
    return {"id": "d1", "version": 1, "subject": subject, "body": body + SIG,
            "prospect": prospect or {**PROSPECT, "pain_points": "retards de paiement clients"}, "quality": {"score": 90, "issues": []}}


GOOD = ("Bonjour Salma,\n\nChez Atlas Transports, les retards de paiement clients pèsent sur la trésorerie. "
        "Sahara Logistique a réduit ses délais de 72 à 41 jours avec NovaFlow Factur.\n\n"
        "Seriez-vous disponible pour un échange de 15 minutes la semaine prochaine ?")


def test_signature_and_opt_out_are_not_analysed():
    assert "STOP" not in analysis._content(GOOD + SIG)
    assert analysis._content(GOOD + SIG).endswith("?")


def test_good_email_scores():
    a = analysis.analyze(draft(GOOD))
    assert a["cta"]["strength"] == "forte"
    assert a["spam"]["level"] == "faible"
    assert a["personalization"]["score"] >= 60
    assert any(p["addressed"] for p in a["pains"]["from_brief"])
    assert 0 < a["readability"]["score"] <= 100 and a["readability"]["words"] > 20


def test_missing_cta_and_spam_are_flagged():
    a = analysis.analyze(draft("Bonjour, OFFRE EXCLUSIVE et GRATUIT !!! Cliquez ici : www.promo.com www.promo2.com"))
    assert a["cta"]["strength"] == "absent"
    assert a["spam"]["level"] == "élevé"
    assert any("question" in s for s in a["suggestions"])


def test_free_trial_is_a_real_offer_not_spam():
    a = analysis.analyze(draft(GOOD.replace("Seriez", "Un essai gratuit de 14 jours est possible. Seriez")))
    assert "gratuit" not in " ".join(a["spam"]["reasons"])


def test_unaddressed_pain_point_suggestion():
    a = analysis.analyze(draft("Bonjour Salma, NovaFlow aide les équipes. Seriez-vous disponible pour un appel ?"))
    assert any("retards de paiement" in s for s in a["suggestions"])


def test_no_reply_rate_is_invented():
    a = analysis.analyze(draft(GOOD))
    assert not any("reply" in k or "reponse" in k for k in a)


def test_api_route(client):
    d = client.post("/api/generate", json={"prospect": PROSPECT}).json()["draft"]
    r = client.get(f"/api/drafts/{d['id']}/analysis")
    assert r.status_code == 200 and {"readability", "personalization", "cta", "spam", "suggestions"} <= set(r.json())
    assert client.get("/api/drafts/inconnu/analysis").status_code == 404


def test_ordinary_business_words_are_not_spam():
    a = analysis.analyze(draft(GOOD.replace("Sahara", "Pour gagner du temps, Sahara")))
    assert a["spam"]["level"] == "faible" and a["spam"]["points"] == 0


def test_short_job_title_is_recognised():
    a = analysis.analyze(draft(GOOD.replace("Chez Atlas", "En tant que DAF chez Atlas"), prospect={**PROSPECT, "role": "DAF"}))
    assert next(i for i in a["personalization"]["items"] if i["field"] == "role")["found"]


def test_cta_souhaitez_vous():
    from app.analysis import cta
    assert cta("Bonjour. Souhaitez-vous discuter de cette possibilité ?")["strength"] != "absent"
