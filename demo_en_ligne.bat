@echo off
title MailPilot - mise en ligne
cd /d "%~dp0"
echo ============================================
echo   MailPilot - mise en ligne pour les testeurs
echo ============================================
echo.
where cloudflared >nul 2>nul
if not errorlevel 1 goto deja
echo [1/3] Installation de Cloudflare Tunnel, une seule fois...
winget install --id Cloudflare.cloudflared -e --accept-source-agreements --accept-package-agreements
set "PATH=%PATH%;C:\Program Files (x86)\cloudflared;C:\Program Files\cloudflared"
goto suite
:deja
echo [1/3] Cloudflare Tunnel deja installe.
:suite
where cloudflared >nul 2>nul
if not errorlevel 1 goto ok
echo.
echo ERREUR : cloudflared introuvable apres installation.
echo Fermez cette fenetre et relancez demo_en_ligne.bat une deuxieme fois.
pause
exit /b 1
:ok
echo.
echo [2/3] Demarrage de MailPilot dans une nouvelle fenetre...
start "MailPilot - serveur" cmd /k lancer_demo.bat
timeout /t 15 /nobreak >nul
echo.
echo [3/3] Ouverture du lien public...
echo Copiez le lien https://....trycloudflare.com qui va apparaitre.
echo Ne fermez pas cette fenetre ni celle du serveur pendant les tests.
echo.
cloudflared tunnel --url http://localhost:8000 --logfile tunnel.log
pause
