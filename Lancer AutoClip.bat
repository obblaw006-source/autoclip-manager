@echo off
REM ============================================================
REM  AutoClip Manager - lancement en un double-clic
REM  Demarre Docker si besoin, lance l'application, ouvre le site.
REM ============================================================
title AutoClip Manager
cd /d "%~dp0"

docker info >nul 2>&1
if not errorlevel 1 goto docker_ok

echo Demarrage de Docker Desktop...
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" (
    start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
) else (
    echo.
    echo Docker Desktop est introuvable. Installe-le depuis :
    echo https://www.docker.com/products/docker-desktop/
    pause
    exit /b 1
)

set /a tries=0
:wait_docker
timeout /t 5 /nobreak >nul
docker info >nul 2>&1
if not errorlevel 1 goto docker_ok
set /a tries+=1
echo   ... Docker demarre (%tries%)
if %tries% lss 36 goto wait_docker
echo.
echo Docker ne repond pas apres 3 minutes. Ouvre Docker Desktop a la main puis relance ce fichier.
pause
exit /b 1

:docker_ok
if not exist ".env" copy ".env.example" ".env" >nul

echo Lancement d'AutoClip Manager (la premiere fois, cela peut prendre plusieurs minutes)...
docker compose up -d --build
if errorlevel 1 (
    echo.
    echo Le lancement a echoue. Copie le texte ci-dessus et envoie-le a ton developpeur.
    pause
    exit /b 1
)

echo Attente du demarrage du site...
set /a tries=0
:wait_site
curl.exe -s -o nul http://localhost:8000/api/health
if not errorlevel 1 goto open_site
set /a tries+=1
if %tries% geq 60 goto open_site
timeout /t 2 /nobreak >nul
goto wait_site

:open_site
start "" http://localhost:5173
echo.
echo AutoClip Manager est lance : http://localhost:5173
echo Tu peux fermer cette fenetre. Pour arreter l'application : "Arreter AutoClip.bat".
timeout /t 8 >nul
