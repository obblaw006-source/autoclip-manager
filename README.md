# AutoClip Manager

Découpe intégralement des vidéos longues en clips consécutifs (≤ 90 s), les organise par dossiers et les publie sur TikTok via l'API officielle.

## État d'avancement

| Étape | Statut |
|---|---|
| 1. Architecture | ✅ validée |
| 2. Structure du projet | ✅ démarre et passe les vérifications |
| 3. Import + découpage FFmpeg + contrôle qualité | ✅ testé (604 tests, dont une vidéo de 45 min) |
| 4. Gestion des dossiers (couverture, dupliquer, déplacer, ZIP…) | ⏳ |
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

**Le plus simple** : double-clic sur **`Lancer AutoClip.bat`** dans le dossier du projet. Pour l'avoir sur le bureau : clic droit sur ce fichier → **Envoyer vers** → **Bureau (créer un raccourci)**. Pour arrêter : **`Arrêter AutoClip.bat`**.

**Ou à la main**, dans PowerShell :

Dans PowerShell, dans le dossier `autoclip-manager` :

```powershell
docker compose up --build
```

La première fois, ça prend 3 à 10 minutes (téléchargements). Ensuite ouvre ton navigateur sur :

**http://localhost:5180**

Le tableau de bord doit afficher **« Tout fonctionne »** avec 5 coches vertes. Le bouton **« Tester une tâche en arrière-plan »** doit répondre « Le worker a exécuté la tâche de test ».

Pour arrêter : `Ctrl + C` dans PowerShell, puis :

```powershell
docker compose down
```

Tes données (base de données, vidéos) sont conservées entre deux lancements.

## Tester l'étape 3 (découpage)

1. Mets le projet à jour puis relance (dans PowerShell, dossier `autoclip-manager`) :

```powershell
git pull
docker compose up --build
```

2. Ouvre http://localhost:5180 → **Nouveau projet**.
3. Donne un nom, dépose une vidéo, clique **Importer la vidéo**.
4. Choisis la durée, le format, etc. L'encadré **Aperçu du découpage** montre la liste exacte des clips.
5. Clique **Lancer le découpage**. Tu peux fermer la page : le travail continue en arrière-plan.
6. À la fin, le dossier affiche le **contrôle qualité** (8 vérifications) et les clips. Clique sur un clip pour le regarder.

**Lancer les tests automatiques** (facultatif, environ 1 minute) :

```powershell
docker compose run --rm backend sh -c "pip install -q -r requirements-dev.txt && python -m pytest -q"
```

Résultat attendu : `604 passed`.

### Comment le découpage garantit 100 % de la vidéo

- Le plan est calculé en **nombre d'images** (pas en secondes à virgule) : chaque image appartient à exactement un clip.
- La vidéo est encodée **une seule fois** puis coupée aux images prévues : aucun passage ne peut être perdu ni dupliqué entre deux clips.
- Le contrôle qualité recompte les images de chaque clip, vérifie l'ordre, les durées, le son, et **décode chaque clip en entier**. Si une seule vérification échoue, aucun clip n'est enregistré.
- Les vidéos à cadence variable (téléphones) sont converties en cadence constante, ce qui rend les durées exactes.
- Si le son dure plus longtemps que l'image, la dernière image est prolongée : le son de fin n'est pas perdu.

## Architecture

```
frontend/   Interface React + Tailwind (http://localhost:5180)
backend/    API FastAPI (http://localhost:8010, réservé à l'application)
  app/main.py       démarrage de l'API + état du système
  app/api/          routes : dossiers, import, découpage, clips, YouTube
  app/video/plan.py calcul du découpage (100 % couvert, au nombre d'images près)
  app/video/ffmpeg.py analyse, rendu, contrôle qualité
  app/processing.py enchaînement complet d'un découpage
  migrations/       évolutions de la base de données (Alembic)
  tests/            tests automatiques
  app/worker.py     tâches longues (Dramatiq) : découpage, envois TikTok
  app/scheduler.py  planificateur (toutes les 30 s)
docker-compose.yml  lance : db (PostgreSQL), redis, backend, worker, scheduler, frontend
```

## Problèmes fréquents

- **« docker n'est pas reconnu »** : Docker Desktop n'est pas lancé ou pas installé.
- **« port is already allocated »** : un autre programme utilise le port 5180 ou 8010. Ferme-le, ou redémarre le PC.
- **Une coche rouge sur le tableau de bord** : lance `docker compose logs NOM` (ex. `docker compose logs worker`) et envoie-moi le résultat.
