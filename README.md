# MailPilot — Agent IA de génération d'emails commerciaux personnalisés (LLM + RAG)

Projet « IA générative textuelle » — Binôme 12 : **Fatima Zahra Houqqa & Oumaima Channani**
Encadrante : Dr. Hasnââ Chaabi

MailPilot aide les commerciaux de **NovaFlow Technologies** (PME SaaS fictive, Casablanca) à rédiger des emails
de prospection personnalisés. L'agent analyse la fiche du prospect, retrouve dans la base de connaissances de
l'entreprise les offres, preuves clients et règles de rédaction pertinentes (RAG), rédige l'email avec un LLM
local (Ollama), le contrôle automatiquement (score qualité /100), puis le soumet à **validation humaine
obligatoire** avant tout envoi.

## Démarrage rapide

### Option A — Docker (recommandé pour le déploiement)
```bash
cp .env.example .env            # puis changez APP_ACCESS_TOKEN
docker compose up -d --build    # 1er lancement : téléchargement des modèles (~5 Go)
open http://localhost:8000
```

### Option B — Local (développement)
```bash
# Prérequis : Python 3.11+, Ollama (https://ollama.com) démarré
./scripts/run_dev.sh            # crée le venv, télécharge les modèles, lance l'API sur :8000
```

### Option C — Démo sans modèle (mode mock)
```bash
pip install -r requirements-dev.txt
LLM_PROVIDER=mock uvicorn app.main:app --port 8000
```
Le mode mock produit des réponses déterministes : il sert aux tests et à la démonstration de la plateforme,
**pas** à juger la qualité rédactionnelle.

## Tests et évaluation
```bash
pytest -q                                          # 61 tests automatisés (mode mock)
node --test tests/js/*.test.js                     # 12 tests de l'analyse de phrase (écran d'ouverture)
python scripts/evaluate.py --provider ollama       # évaluation réelle sur eval/test_cases.json
python scripts/evaluate.py --provider ollama --no-expansion   # ablation RAG
```
Résultats écrits dans `eval/results/`.

## Structure
```
app/            backend FastAPI
  main.py         routes API, sécurité (jeton, limitation de débit), gestion d'erreurs
  agent.py        routage d'intention, génération, régénération, modification, Q/R
  rag.py          découpage, index vectoriel + mots-clés (hybride), expansion de requête
  guardrails.py   anti-injection, contrôle qualité (10 critères, score /100)
  llm.py          fournisseurs Ollama et Mock
  prompts.py      prompts versionnés
  db.py           SQLite : sessions, mémoire, brouillons versionnés, audit, retours, métriques
  mailer.py       envoi SMTP ou fichier .eml (par défaut)
static/         interface web (écran d'ouverture en une phrase, chat, revue/validation, indicateurs)
data/           base de connaissances NovaFlow, jeu de transfert AgriSense, CSV d'exemple
eval/           cas de test et résultats
scripts/        évaluation, réindexation, lancement local
docs/           architecture, déploiement, guide utilisateur, plan de tests, décisions, changelog
```

## Documentation
- [Architecture](docs/ARCHITECTURE.md) · [Décisions techniques](docs/DECISIONS.md)
- [Déploiement](docs/DEPLOYMENT.md) · [Guide utilisateur](docs/USER_GUIDE.md)
- [Plan de tests](docs/TEST_PLAN.md) · [Journal des évolutions](docs/CHANGELOG.md)
- [Checklist des livrables](docs/LIVRABLES_CHECKLIST.md)

## API (extrait)
| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/health` | état du LLM et de l'index |
| POST | `/api/chat` | message conversationnel (session) |
| GET | `/api/drafts/{id}/analysis` | mesures de relecture : lisibilité, personnalisation, CTA, risque spam, suggestions |
| PUT | `/api/drafts/{id}/recipient` | ajoute ou corrige l'adresse du prospect avant l'envoi (la validation est conservée) |
| POST | `/api/generate` | génération à partir d'un prospect (champs extraits de la phrase saisie) |
| POST | `/api/generate/batch` | génération par lot (CSV, 20 max) |
| GET/PATCH | `/api/drafts/{id}` | consulter / modifier un brouillon |
| POST | `/api/drafts/{id}/approve\|reject\|send` | validation humaine puis envoi |
| POST | `/api/feedback` | signaler un problème |
| GET | `/api/admin/metrics` | indicateurs |
Documentation interactive : `http://localhost:8000/docs`.

> NovaFlow, AgriSense et leurs clients sont **fictifs** ; toute ressemblance est fortuite.
