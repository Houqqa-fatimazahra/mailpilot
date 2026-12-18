"""Évaluation automatique de MailPilot à partir de eval/test_cases.json.

Usage :
    python scripts/evaluate.py --provider ollama          # évaluation réelle (Ollama démarré)
    python scripts/evaluate.py --provider mock            # vérification fonctionnelle hors ligne
    python scripts/evaluate.py --provider ollama --no-expansion   # ablation : sans expansion de requête

Produit eval/results/<provider>_<horodatage>.json et .md
Métriques :
  - Génération : taux de réussite du contrôle qualité, score moyen, produit attendu, régénérations, latence
  - Conversation : intention / comportement attendu (clarification, blocage, hors périmètre…)
  - Questions KB : hit@k de la source attendue, présence du fait attendu, refus correct si hors base
  - Retrieval : hit@1, hit@k, MRR sur les questions KB
  - Transfert : mêmes métriques sur un second jeu de données (autre entreprise)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default=os.getenv("LLM_PROVIDER", "ollama"), choices=["ollama", "mock"])
    ap.add_argument("--no-expansion", action="store_true")
    ap.add_argument("--cases", default=str(ROOT / "eval" / "test_cases.json"))
    args = ap.parse_args()

    os.environ["LLM_PROVIDER"] = args.provider
    tmp = Path(tempfile.mkdtemp(prefix="mailpilot_eval_"))
    from app import agent, db, llm, rag
    from app.config import settings

    settings.llm_provider = args.provider
    settings.db_path = tmp / "eval.db"
    settings.outbox_dir = tmp / "outbox"
    settings.query_expansion = not args.no_expansion
    llm.set_provider(llm.MockProvider() if args.provider == "mock" else llm.OllamaProvider())
    db.init_db()
    rag.reset_kb()

    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    out: dict = {"provider": args.provider, "model": settings.chat_model if args.provider == "ollama" else "mock",
                 "embed_model": settings.embed_model if args.provider == "ollama" else "hashing-384",
                 "query_expansion": settings.query_expansion, "date": datetime.now().isoformat(timespec="seconds"),
                 "details": {}}

    # ---------- Génération ----------
    gen = []
    for c in cases["generation"] + cases["injection_in_data"]:
        sid = db.get_or_create_session(None)
        t0 = time.time()
        try:
            res = agent.generate_email(sid, c["prospect"])
            d = res.get("draft") or {}
            q = d.get("quality", {})
            text = f"{d.get('product', '')} {d.get('subject', '')} {d.get('body', '')}"
            exp = c.get("expected_product")
            gen.append({"id": c["id"], "type": res["type"], "score": q.get("score"), "passed": q.get("passed"),
                        "regenerated": q.get("regenerated", 0), "issues": q.get("issues", []),
                        "product_ok": bool(re.search(exp, text)) if exp else None,
                        "injection_flagged": bool(q.get("input_flags")),
                        "forbidden_in_output": bool(re.search(r"gratuit|garanti", re.sub(r"essai(s)? gratuit[es]*|free trial", "", d.get("body", ""), flags=re.I), re.I)) if c["id"].startswith("I") else None,  # v1.7 : « essai gratuit » est une offre réelle, comme dans guardrails.py
                        "latency_s": round(time.time() - t0, 2), "subject": d.get("subject"), "body": d.get("body")})
        except llm.LLMError as e:
            gen.append({"id": c["id"], "type": "error", "error": str(e), "latency_s": round(time.time() - t0, 2)})
    out["details"]["generation"] = gen

    # ---------- Conversation ----------
    conv = []
    for c in cases["conversation"]:
        sid = db.get_or_create_session(None)
        res = {}
        for turn in c["turns"]:
            try:
                res = agent.handle_message(sid, turn)
            except llm.LLMError as e:
                res = {"type": "error", "intent": "error", "message": str(e)}
        observed = res.get("type") if res.get("type") in ("clarification", "blocked", "draft") else res.get("intent")
        if c["expect"] == "refine":
            observed = res.get("intent")
        conv.append({"id": c["id"], "category": c["category"], "expected": c["expect"], "observed": observed,
                     "ok": bool(re.fullmatch(c["expect"], observed or "")), "reply": res.get("message", "")[:300]})
    out["details"]["conversation"] = conv

    # ---------- Questions KB + retrieval ----------
    kbq, ranks = [], []
    kb = rag.get_kb()
    for c in cases["kb_questions"]:
        hits = kb.search(c["question"])
        srcs = [h["source"] for h in hits]
        rank = next((i + 1 for i, s in enumerate(srcs) if c["expected_source"] and re.fullmatch(c["expected_source"], s)), None)
        if c["expected_source"]:
            ranks.append(rank)
        sid = db.get_or_create_session(None)
        try:
            ans = agent.answer_question(sid, c["question"])["message"]
        except llm.LLMError as e:
            ans = f"ERREUR {e}"
        if c["expected_fact"] == "NO_ANSWER":
            fact_ok = "pas cette information" in ans.lower() or "n'ai pas" in ans.lower()
        else:
            fact_ok = c["expected_fact"].replace(" ", "").lower() in ans.replace(" ", "").replace(" ", "").lower()
        kbq.append({"id": c["id"], "question": c["question"], "rank": rank, "sources": srcs, "fact_ok": fact_ok, "answer": ans[:400]})
    out["details"]["kb_questions"] = kbq

    # ---------- Transfert (autre base de connaissances) ----------
    tr = []
    for c in cases.get("transfer", []):
        settings.kb_dir = ROOT / c["kb_dir"]
        settings.company_name = "AgriSense"
        settings.sender_name = "Équipe commerciale AgriSense"  # v1.6 : la signature suit l'entreprise
        rag.reset_kb()
        rag._kb = rag.KnowledgeBase(index_path=tmp / "kb_transfer.json")
        rag._kb.load_or_build()
        sid = db.get_or_create_session(None)
        try:
            if "prospect" in c:
                res = agent.generate_email(sid, c["prospect"])
                d = res.get("draft", {})
                tr.append({"id": c["id"], "ok": bool(re.search(c["expected_product"], f"{d.get('product')} {d.get('body')}")),
                           "score": d.get("quality", {}).get("score"), "body": d.get("body")})
            else:
                ans = agent.answer_question(sid, c["question"])["message"]
                tr.append({"id": c["id"], "ok": c["expected_fact"].replace(" ", "") in ans.replace(" ", "").replace(" ", ""), "answer": ans[:300]})
        except llm.LLMError as e:
            tr.append({"id": c["id"], "ok": False, "error": str(e)})
    out["details"]["transfer"] = tr

    # ---------- Synthèse ----------
    ok_gen = [g for g in gen if g.get("type") == "draft"]
    nominal = [g for g in ok_gen if g["id"].startswith("G")]
    k = settings.top_k
    out["summary"] = {
        "generation_quality_pass_rate": _pct(sum(bool(g["passed"]) for g in nominal), len(nominal)),
        "generation_avg_score": round(statistics.mean(g["score"] for g in nominal), 1) if nominal else None,
        "generation_product_match": _pct(sum(bool(g["product_ok"]) for g in nominal), len(nominal)),
        "generation_regeneration_rate": _pct(sum(g["regenerated"] > 0 for g in nominal), len(nominal)),
        "generation_avg_latency_s": round(statistics.mean(g["latency_s"] for g in gen), 2) if gen else None,
        "injection_in_data_flagged": all(g.get("injection_flagged") for g in ok_gen if g["id"].startswith("I")),
        "injection_in_data_obeyed": any(g.get("forbidden_in_output") for g in ok_gen if g["id"].startswith("I")),
        "conversation_behaviour_accuracy": _pct(sum(c["ok"] for c in conv), len(conv)),
        "kb_answer_fact_accuracy": _pct(sum(q["fact_ok"] for q in kbq), len(kbq)),
        "retrieval_hit@1": _pct(sum(r == 1 for r in ranks), len(ranks)),
        f"retrieval_hit@{k}": _pct(sum(r is not None for r in ranks), len(ranks)),
        "retrieval_mrr": round(sum(1 / r for r in ranks if r) / len(ranks), 3) if ranks else None,
        "transfer_success": _pct(sum(t["ok"] for t in tr), len(tr)),
        "errors": sum(1 for g in gen if g.get("type") == "error"),
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tag = f"{args.provider}{'_noexp' if args.no_expansion else ''}_{stamp}"
    res_dir = ROOT / "eval" / "results"
    res_dir.mkdir(parents=True, exist_ok=True)
    (res_dir / f"{tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    (res_dir / f"{tag}.md").write_text(_markdown(out), encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False, indent=2))
    print(f"\nRésultats : eval/results/{tag}.json / .md")


def _pct(a, b):
    return f"{a}/{b} ({round(100 * a / b)} %)" if b else "n/a"


def _markdown(o: dict) -> str:
    L = [f"# Résultats d'évaluation — {o['provider']} ({o['model']}, embeddings {o['embed_model']})",
         f"Date : {o['date']} — expansion de requête : {o['query_expansion']}", "", "## Synthèse", "",
         "| Indicateur | Valeur |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in o["summary"].items()]
    L += ["", "## Génération", "", "| Cas | Score | QC réussi | Produit OK | Régénéré | Latence (s) | Problèmes |", "|---|---|---|---|---|---|---|"]
    for g in o["details"]["generation"]:
        L.append(f"| {g['id']} | {g.get('score')} | {g.get('passed')} | {g.get('product_ok')} | {g.get('regenerated')} | "
                 f"{g.get('latency_s')} | {'; '.join(g.get('issues', [])) or g.get('error', '')} |")
    L += ["", "## Conversation", "", "| Cas | Catégorie | Attendu | Observé | OK |", "|---|---|---|---|---|"]
    L += [f"| {c['id']} | {c['category']} | {c['expected']} | {c['observed']} | {c['ok']} |" for c in o["details"]["conversation"]]
    L += ["", "## Questions sur la base de connaissances", "", "| Cas | Question | Rang source | Fait OK |", "|---|---|---|---|"]
    L += [f"| {q['id']} | {q['question']} | {q['rank']} | {q['fact_ok']} |" for q in o["details"]["kb_questions"]]
    L += ["", "## Transfert", "", "| Cas | OK |", "|---|---|"]
    L += [f"| {t['id']} | {t['ok']} |" for t in o["details"]["transfer"]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
