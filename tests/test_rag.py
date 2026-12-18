from app import rag
from app.config import settings
from app.rag import get_kb, split_markdown


def test_chunking_overlap_and_sections(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("# Titre\n" + "Phrase de test numéro un. " * 80 + "\n## Autre\nTexte court.", encoding="utf-8")
    chunks = split_markdown(f, 300, 50)
    assert len(chunks) >= 3
    assert any(c.section == "Autre" for c in chunks)
    assert all(len(c.text) <= 300 + 20 for c in chunks)


def test_index_built_from_kb():
    kb = get_kb()
    assert len(kb.chunks) > 10
    assert {c.source for c in kb.chunks} >= {"offres.md", "references_clients.md"}


def test_search_finds_expected_source():
    hits = get_kb().search("tarif NovaFlow Factur factures")
    assert hits and hits[0]["source"] == "offres.md"


def test_query_expansion_improves_lexical_gap(monkeypatch):
    monkeypatch.setattr(settings, "query_expansion", True)
    with_exp = get_kb().search("Quel est le prix de NovaFlow Factur ?")
    assert with_exp[0]["source"] == "offres.md"


def test_unknown_topic_returns_little():
    hits = get_kb().search("recette du couscous aux sept légumes", min_score=0.3)
    assert len(hits) == 0


def test_index_cache_reused():
    get_kb()
    rag.reset_kb()
    kb2 = rag.KnowledgeBase()
    assert kb2.load_or_build()["status"] == "loaded"


def test_v14_client_synonym_no_longer_pollutes_hosting_question():
    """Régression v1.4 : Q3 échouait avec Ollama à cause du synonyme « client »."""
    from app.rag import expand_query
    assert "résultat" not in expand_query("Où sont hébergées les données des clients ?")
    srcs = [h["source"] for h in get_kb().search("Où sont hébergées les données des clients ?")]
    assert {"entreprise.md", "faq_objections.md"} & set(srcs)


def test_nomic_prefixes_applied(monkeypatch):
    from app.llm import OllamaProvider
    sent = {}

    class FakeResp:
        def raise_for_status(self): pass
        def json(self): return {"embeddings": [[0.1]]}

    p = OllamaProvider(embed_model="nomic-embed-text")
    monkeypatch.setattr(p.client, "post", lambda url, json: sent.update(json) or FakeResp())
    p.embed(["prix"], kind="query")
    assert sent["input"] == ["search_query: prix"]
    p.embed(["doc"], kind="document")
    assert sent["input"] == ["search_document: doc"]
