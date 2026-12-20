# AutoClip Manager

Découpe **intégralement** des vidéos longues (10 min, 1 h, 2 h…) en clips successifs de **1 min 14 à 1 min 30**, de 00:00 jusqu'à la dernière seconde, puis les publie ou les programme sur TikTok via l'**API officielle** de TikTok.

## Ce que fait l'application

| Page | Contenu |
|---|---|
| **Tableau de bord** | vidéos importées, clips générés / publiés / programmés, échecs, prochaine publication, état de la connexion TikTok, état du système |
| **Importer une vidéo** | dépôt du fichier, choix du découpage, du format (9:16 en 1080×1920 si possible), filigrane, aperçu des clips |
| **Mes dossiers** | une vidéo = un dossier ; couverture, renommer, dupliquer, ZIP, pause des publications du dossier |
| **Mes clips** | tous les clips : recherche, filtres par statut / dossier, lecture, téléchargement, ZIP, modification, suppression, planification groupée |
| **Calendrier** | vue par mois, modifier l'horaire, annuler |
| **Publications** | à venir / en cours / effectuées / échecs / annulées, journal détaillé, réordonner, reporter, relancer, pause générale |
| **Compte TikTok** | connexion officielle, compte connecté, statut de chaque autorisation, déconnexion, guide de configuration |
| **Paramètres** | limites de la file, hashtags par défaut, statut d'audit, mot de passe, nettoyage du stockage |

Chaque clip affiche sa miniature, sa durée, son début et sa fin dans la vidéo originale, un lecteur et les boutons **Télécharger**, **Modifier**, **Publier**, **Planifier**.

## Règle absolue du découpage : 100 % de la vidéo

- Le découpage commence à **00:00** et chaque clip reprend **exactement** là où le précédent s'arrête, à l'image près, jusqu'à la **dernière image** de la vidéo.
- **Aucun passage n'est jamais retiré, sauté ou sélectionné.** Il n'existe aucune option de « meilleurs moments ».
- Chaque clip dure entre **74 et 90 secondes**. Les durées varient pour que tout tombe juste : le dernier clip n'est jamais trop court, ce sont les précédents qui s'ajustent. Dès **6 min 10** de vidéo, c'est toujours possible ; pour une vidéo plus courte, AutoClip répartit au mieux sans dépasser 90 s et l'indique clairement.
- L'analyse du son (pauses entre les phrases) et de l'image (changements de scène) sert **uniquement** à choisir l'endroit de chaque coupure dans la plage de 74 à 90 s, pour éviter de couper au milieu d'une phrase.
- Le passage en 9:16 ne retire aucun temps : en mode « fond flouté », rien de l'image n'est coupé non plus.
- À la fin, le **contrôle qualité** vérifie, à partir des fichiers réellement créés :
  - le premier clip commence à 00:00 ;
  - chaque clip commence exactement à la fin du précédent ;
  - il n'y a aucun trou temporel ni aucun chevauchement ;
  - le dernier clip se termine à la fin de la vidéo ;
  - la durée totale des clips est égale à celle de la vidéo ;
  - en plus : les durées, le son synchronisé et un décodage complet de chaque clip.

  Si une seule vérification échoue, aucun clip n'est enregistré.

Les clips sont nommés **CLIP 1, CLIP 2, CLIP 3…** dans l'ordre de la vidéo.

## Installation sous Windows (une seule fois)

1. **Docker Desktop** : https://www.docker.com/products/docker-desktop/ (garde « Use WSL 2 »). Ouvre-le et attends « Engine running ».
2. **Git** : https://git-scm.com/download/win (options par défaut).
3. Dans **PowerShell** :

```powershell
cd $HOME\Documents
git clone https://github.com/obblaw006-source/autoclip-manager.git
```

## Lancer / mettre à jour

Double-clic sur **`Lancer AutoClip.bat`**, dans le dossier du projet. Pour avoir un raccourci sur le bureau : clic droit, **Envoyer vers**, **Bureau (créer un raccourci)**. Pour arrêter : **`Arrêter AutoClip.bat`**.

