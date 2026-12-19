# Architecture de MailPilot

## Vue d'ensemble
```mermaid
flowchart LR
  U[Commercial<br/>navigateur] -->|HTTP + jeton| UI[Interface web<br/>static/index.html]
  UI --> API[FastAPI<br/>app/main.py]
  API --> AG[Agent<br/>app/agent.py]
  AG --> GR[Garde-fous<br/>guardrails.py]
  AG --> RAG[RAG hybride<br/>rag.py]
  RAG --> KB[(Base de connaissances<br/>Markdown)]
  RAG --> IDX[(Index vecteurs<br/>kb_index.json)]
  AG --> LLM[Ollama<br/>qwen2.5:7b + nomic-embed-text]
  AG --> DB[(SQLite<br/>sessions, brouillons, audit,<br/>retours, métriques)]
  API --> MAIL[Mailer<br/>SMTP ou .eml]
```

## Pipeline de génération
```mermaid
sequenceDiagram
  participant C as Commercial
  participant A as Agent
  participant R as RAG
  participant L as LLM (Ollama)
  participant Q as Contrôle qualité
  C->>A: fiche prospect (ou message libre)
  A->>A: validation + neutralisation des entrées
  A->>A: champs obligatoires ? sinon demande de précision
  A->>R: requête = secteur + poste + enjeux + notes (+ expansion)
  R-->>A: top-k extraits (score hybride 0,7 cosinus + 0,3 mots-clés)
  A->>L: prompt système strict + prospect + contexte (JSON)
  L-->>A: {subject, body, product}
  A->>Q: 12 critères → score /100
  alt échec
    A->>L: régénération avec la liste des problèmes (1 fois)
  end
  A-->>C: brouillon « à relire » + score + sources
  C->>A: modifier / valider / rejeter
  C->>A: envoyer (seulement si validé)
```

## Gestion du contexte
- **Session** (id stocké côté navigateur) : les messages sont persistés en SQLite ; les 6 derniers tours sont
  injectés pour les questions sur la base de connaissances.
- **État de session** : prospect courant et brouillon courant. Une réponse à une demande de précision complète
  le prospect en mémoire ; « plus court » s'applique au brouillon courant.
- **Brouillons versionnés** : chaque génération, modification, validation et envoi est journalisé (`draft_history`).

## Routage d'intention
Le LLM classe le message (JSON, température 0) en `generate_email`, `refine`, `kb_question`, `greeting`,
`out_of_scope`. Des règles (expressions régulières) servent de repli si le LLM échoue, renvoie une intention
inconnue ou une confiance < 0,5. Les salutations sont traitées par règle (aucun appel LLM).

## Contrôle qualité (guardrails.py)
| Critère | Poids | Bloquant |
|---|---|---|
| Objet présent (3–80 caractères) | 10 | |
| Longueur 60–230 mots | 10 | |
| Aucun champ à compléter ([Nom], {{x}}) | 15 | oui |
| Prénom du prospect présent | 10 | |
| Entreprise du prospect présente | 10 | |
| Appel à l'action | 10 | |
| Mention de désinscription | 10 | |
| Aucune promesse interdite | 10 | oui |
| Chiffres présents dans le contexte RAG (anti-hallucination) | 10 | oui |
| Langue correcte | 5 | oui |
Réussite = score ≥ 80 **et** aucun critère bloquant en échec.

## Sécurité
- Jeton d'accès (`APP_ACCESS_TOKEN`, en-tête `X-Access-Token`) et limitation à 30 requêtes/min/IP.
- Détection d'injection de prompt dans le chat (blocage) et dans les données prospect (neutralisation + alerte).
- Données prospect encadrées comme « données, pas instructions » dans le prompt ; balises retirées.
- Aucun envoi sans statut `approved` ; un brouillon modifié repasse « à relire ».
- LLM et données en local : aucune donnée prospect n'est envoyée à un service tiers.
- Conteneur exécuté avec un utilisateur non root.
