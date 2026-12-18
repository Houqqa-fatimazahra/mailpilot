@echo off
title MailPilot - evaluation automatique (ne pas fermer)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set CHAT_MODEL=qwen2.5:7b
set LLM_PROVIDER=ollama
echo [1/5] Liberation memoire (llama3.2:3b)...
ollama stop llama3.2:3b 2>nul
echo [2/5] Tests automatises...
python -m pytest -q -p no:cacheprovider > eval\results\log_pytest.txt 2>&1
type eval\results\log_pytest.txt | findstr /C:"passed" /C:"failed"
echo [3/5] Evaluation Ollama v1.6 - passage 1 (10 a 20 min)...
python scripts\evaluate.py --provider ollama > eval\results\log_run1.txt 2>&1
echo [4/5] Evaluation Ollama v1.6 - passage 2...
python scripts\evaluate.py --provider ollama > eval\results\log_run2.txt 2>&1
echo [5/5] Evaluation sans expansion de requete...
python scripts\evaluate.py --provider ollama --no-expansion > eval\results\log_noexp.txt 2>&1
echo TERMINE > eval\results\DONE.txt
echo.
echo Termine. Vous pouvez fermer cette fenetre.
pause
