@echo off
title MailPilot - serveur (ne pas fermer)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set LLM_PROVIDER=ollama
set CHAT_MODEL=qwen2.5:7b
set EMBED_MODEL=nomic-embed-text
set /p APP_ACCESS_TOKEN=<demo_token.txt
echo MailPilot demarre sur http://localhost:8000
echo Jeton d'acces : voir le fichier demo_token.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 > serveur.log 2>&1
pause
