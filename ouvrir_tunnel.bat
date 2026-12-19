@echo off
title MailPilot - lien public (ne pas fermer)
echo Le lien public https://....trycloudflare.com va s'afficher ci-dessous.
echo Il change a chaque lancement. Fermez cette fenetre pour couper l'acces.
cloudflared tunnel --url http://localhost:8000
pause
