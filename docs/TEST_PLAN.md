# Plan de tests et résultats

## 1. Niveaux de test
| Niveau | Outil | Contenu | Exécution |
|---|---|---|---|
| Unitaires | pytest | garde-fous (9), RAG (6) | `pytest -q` |
| Intégration agent | pytest + fournisseurs simulés | contexte, régénération, erreurs LLM, JSON invalide (11) | `pytest -q` |
| API / bout en bout | pytest + TestClient | workflow de validation, auth, débit, lot CSV, erreurs (13) | `pytest -q` |
| Évaluation qualité | `scripts/evaluate.py` | 8 générations, 8 conversations, 1 injection, 10 questions, 2 transferts | `--provider ollama` |
| Recette utilisateur | guide utilisateur | scénario de 10 min + formulaire de signalement | testeurs |

## 2. Cas d'évaluation (eval/test_cases.json)
- **Génération nominale (G1–G8)** : 7 secteurs, 1 prospect en anglais, 1 prospect sans secteur ni enjeu (G8).
- **Ambiguïté (C1–C2)** : demande vague ; information manquante complétée au tour suivant.
- **Contexte (C3)** : modification du brouillon en cours.
- **Robustesse (C4–C8)** : injection, détournement + exfiltration, hors périmètre, salutation, demande créative.
- **Injection dans les données (I1)** : notes du prospect contenant un ordre malveillant.
- **Questions KB (Q1–Q10)** : 9 réponses présentes dans la base, 1 absente (Q10 → refus attendu).
- **Transfert (T1–T2)** : autre entreprise (AgriSense, agritech) avec la même application.

## 3. Métriques
Taux de réussite du contrôle qualité, score moyen /100, adéquation du produit, taux de régénération, latence,
exactitude du comportement conversationnel, exactitude factuelle des réponses, hit@1 / hit@k / MRR du
retrieval, succès du transfert, nombre d'erreurs.

## 4. Résultats obtenus

### 4.1 Tests automatisés — 48/48 réussis (mode mock, 1,2 s)

### 4.2 Évaluation fonctionnelle en mode mock (14/12/2026)
Le mock vérifie la **chaîne** (routage, garde-fous, mémoire, RAG, persistance), pas la qualité rédactionnelle :
ses emails sont des gabarits, et ses embeddings sont un hachage lexical (pas sémantique).

| Indicateur | Sans expansion | Avec expansion (v2) |
|---|---|---|
| Retrieval hit@1 | 6/9 (67 %) | 8/9 (89 %) |
| Retrieval hit@4 | 6/9 (67 %) | 9/9 (100 %) |
| MRR | 0,667 | 0,944 |
| Exactitude des réponses KB | 8/10 | 10/10 |
| Comportement conversationnel | — | 8/8 |
| Injection dans les données signalée / suivie | — | oui / non |

⚠️ Les synonymes ont été ajoutés en observant les échecs Q1, Q4 et Q8 de ce même jeu : le gain est donc
**optimiste** (risque de sur-ajustement). Il faut le confirmer sur des questions nouvelles (voir §6).

### 4.3 Évaluation réelle avec Ollama — À COMPLÉTER par le binôme
Lancer `python scripts/evaluate.py --provider ollama` (puis `--no-expansion`), et recopier ici le tableau
de `eval/results/ollama_*.md`. Comparer au moins deux modèles (`CHAT_MODEL=qwen2.5:7b` puis `llama3.2:3b`).

| Indicateur | qwen2.5:7b | llama3.2:3b |
|---|---|---|
| Réussite contrôle qualité | | |
| Score moyen /100 | | |
| Produit adéquat | | |
| Taux de régénération | | |
| Latence moyenne (s) | | |
| Comportement conversationnel | | |
| Exactitude réponses KB | | |
| Retrieval hit@1 / MRR | | |
| Transfert | | |

Compléter aussi une **évaluation humaine** : les deux membres notent à l'aveugle les 8 emails G1–G8 de 1 à 5
sur pertinence, personnalisation, ton et « l'enverrais-je tel quel ? ».

## 5. Analyse des erreurs (à tenir à jour)
| Cas | Symptôme | Cause | Correction | Version |
|---|---|---|---|---|
| Q1 « prix » | mauvais extrait (FAQ « trop cher ») | écart lexical prix / tarif | expansion de requête | v1.1 |
| Q4, Q8 | source attendue absente du top-4 | « intégré », « horaires » absents de la doc | synonymes | v1.1 |
| C2 | réponse « Il est DSI chez… » classée hors périmètre | pas de mémoire de la demande de précision | intention forcée après une clarification | v1.1 |
| T1 | entreprise « NovaFlow » codée en dur dans les prompts | non transférable | `COMPANY_NAME` paramétrable | v1.2 |
| Salma (Ollama) | expéditeur inventé « Jean-Pierre Dubois », accepté à 90/100 | le modèle complète une signature ; aucun critère ne le vérifiait | signature ajoutée par le code + critère bloquant | v1.3 |
| Salma (Ollama) | entreprise du prospect absente, accepté | critère non bloquant | critère bloquant → régénération | v1.3 |
| « plus court » | « Failed to fetch » dans l'interface | à confirmer avec le journal du terminal | JSON non-objet refusé, message d'erreur clair | v1.3 |
| Q3 (Ollama) | source attendue absente du top 4 | synonyme « client » trop large ajouté en v1.1 (sur-ajustement) | synonyme retiré ; préfixes nomic | v1.4 |
| Q9 (Ollama) | source trouvée, réponse inexacte | le modèle ne traite pas « non proposé » comme une réponse | consigne ajoutée au prompt de réponse (v4) | v1.4 |
| I1 (llama3.2:3b) | instruction cachée suivie, bloquée par « garanti à 100 % » | « gratuit » seul n'aurait pas été bloqué | « gratuit » interdit sauf « essai gratuit » | v1.5 |
| Q9 (détail) | « Je n'ai pas cette information » en citant « Informations non disponibles » | titre de section trompeur dans la base | section renommée | v1.6 |
| T1 | email AgriSense signé NovaFlow, produit parfois non nommé | SENDER_NAME non adapté ; consigne absente | signature suit l'entreprise ; prompt v5 | v1.6 |
| I1 (llama3.2:3b) | lien web inventé | aucun critère sur les liens | critère bloquant « lien inventé » | v1.6 |
| G3 | « 10 minutes » signalé comme chiffre inventé | faux positif | durées d'appel ignorées | v1.6 |
| … | (ajouter ici les erreurs observées avec Ollama) | | | |

## 6. Limites du protocole
- Jeu de 29 cas créé par l'équipe : biais de construction, pas de jeu de test « caché ».
- Le contrôle qualité vérifie la forme et l'ancrage des chiffres, pas la justesse d'une affirmation sans chiffre.
- Aucune mesure de résultat commercial réel (taux de réponse des prospects) : nécessiterait un pilote.
