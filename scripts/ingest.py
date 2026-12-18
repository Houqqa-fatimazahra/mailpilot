"""Reconstruit l'index RAG après modification de data/knowledge_base/*.md.
Usage : python scripts/ingest.py [--kb-dir chemin]"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.config import settings  # noqa: E402
from app.rag import KnowledgeBase  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--kb-dir", default=str(settings.kb_dir))
a = ap.parse_args()
settings.kb_dir = Path(a.kb_dir)
kb = KnowledgeBase()
print(kb.build())
for q in ["tarif NovaFlow Factur", "hébergement des données"]:
    print(q, "→", [(h["source"], h["score"]) for h in kb.search(q)][:2])
