# Décisions techniques (format ADR résumé)

| # | Décision | Options comparées | Justification |
|---|---|---|---|
| D1 | LLM local via **Ollama** | OpenAI GPT-4o-mini, Gemini, Groq, Ollama | Données prospects (personnelles) ne quittent pas l'infrastructure (loi 09-08) ; coût nul par requête ; fonctionne hors ligne. Contrepartie : latence plus élevée et qualité inférieure aux grands modèles cloud. |
| D2 | Modèle **qwen2.5:7b** (repli `llama3.2:3b`) | llama3.1:8b, mistral:7b, qwen2.5:7b | Bon niveau en français, respect du format JSON, tient sur 8 Go de VRAM / 16 Go de RAM. À confirmer par l'évaluation comparative (voir plan de tests §5). |
| D3 | Embeddings **nomic-embed-text** | mxbai-embed-large, bge-m3 | Léger (≈270 Mo), disponible dans Ollama, multilingue correct. bge-m3 est meilleur en multilingue mais plus lourd : option si le rappel est insuffisant. |
| D4 | Index **numpy + JSON** | ChromaDB, Qdrant, FAISS, pgvector | ≈ 30 extraits : une base vectorielle n'apporte rien à cette échelle. Interface `search()` isolée pour migrer vers Chroma/Qdrant au-delà de ~10 000 extraits. |
| D5 | Recherche **hybride** (0,7 dense + 0,3 mots-clés) | dense seul | Les noms de produits, villes et chiffres sont mieux retrouvés par mots-clés ; les reformulations par le dense. |
| D6 | **Expansion de requête** par synonymes | aucune, reformulation par LLM | Corrige l'écart « prix » / « tarif » observé ; coût nul. La reformulation par LLM ajouterait un appel (latence). |
| D7 | **FastAPI** | Flask, Django, n8n | Validation Pydantic, documentation OpenAPI automatique, asynchrone. n8n (envisagé initialement) est moins testable et moins versionnable que du code. |
| D8 | **SQLite** | PostgreSQL, MongoDB | Zéro administration, suffisant pour une équipe commerciale ; migration PostgreSQL simple si multi-instances. |
| D9 | **Contrôle qualité par règles** + 1 régénération | LLM-juge | Déterministe, explicable, testable, sans coût. Un LLM-juge reste une perspective pour le ton et la pertinence. |
| D10 | **Validation humaine obligatoire** | envoi automatique | Risque d'image et juridique d'un email erroné ; exigence du sujet. |
| D11 | Envoi par défaut en **fichier .eml** | SMTP direct | Aucune fuite d'email réel pendant le développement et la démonstration. |
| D12 | Fournisseur **Mock** | tests contre Ollama | Tests rapides (< 2 s), reproductibles, exécutables en CI sans GPU. |