Pour récupérer une nouvelle version, ouvre PowerShell dans le dossier `autoclip-manager`, lance la commande ci-dessous, puis relance AutoClip :

```powershell
git pull
```

L'application s'ouvre sur **http://localhost:5180**. Au premier lancement, elle te demande de **créer un mot de passe AutoClip** (ce n'est pas ton mot de passe TikTok, qui n'est jamais demandé).

## Connecter TikTok

TikTok n'autorise la publication automatique **que** via une « application développeur » que tu crées toi-même (gratuit). AutoClip utilise uniquement l'API officielle : **Login Kit** (connexion OAuth 2.0) et **Content Posting API**.

### 1. Activer la page relais (GitHub Pages)

TikTok exige une adresse de retour en **https**. Le dossier `docs/` de ce projet contient une petite page relais qui renvoie simplement le navigateur vers AutoClip sur ton PC. Rien de ton PC n'est exposé sur Internet. On y trouve aussi les pages Conditions et Confidentialité que TikTok demande.

1. Sur GitHub, ouvre ton dépôt `autoclip-manager` puis **Settings** et **Pages**.
2. Dans « Source », choisis **Deploy from a branch**, puis la branche **main** et le dossier **/docs**. Clique **Save**.
3. Après 1 à 2 minutes, ces adresses fonctionnent :
   - relais : `https://obblaw006-source.github.io/autoclip-manager/tiktok-callback/`
   - conditions : `https://obblaw006-source.github.io/autoclip-manager/terms.html`
   - confidentialité : `https://obblaw006-source.github.io/autoclip-manager/privacy.html`

### 2. Créer l'application TikTok

1. Va sur https://developers.tiktok.com, connecte-toi et crée une application (**Manage apps**, puis **Connect an app**).
2. Remplis l'icône, la description et les URL **Terms of Service** et **Privacy Policy** (adresses ci-dessus). Pour la plateforme, choisis **Web**.
3. Ajoute les produits :
   - **Login Kit**, avec comme **Redirect URI** l'adresse du relais ci-dessus, exactement ;
   - **Content Posting API**, en activant **Direct Post**.
4. Coche les autorisations (scopes) `user.info.basic`, `video.publish` et `video.upload`.
5. Pour tester avant validation, utilise l'onglet **Sandbox** et ajoute ton compte TikTok dans **Target users**.

### 3. Remplir le fichier `.env`

Ouvre `.env` (dans le dossier du projet) avec le Bloc-notes et remplis ces lignes :

```
TIKTOK_CLIENT_KEY=ta_client_key
TIKTOK_CLIENT_SECRET=ton_client_secret
TIKTOK_REDIRECT_URI=https://obblaw006-source.github.io/autoclip-manager/tiktok-callback/
```

Relance AutoClip, puis ouvre **Compte TikTok** et clique **Connecter mon compte TikTok**.

### Limites imposées par TikTok (important)

- **Tant que TikTok n'a pas validé ton application (« audit »)** :
  - les vidéos publiées directement ne peuvent être qu'en **« Moi uniquement »**, sur un compte TikTok réglé en **privé** ;
  - au maximum 5 utilisateurs peuvent publier par 24 h.

  AutoClip l'indique et bloque les autres visibilités pour éviter un échec. Pour publier en public, demande l'audit dans le portail développeur, puis active « Mon application TikTok a passé l'audit » dans **Paramètres**.
- **Solution de remplacement autorisée : le mode « Brouillon TikTok »** (`video.upload`). Le clip arrive dans ton application TikTok (notifications, brouillons), et tu le publies toi-même, en public si tu veux.
- **Environ 15 publications par jour et par compte.** La file respecte une limite réglable, ne lance jamais deux publications en même temps et garde un écart minimal entre deux envois.
- **Les publications programmées partent de ton PC** : AutoClip doit être allumé à l'heure prévue. Sinon, elles partent au prochain démarrage.
- La règle d'affichage TikTok est appliquée :
  - pseudo du compte affiché ;
  - visibilité à choisir, jamais pré-remplie ;
  - options désactivées selon ton compte ;
  - déclaration de contenu commercial ;
  - acceptation des conditions musicales.

