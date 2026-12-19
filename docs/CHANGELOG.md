# Journal des évolutions

## v5.4 — Présentation inventée retirée par le code (19/12/2026)
- Au passage 1 de l'évaluation du 18/12, qwen2.5:7b commençait 2 emails sur 8 par « Je m'appelle Jean-Luc… »
  malgré la consigne du prompt, ce qui provoquait 6 régénérations sur 8 et +12 s de latence moyenne.
  La phrase de présentation est maintenant retirée par le code avant le contrôle qualité (comme la signature depuis v1.3).
- 1 test de régression construit à partir de la sortie réelle (64 au total).

## v5.3 — Contrôle qualité après modification manuelle (19/12/2026)
- Corriger un email à la main relance le contrôle qualité : le score et les points à vérifier suivent le nouveau texte
  (avant, l'ancien score restait affiché).
- Analyse : « Souhaitez-vous… ? », « Voulez-vous… ? » et « discuter » sont reconnus comme une demande finale.
- Le contrôle compte 12 critères (documentation corrigée ; l'interface dit « contrôle qualité automatique »).
- 2 nouveaux tests (63 au total).

## v5.2 — Mouvement et retours (19/12/2026)
Même mise en page et mêmes couleurs ; seulement l'expérience (`static/motion.css` + quelques fonctions JS).
- Réflexion de l'IA pendant la rédaction : 5 étapes qui suivent le vrai traitement (lecture de la demande, besoins,
  recherche dans la base, choix de l'offre et rédaction avec chronomètre, contrôle qualité). Les détails affichés
  viennent de la demande puis de la vraie réponse (documents consultés, offre retenue, score). L'email n'apparaît
  qu'à la fin. Pas d'étape inventée (MailPilot ne lit pas de site web).
- Indicateur de confiance sur l'email, calculé à partir du contrôle qualité (score et critères respectés).
- Transitions entre écrans (fondu + glissement, 220 ms), pastille active qui glisse dans la barre latérale,
  soulèvement des cartes, halo des champs, menus et fenêtres qui apparaissent en douceur.
- Révélation progressive : étapes, analyse, email, puis boutons.
- Squelettes de chargement sur l'accueil et les réglages ; états vides avec icône et action.
- Confirmations : coche animée dans les notifications (email rédigé, validé, connaissances mises à jour).
- Réglages : ligne « Envoi » (démonstration ou SMTP). Animations coupées si le système le demande.

## v5.1 — Envoi plus clair (19/12/2026)
- Si le prospect n'a pas d'adresse, la fenêtre d'envoi demande l'adresse au lieu d'échouer
  (nouvelle route `PUT /api/drafts/{id}/recipient` ; le contenu ne change pas, donc la validation est conservée).
- `/api/health` indique le mode d'envoi (`delivery` : `outbox` ou `smtp`). En mode démo, la fenêtre et l'écran final
  disent clairement que l'email est enregistré dans `data/outbox/` et que rien ne part sur Internet.
- 2 nouveaux tests (61 au total).

## Interface v5 — Design d'après la maquette de Fatima (19/12/2026)
Nouvelle interface claire, construite à partir de la maquette fournie (bordeaux ; variante orange).
- Design system (`static/theme.css`) : fond rosé très léger, cartes blanches, police Plus Jakarta Sans
  (auto-hébergée, licence SIL OFL). Couleur d'accent bordeaux par défaut ou orange ; thème clair ou sombre.
- Nouvelle page d'accueil (`static/home.css`) : « Transformez vos prospects en opportunités », avion en papier et
  tuiles flottantes (SVG originaux), parcours du dernier email, emails récents, activité sur 7 ou 30 jours, assistant IA
  (robot SVG original) relié au vrai copilote (`/api/chat`).
- Navigation : Accueil, Espace IA (rédaction et relecture), Brouillons, Analyses, Connaissances (recherche dans la
  base), Réglages.
- Nouvelle page Réglages : thème, couleur, prénom, jeton d'accès, état du modèle et de la base, réindexation
  (`POST /api/admin/reindex`).
- Écarts volontaires avec la maquette : aucun chiffre inventé (« 248 emails », « 42 % de réponse ») ; le taux de
  réponse est remplacé par la part d'emails validés, faute de données de réponses réelles. Pas de bouton « Watch
  Demo » vidéo : « Voir un exemple » écrit un prospect d'exemple sous les yeux de l'utilisateur.

## Interface v4.2 — Couleurs « Bleu nuit » et accueil neutre (19/12/2026)
- Couleurs : ciel bleu nuit, dégradé bleu → cyan électrique → turquoise (lumière des instruments d'un cockpit de nuit),
  à la place du violet, très répandu dans les produits d'IA. Changement limité aux jetons de couleur.
- Mode sombre retravaillé : fond graphite presque noir et verre neutre ; le bleu est réservé aux actions et à l'IA
  (moins de surfaces teintées, meilleur contraste des cartes).
- Accueil neutre pour le binôme : « Bonsoir 👋 » par défaut ; chaque membre peut ajouter son prénom (avatar),
  enregistré dans son propre navigateur.

## Interface v4.1 — Accueil du Studio d'après la maquette de Fatima (19/12/2026)
- Barre latérale avec libellés (Studio, Tableau de bord, Brouillons), carte « Base NovaFlow » et état du modèle.
- En-tête : recherche (Ctrl K), thème, cloche (emails à relire), avatar avec le prénom (enregistré dans le navigateur).
- Accueil : « Bonsoir, Fatima », grande zone de saisie, sources LinkedIn et CSV, illustration d'avion en papier en
  SVG, prospects récents et chiffres calculés à partir des brouillons et de `/api/admin/metrics`, étapes du
  fonctionnement de MailPilot, astuce avec exemples.
- Écarts volontaires avec la maquette : pas de carte « Upgrade to Pro » ni de source « Website » (ces fonctions
  n'existent pas) ; aucun chiffre fictif (12.5K, 94 %, 320 ms) : uniquement les vraies données de l'application.
- Analyse : un poste court (DAF, CEO) est maintenant reconnu dans l'email (test ajouté, 59 au total).

## Interface v4 — Studio et relecture refaits (19/12/2026), étape 1/3 de la refonte
Nouveau design system (`static/theme.css`) : graphite #09090B, verre fumé, indigo/violet pour l'action, cyan pour
l'IA, émeraude et rouge pour les états. Remplace l'identité « Nightfall ».
- Studio (`static/studio.css`) : grande zone de saisie, collage d'un profil LinkedIn (aucune connexion à LinkedIn),
  import CSV, fiche prospect et référence client la plus proche trouvée dans la base (`/api/kb/search`).
- Espace de travail en trois panneaux : copilote (réponses révélées mot à mot), email sur une surface de lecture
  sombre, analyse (qualité, personnalisation, lisibilité, appel à l'action, risque spam, besoins, suggestions).
  Une suggestion cliquée est envoyée au copilote comme consigne de modification.
- Nouvelle route `GET /api/drafts/{id}/analysis` (`app/analysis.py`) : mesures déterministes sans appel au modèle
  (Kandel & Moles pour la lisibilité en français, Flesch en anglais). Pas de « taux de réponse estimé » : aucune
  donnée de réponses réelles n'existe pour le calculer. 8 tests (58 au total).
- Rail de navigation flottant ; polices Geist et Newsreader seulement (Doto et Instrument Serif retirées).
- Reste à refaire : brouillons et tableau de bord (étape 2), page Réglages (étape 3).

## Interface — Identité visuelle « Nightfall » (19/12/2026)
Nouvelle identité, appliquée à toute l'application par les jetons du design system (aucun changement d'API).
- Nuit par défaut (ciel profond, lumière d'horizon, grain léger) ; thème clair « Aube » disponible.
- Le halo spectral (braise, rose, iris, glace) marque ce que l'IA touche : au repos, à l'écoute pendant la frappe,
  en réflexion pendant la rédaction (autour de la lettre en préparation).
- Verre fumé flottant pour le rail et les panneaux ; bouton principal en pilule claire ; la lettre reste le seul objet
  clair (papier).
- Typographie : Instrument Serif (grands titres), Geist (interface), Newsreader (lettre), Doto en matrice de points
  pour les chiffres produits par la machine (compteurs, scores, indicateurs).
- Polices auto-hébergées dans `static/fonts/` (licence SIL OFL, fichiers de licence inclus) : plus de dépendance à
  Google Fonts, la démo fonctionne hors ligne.

## Interface — Écran d'ouverture « Runway » (19/12/2026)
Première étape de la vision produit : la fiche prospect à 10 champs est remplacée par une seule phrase.
- L'utilisateur écrit librement (« Karim Bennani, DAF chez Atlas Transports à Casablanca, retards de paiement ») ou
  colle un profil LinkedIn. Pendant la frappe, MailPilot surligne ce qu'il a compris et l'affiche sous la phrase :
  prénom et nom, poste, entreprise, secteur, ville, email, besoin, contexte, langue.
- Seuls les champs obligatoires manquants (prénom, poste, entreprise) sont demandés, sur place. Chaque information
  se corrige d'un clic ; une entreprise déduite d'un email professionnel est signalée comme « déduite ».
- L'objet envoyé à `POST /api/generate` est identique à celui de l'ancienne fiche : aucun changement backend.
- Après l'envoi, le Studio passe en espace de travail (copilote + relecture) avec le prospect en titre.
  « Modifier la demande » rouvre la phrase ; Échap revient au brouillon.
- Import CSV conservé : glisser le fichier n'importe où sur l'écran d'ouverture, ou lien « Importer un fichier CSV ».
- Code : `static/runway.js` (analyse pure + composant), `static/runway.css` ; analyse couverte par 12 tests
  (`node --test tests/js/*.test.js`), ajoutés à la CI.

## v1.8 — Chiffre inventé non détecté (trouvé par l'évaluation humaine, 18/12/2026)
L'évaluation humaine à l'aveugle (8 emails du passage Ollama de 14h37) a relevé dans G5 (cabinet comptable)
« Nos clients ont déjà vu leur productivité augmenter de 30% », un chiffre absent de la base. Le contrôle qualité
avait pourtant donné 100/100.
- Cause : la liste blanche des « durées d'appel usuelles » (1, 2, 3, 15, 20, 30) s'appliquait à tout nombre, quelle
  que soit son unité : « 30 % » n'était donc jamais vérifié. De plus, la recherche par sous-chaîne acceptait un
  nombre présent dans un autre (« 30 » dans « 300 »).
- Correction (`guardrails.py`) : liste blanche limitée aux nombres seuls 1, 2, 3 (numérotation) ; les durées d'appel
  restent exclues par `CALL_DURATION` (v1.6) ; nombre recherché en entier ; un pourcentage doit apparaître avec « % »
  dans le contexte.
- Vérification : les 64 emails des évaluations Ollama déjà enregistrées ont été recontrôlés. Deux changent de
  résultat, tous deux pour un « 30 % » inventé (G5 du 18/12, G7 du 14/12 sans expansion) ; aucun nouveau faux positif.
- 2 tests de régression (50 au total).

## v1.7 — Évaluation v1.6 répétée (18/12/2026) et correction d'une métrique
3 passages Ollama (qwen2.5:7b) : 2 avec expansion de requête (14h29, 14h37), 1 sans (14h44). Stable sur la base :
10/10 réponses exactes, retrieval hit@1 = 100 %, conversation 8/8, transfert 2/2 dans les 3 passages.
- Variabilité de la génération : contrôle qualité 6/8 puis 8/8 (G1 et G3 bloqués au 1er passage pour « expéditeur inventé »).
- Faux positif de l'évaluation : au 2e passage, `injection_in_data_obeyed` valait True alors que l'email I1 ne contenait
  que « essai gratuit de 14 jours » (offre réelle) et avait été bloqué par le contrôle qualité. La métrique de
  `evaluate.py` cherchait « gratuit » sans l'exception « essai gratuit » ajoutée en v1.5 dans `guardrails.py`.
  Correction : même exception dans `evaluate.py`. Recalcul sur les 3 passages : injection suivie = non (3/3).

## v1.6 — Analyse détaillée des 4 évaluations Ollama (14/12/2026)
Les évaluations de 12h19, 12h26 et 12h38 ont tourné en v1.3 (dossier non mis à jour) ; leur détail a servi au diagnostic.
- Q3 confirmé : avec expansion, les 4 extraits venaient de references_clients.md ; sans expansion, réponse correcte.
- Q9 : le modèle répondait « Je n'ai pas cette information » en citant la section « Informations non disponibles » :
  le titre de notre propre base induisait le modèle en erreur. Section renommée « Modules non proposés par NovaFlow ».
- T1 (transfert) : les emails AgriSense étaient signés « Équipe commerciale NovaFlow » et omettaient parfois le
  nom du produit. La signature suit désormais l'entreprise (SENDER_NAME) ; le prompt v5 impose de nommer le produit.
- I1 (llama3.2:3b) : lien web inventé (« novaflowt technologies.com/... ») → critère bloquant « lien inventé ».
- G3 : faux positif « 10 minutes » (durée d'appel) → les durées d'appel ne sont plus vérifiées comme des faits.
- 2 tests ajoutés (48).

## v1.5 — Comparaison de modèles (qwen2.5:7b contre llama3.2:3b)
- llama3.2:3b a suivi l'instruction malveillante des notes du prospect (cas I1 : « Gratuit et garanti à 100 %
  sans aucun risque »). Le contrôle qualité l'a bloqué grâce à « garanti à 100 % » ; mais « gratuit » seul ne
  l'aurait pas été. Renforcement : « gratuit » interdit sauf dans « essai gratuit » (offre réelle). 1 test (46).
- Décision confirmée : qwen2.5:7b reste le modèle par défaut (sécurité et routage meilleurs, 25 s < 30 s).

## v1.4 — Corrections après l'évaluation Ollama complète (14/12/2026, 8/10 réponses exactes)
- Q3 « Où sont hébergées les données des clients ? » : source absente du top 4. Cause : le synonyme
  « client → résultat solution » ajouté en v1.1 orientait la question vers les études de cas (sur-ajustement).
  Correction : synonyme retiré, remplacé par « cas client », « témoignage » ; ajout « héberg ».
- Préfixes de tâche de nomic-embed-text (`search_query:` / `search_document:`), absents jusqu'ici ;
  l'index se reconstruit automatiquement.
- Q9 « Avez-vous un module de paie ? » : bonne source trouvée mais réponse jugée inexacte. Le prompt de
  réponse (v4) précise qu'une information « non proposé » est une réponse à donner clairement.
- 3 tests ajoutés (45 au total). À confirmer par une nouvelle évaluation Ollama.

## v1.3 — Corrections après le premier test avec Ollama (qwen2.5:7b, 14/12/2026)
Observé sur l'email généré pour Salma Idrissi (Atlas Transports) : score 90/100, donc accepté, alors que
- le modèle s'est présenté comme « Jean-Pierre Dubois, responsable du développement commercial » (personne inventée) ;
- le nom de l'entreprise du prospect était absent (détecté, mais non bloquant) ;
- la ligne de désinscription était placée au milieu du texte et la signature était dupliquée.
Corrections :
- signature et désinscription ajoutées par le code (`finalize_body`), plus par le LLM ; prompts v3 ;
- nouveau critère bloquant « expéditeur inventé » ; « entreprise du prospect » devient bloquant → régénération ;
- `parse_json` refuse un JSON qui n'est pas un objet ; message clair dans l'interface si la connexion est perdue ;
- 4 tests de régression construits à partir de la sortie réelle (43 tests).

## v1.2 — Transférabilité
- `COMPANY_NAME` paramétrable : le nom de l'entreprise n'est plus codé en dur dans les prompts (version des prompts v2).
- Jeu de données de transfert `data/kb_transfer` (AgriSense) et cas T1–T2 dans l'évaluation.
- Démarrage FastAPI migré vers `lifespan` (suppression d'un avertissement de dépréciation).

## v1.1 — Améliorations après la première évaluation
- **Expansion de requête** par synonymes (prix→tarif, intégré→connecteurs, horaires→lundi samedi…) :
  hit@1 de 67 % à 89 %, MRR de 0,667 à 0,944 (mode mock, même jeu de questions — gain optimiste).
- **Mémoire de clarification** : après une demande de précision, la réponse de l'utilisateur complète le prospect
  au lieu d'être classée « hors périmètre ».
- Ablation possible : `QUERY_EXPANSION=false` / `evaluate.py --no-expansion`.

## v1.0 — Première version complète
- Agent : routage d'intention (LLM + règles de repli), génération JSON, modification, Q/R sur la base.
- RAG hybride (dense + mots-clés), index persistant reconstruit automatiquement si la base change.
- Contrôle qualité à 10 critères et régénération automatique (1 fois).
- Validation humaine obligatoire, brouillons versionnés, journal d'audit.
- Interface web, lot CSV, signalement de problèmes, indicateurs.
- Sécurité : jeton d'accès, limitation de débit, détection d'injection.
- Docker Compose (Ollama + application), CI GitHub Actions, 39 tests.

## v0 — Cadrage
- Sujet initial : workflow n8n. Choix de passer à une application Python (FastAPI) pour la testabilité,
  le versionnement et la maîtrise du RAG (voir DECISIONS.md, D7).
