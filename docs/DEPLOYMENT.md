# Stratégie de déploiement

## Cibles
| Environnement | Usage | Commande |
|---|---|---|
| Local (dev) | développement | `./scripts/run_dev.sh` |
| Démo hors ligne | soutenance sans GPU | `LLM_PROVIDER=mock uvicorn app.main:app` |
| Serveur (Docker Compose) | utilisateurs autorisés | `docker compose up -d --build` |

## Déploiement serveur pas à pas
1. Serveur Linux avec Docker ; 16 Go de RAM minimum (GPU NVIDIA 8 Go recommandé pour des réponses < 10 s).
2. `git clone <dépôt> && cd mailpilot && cp .env.example .env`
3. Dans `.env` : définir un `APP_ACCESS_TOKEN` long et aléatoire (`openssl rand -hex 24`).
4. `docker compose up -d --build` — le service `ollama-init` télécharge les modèles une seule fois.
5. Vérifier : `curl http://localhost:8000/api/health` → `"ok": true`, `chat_model_ready: true`.
6. Exposition :
   - **Accès restreint (recommandé)** : Cloudflare Tunnel ou Tailscale → URL HTTPS sans ouvrir de port.
     `cloudflared tunnel --url http://localhost:8000`
   - Ou reverse proxy Nginx/Caddy avec HTTPS (Let's Encrypt). Ne jamais exposer le port 11434 d'Ollama.
7. Communiquer aux testeurs : l'URL, le jeton d'accès, le guide utilisateur et le lien de signalement.

## Mises à jour
- Base de connaissances : modifier `data/knowledge_base/*.md` puis `POST /api/admin/reindex`
  (l'index est aussi reconstruit automatiquement quand le contenu change).
- Code : `git pull && docker compose up -d --build` ; les données (`app_data`) et modèles (`ollama_models`)
  sont dans des volumes persistants.

## Remontée des problèmes
- Bouton « Signaler un problème » dans l'interface → table `feedback` (`GET /api/admin/feedback`).
- Modèle d'issue GitHub : `.github/ISSUE_TEMPLATE/bug.md`.
- Indicateurs : onglet « Indicateurs » ou `GET /api/admin/metrics` (latence, score, erreurs).

## Sauvegarde
`docker compose cp app:/app/data/mailpilot.db ./backup_$(date +%F).db`

## Instructions de test pour les utilisateurs
Voir `docs/USER_GUIDE.md` § « Scénario de test ».
