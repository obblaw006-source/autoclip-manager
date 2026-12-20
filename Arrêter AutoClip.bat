@echo off
REM  Arrete AutoClip Manager. Tes dossiers et tes clips sont conserves.
title AutoClip Manager - arret
cd /d "%~dp0"
docker compose stop
echo.
echo AutoClip Manager est arrete. Tes donnees sont conservees.
timeout /t 5 >nul