### Ce qui garantit qu'un clip n'est jamais publié deux fois

- La base de données interdit plus d'une publication active ou réussie par clip.
- La file réserve chaque publication de façon atomique, et un verrou empêche deux envois simultanés de la même.
- **Si l'envoi est interrompu** (coupure, redémarrage) après avoir contacté TikTok, AutoClip ne relance **jamais** automatiquement. La publication passe en « échec – état incertain » : tu vérifies sur TikTok, puis tu relances toi-même si besoin.
- Si TikTok refuse **avant** d'avoir créé la publication (limite de débit, par exemple), elle est reprogrammée automatiquement, sans risque de doublon.
- AutoClip n'affiche « Publiée » que lorsque TikTok l'a confirmé (statut `PUBLISH_COMPLETE`).

## Tests automatiques

```powershell
docker compose run --rm backend sh -c "pip install -q -r requirements-dev.txt && python -m pytest -q"
```

Ce que couvrent les tests :
- le découpage intégral de vidéos de 10, 30, 60 et 120 minutes (à 25, 29,97 et 60 images/s) : clips de 74 à 90 s, de 00:00 à la dernière image, sans trou ni doublon ;
- de vrais découpages FFmpeg ;
- la publication TikTok contre un **faux serveur TikTok local** (connexion OAuth, jetons chiffrés, publication directe et brouillon, doublons, coupures, limites, planification).

**La publication sur le vrai TikTok n'a pas pu être testée ici** : il faut tes identifiants d'application TikTok.

## Architecture

```
frontend/   Interface React + Tailwind (http://localhost:5180)
backend/    API FastAPI (http://localhost:8010, réservé à l'application)
  app/main.py            démarrage, sécurité (session), état du système
  app/security.py        mot de passe, sessions, chiffrement des jetons TikTok
  app/api/               routes : dossiers, clips, bibliothèque, TikTok, publications, paramètres
  app/video/plan.py      découpage au nombre d'images près (100 % couvert)
  app/video/analysis.py  détection des pauses et changements de scène (FFmpeg)
  app/video/smart.py     placement des coupures entre 74 et 90 s
  app/video/ffmpeg.py    rendu, miniatures, contrôle qualité
  app/processing.py      enchaînement complet d'un découpage
  app/tiktok/            client de l'API officielle TikTok + logique de publication
  app/worker.py          tâches de fond (découpage, envois TikTok)
  app/scheduler.py       planificateur (toutes les 15 s) + reprise après coupure
  migrations/            évolutions de la base de données (Alembic)
  tests/                 tests automatiques (+ faux serveur TikTok)
docs/       page relais TikTok + conditions + confidentialité (GitHub Pages)
docker-compose.yml  db, redis, backend, worker (découpage), publisher (TikTok), scheduler, frontend
```

Les secrets (clé TikTok, mot de passe) sont uniquement dans `.env`, ou générés dans le stockage local. Les jetons TikTok sont chiffrés en base et ne sont jamais envoyés au navigateur.

## Problèmes fréquents

- **« docker n'est pas reconnu »** : Docker Desktop n'est pas lancé ou pas installé.
- **« port is already allocated »** : un autre programme utilise le port 5180 ou 8010.
- **Mot de passe AutoClip oublié** : écris un nouveau mot de passe dans `.env` (`APP_PASSWORD=...`), puis relance AutoClip.
- **« Lien de connexion expiré »** côté TikTok : relance la connexion (le lien est valable 10 minutes).
- **Une coche rouge sur le tableau de bord** : lance `docker compose logs NOM` (par exemple `docker compose logs publisher`) et envoie-moi le résultat.
