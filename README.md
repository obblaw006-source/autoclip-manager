# AutoClip Manager

Découpe intégralement des vidéos longues en clips consécutifs (≤ 90 s), les organise par dossiers et les publie sur TikTok via l'API officielle.

## État d'avancement

| Étape | Statut |
|---|---|
| 1. Architecture | ✅ validée |
| 2. Structure du projet | ✅ démarre et passe les vérifications |
| 3. Backend + découpage FFmpeg | ⏳ |
| 4. Frontend (pages) | ⏳ |
| 5. Connexion TikTok | ⏳ |
| 6. Calendrier, file d'attente, publication | ⏳ |
| 7. Tests complets | ⏳ |

## Installation sous Windows (une seule fois)

1. **Installe Docker Desktop** : https://www.docker.com/products/docker-desktop/
   - Pendant l'installation, garde l'option **« Use WSL 2 »** cochée.
   - Redémarre le PC si on te le demande, puis ouvre Docker Desktop et attends que la baleine en bas à gauche soit verte (« Engine running »).
2. **Installe Git** : https://git-scm.com/download/win (laisse toutes les options par défaut).

## Récupérer le projet

Ouvre **PowerShell** (touche Windows, tape « PowerShell », Entrée), puis :

```powershell
cd $HOME\Documents
git clone https://github.com/obblaw006-source/autoclip-manager.git
cd autoclip-manager
copy .env.example .env
```

(Optionnel mais conseillé) ouvre `.env` avec le Bloc-notes et remplace `change-moi` par un mot de passe à toi, **aux deux endroits**.

## Lancer l'application

Dans PowerShell, dans le dossier `autoclip-manager` :

```powershell
docker compose up --build
```

La première fois, ça prend 3 à 10 minutes (téléchargements). Ensuite ouvre ton navigateur sur :

**http://localhost:5173**

Le tableau de bord doit afficher **« Tout fonctionne »** avec 5 coches vertes. Le bouton **« Tester une tâche en arrière-plan »** doit répondre « Le worker a exécuté la tâche de test ».

Pour arrêter : `Ctrl + C` dans PowerShell, puis :

```powershell
docker compose down
```

Tes données (base de données, vidéos) sont conservées entre deux lancements.

## Architecture

```
frontend/   Interface React + Tailwind (http://localhost:5173)
backend/    API FastAPI (http://localhost:8000)
  app/main.py       routes de l'API
  app/worker.py     tâches longues (Dramatiq) : découpage, envois TikTok
  app/scheduler.py  planificateur (toutes les 30 s)
docker-compose.yml  lance : db (PostgreSQL), redis, backend, worker, scheduler, frontend
```

## Problèmes fréquents

- **« docker n'est pas reconnu »** : Docker Desktop n'est pas lancé ou pas installé.
- **« port is already allocated »** : un autre programme utilise le port 5173 ou 8000. Ferme-le, ou redémarre le PC.
- **Une coche rouge sur le tableau de bord** : lance `docker compose logs NOM` (ex. `docker compose logs worker`) et envoie-moi le résultat.
