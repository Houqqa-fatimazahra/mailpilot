# Checklist des livrables — vérification par rapport au guide de Dr. Chaabi

Légende : ✅ fourni dans le projet · ⚠️ fourni mais à compléter par le binôme · ❌ à réaliser par le binôme

## A. Les quatre éléments indissociables
| Élément exigé | Où | État |
|---|---|---|
| Chatbot adapté à un besoin identifié | `app/agent.py`, rapport §1 | ✅ |
| Stratégie de génération de réponses | RAG + prompts JSON + régénération (`agent.py`, `prompts.py`) | ✅ |
| Mécanisme de gestion du contexte | sessions SQLite, prospect/brouillon courant, clarification (`db.py`, `agent.py`) | ✅ |
| Méthodes de contrôle de la qualité | `guardrails.py` (12 critères, score /100) + validation humaine | ✅ |
| Plateforme utilisable reliée au backend | `static/index.html` + API FastAPI | ✅ |
| Gestion cohérente des entrées, réponses, erreurs | validation Pydantic, codes 400/401/404/409/429/503, messages en français | ✅ |
| Version déployée accessible | Docker Compose + `docs/DEPLOYMENT.md` | ❌ **déployer réellement et noter l'URL** |
| Instructions de test | `docs/USER_GUIDE.md` § Scénario de test | ✅ |
| Dispositif de remontée des problèmes | bouton + `/api/feedback` + modèle d'issue GitHub | ✅ |
| Stratégie de déploiement décrite | `docs/DEPLOYMENT.md`, rapport §3.6 | ✅ |
| Rapport d'ingénierie type PFE | rapport (doc) | ⚠️ relire, personnaliser, ajouter captures |
| Traçabilité des changements | `docs/CHANGELOG.md`, rapport §6 | ⚠️ ajouter les changements faits après les tests Ollama |
| Justification des technologies | `docs/DECISIONS.md`, rapport §3 | ✅ |

## B. Les sept étapes du rapport
| Étape | Livrable attendu | Où | État |
|---|---|---|---|
| 1. Caractériser | cahier des charges initial, analyse du besoin | rapport §1 | ✅ |
| 2. Décomposer | exigences détaillées, cas d'utilisation, décomposition fonctionnelle | rapport §2 | ✅ |
| 3. Structurer | architecture, prototypes, décisions, implémentation versionnée | rapport §3, `docs/ARCHITECTURE.md`, code | ⚠️ **créer le dépôt Git et committer par étapes** |
| 4. Généraliser | démonstration de transférabilité, limites | rapport §4, `data/kb_transfer`, cas T1–T2 | ⚠️ exécuter T1–T2 avec Ollama |
| 5. Communiquer | rapport, doc technique, guide utilisateur, démonstration | rapport, `README.md`, `docs/` | ❌ **préparer la démonstration (vidéo ou live)** |
| 6. Évaluer | plan de tests, résultats, analyse des erreurs, améliorations | `docs/TEST_PLAN.md`, `eval/`, rapport §6 | ⚠️ **lancer l'évaluation Ollama et remplir le tableau** |
| 7. Réfléchir | bilan réflexif, perspectives | rapport §7 | ⚠️ **réécrire avec votre vécu personnel** |

## C. Avant la soutenance (actions du binôme)
- [ ] Installer Ollama, `ollama pull qwen2.5:7b` et `nomic-embed-text`, lancer l'application.
- [ ] `pytest -q` → 48/48.
- [ ] `python scripts/evaluate.py --provider ollama` (+ `--no-expansion`, + un second modèle) ; reporter les chiffres.
- [ ] Évaluation humaine à l'aveugle des 8 emails G1–G8.
- [ ] Corriger au moins une faiblesse observée et la documenter (CHANGELOG + tableau d'analyse des erreurs).
- [ ] Créer le dépôt GitHub, historique de commits lisible, CI verte.
- [ ] Déployer (Cloudflare Tunnel ou serveur) et faire tester par 3 personnes au moins ; récupérer leurs retours.
- [ ] Captures d'écran dans le rapport (interface, brouillon avec score, refus d'injection, indicateurs).
- [ ] Enregistrer une démonstration de 3–5 min (mode mock en secours si pas de GPU le jour J).
- [ ] Relire chaque section du rapport : **savoir expliquer chaque choix** (l'enseignante questionnera sur le contenu).
- [ ] Préparer les réponses aux questions probables (voir rapport, annexe B).
