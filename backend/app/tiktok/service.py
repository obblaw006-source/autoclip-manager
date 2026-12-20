"""Logique de publication TikTok : jetons, réglages, envoi, suivi, protections.

GARANTIE ANTI-DOUBLON (un clip n'est jamais publié deux fois par accident) :
1. En base, un index unique interdit plus d'une publication active ou réussie par clip.
2. Le planificateur « réserve » une publication de façon atomique (verrou SQL SKIP LOCKED)
   avant de la confier au worker : deux planificateurs ne peuvent pas prendre la même.
3. Le worker prend un verrou Redis par publication : une tâche redistribuée en double
   pendant qu'une autre travaille est ignorée.
4. Le compteur `attempts` est enregistré AVANT l'appel d'initialisation chez TikTok.
   Si le serveur s'arrête pendant l'envoi, la publication n'est JAMAIS relancée
   automatiquement : elle passe en « échec – état incertain » et l'utilisateur vérifie
   sur TikTok avant de relancer lui-même.
5. Dès que TikTok a donné un publish_id, on ne fait plus que suivre son statut.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import redis
from sqlalchemy import func, select

from app import security, storage
from app.config import get_settings
from app.db import AppSetting, Clip, Publication, PublicationLog, SessionLocal, TikTokAccount
from app.tiktok import client as tk

UNCERTAIN = ("L'envoi a été interrompu (redémarrage ou coupure) après avoir contacté TikTok. Pour éviter "
             "une double publication, il n'est pas relancé automatiquement : vérifie sur TikTok si la vidéo "
             "est en ligne (ou dans tes brouillons), puis relance-la seulement si elle n'y est pas.")

DEFAULT_APP_SETTINGS = {
    "queue_paused": False,       # met toute la file en pause
    "daily_limit": 15,           # publications directes max par 24 h (limite TikTok habituelle ~15)
    "min_gap_minutes": 2,        # écart minimal entre deux publications sur le compte
    "app_audited": False,        # l'application TikTok a-t-elle passé l'audit ? (indiqué par toi)
    "default_hashtags": "",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def tz() -> ZoneInfo:
    return ZoneInfo(get_settings().app_timezone)


def redis_client() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, decode_responses=True)


# ---------------------------------------------------------------- réglages

def app_settings(db) -> dict:
    rows = {r.key: r.value for r in db.scalars(select(AppSetting))}
    return {k: rows.get(k, v) for k, v in DEFAULT_APP_SETTINGS.items()}


def set_app_settings(db, values: dict) -> dict:
    for k, v in values.items():
        if k in DEFAULT_APP_SETTINGS:
            row = db.get(AppSetting, k)
            if row:
                row.value = v
            else:
                db.add(AppSetting(key=k, value=v))
    db.flush()
    return app_settings(db)


# ---------------------------------------------------------------- compte et jetons

def get_account(db) -> TikTokAccount | None:
    return db.scalar(select(TikTokAccount).order_by(TikTokAccount.id).limit(1))


def save_tokens(db, tokens: tk.Tokens, profile: dict | None = None) -> TikTokAccount:
    acc = db.scalar(select(TikTokAccount).where(TikTokAccount.open_id == tokens.open_id))
    if not acc:
        # Un seul compte à la fois : on remplace l'ancien s'il est différent
        for old in db.scalars(select(TikTokAccount)):
            db.delete(old)
        db.flush()
        acc = TikTokAccount(open_id=tokens.open_id)
        db.add(acc)
    acc.access_token_enc = security.encrypt(tokens.access_token)
    acc.refresh_token_enc = security.encrypt(tokens.refresh_token)
    acc.access_expires_at = utcnow() + timedelta(seconds=tokens.expires_in)
    acc.refresh_expires_at = utcnow() + timedelta(seconds=tokens.refresh_expires_in)
    if tokens.scope:
        acc.scopes = tokens.scope
    if profile is not None:
        acc.display_name = profile.get("display_name", "") or ""
        acc.username = profile.get("username", "") or ""
        acc.avatar_url = profile.get("avatar_url", "") or ""
    acc.last_error = None
    db.flush()
    return acc


def access_token(db, acc: TikTokAccount) -> str:
    """Jeton valide ; renouvelé automatiquement s'il expire dans moins de 10 minutes."""
    if acc.access_expires_at - utcnow() > timedelta(minutes=10):
        return security.decrypt(acc.access_token_enc)
    if acc.refresh_expires_at <= utcnow():
        acc.last_error = "La connexion TikTok a expiré : reconnecte ton compte."
        raise tk.TikTokError("refresh_expired", acc.last_error)
    try:
        tokens = tk.refresh(security.decrypt(acc.refresh_token_enc))
    except tk.TikTokError as exc:
        acc.last_error = f"Renouvellement impossible : {tk.friendly(exc)}"
        raise
    save_tokens(db, tokens)
    return tokens.access_token


def refresh_if_needed() -> None:
    """Appelé par le planificateur : garde la connexion active sans intervention."""
    with SessionLocal.begin() as db:
        acc = get_account(db)
        if acc and acc.access_expires_at - utcnow() < timedelta(hours=2) and acc.refresh_expires_at > utcnow():
            try:
                save_tokens(db, tk.refresh(security.decrypt(acc.refresh_token_enc)))
            except tk.TikTokError as exc:
                acc.last_error = f"Renouvellement impossible : {tk.friendly(exc)}"
            except RuntimeError:
                pass  # l'erreur est enregistrée dans last_error et affichée


def creator_info(db, acc: TikTokAccount) -> dict:
    info = tk.creator_info(access_token(db, acc))
    acc.creator_info, acc.creator_info_at = info, utcnow()
    if info.get("creator_username"):
        acc.username = info["creator_username"]
    if info.get("creator_nickname"):
        acc.display_name = info["creator_nickname"]
    return info


# ---------------------------------------------------------------- journal et statut

def log(db, pub: Publication, message: str, level: str = "info") -> None:
    db.add(PublicationLog(publication_id=pub.id, message=message, level=level))


def sync_clip_status(db, clip_id: int) -> None:
    """Résumé affiché sur le clip = statut de sa publication la plus récente (hors annulées)."""
    last = db.scalar(select(Publication).where(Publication.clip_id == clip_id, Publication.status != "canceled")
                     .order_by(Publication.id.desc()).limit(1))
    clip = db.get(Clip, clip_id)
    if clip:
        clip.publish_status = last.status if last else "none"


def fail(db, pub: Publication, message: str, code: str | None = None) -> None:
    pub.status, pub.error, pub.error_code, pub.finished_at = "failed", message, code, utcnow()
    log(db, pub, message, "error")
    sync_clip_status(db, pub.clip_id)


# ---------------------------------------------------------------- validation avant publication

def validate_post(info: dict, mode: str, privacy: str | None, duration_s: float, brand_content: bool) -> None:
    """Contrôles exigés par les règles TikTok (lève ValueError avec un message clair)."""
    if mode == "direct":
        options = info.get("privacy_level_options") or []
        if not privacy:
            raise ValueError("Choisis la visibilité de la vidéo (TikTok n'autorise pas de valeur par défaut).")
        if privacy not in options:
            raise ValueError(f"Visibilité non autorisée pour ce compte. Options possibles : {', '.join(options)}.")
        if brand_content and privacy == "SELF_ONLY":
            raise ValueError("Un contenu de marque (partenariat) ne peut pas être publié en « Moi uniquement ».")
    max_s = info.get("max_video_post_duration_sec")
    if max_s and duration_s > float(max_s):
        raise ValueError(f"Ce compte TikTok accepte des vidéos de {max_s} s maximum ; ce clip dure "
                         f"{duration_s:.0f} s.")


# ---------------------------------------------------------------- exécution (worker)

def run_publication(pub_id: int) -> None:
    r = redis_client()
    lock = f"publication-lock:{pub_id}"
    if not r.set(lock, "1", nx=True, ex=3600):
        return  # une autre tâche s'en occupe déjà
    try:
        _run(pub_id)
    finally:
        r.delete(lock)


def _run(pub_id: int) -> None:
    with SessionLocal.begin() as db:
        pub = db.get(Publication, pub_id, with_for_update=True)
        if not pub or pub.status != "publishing" or pub.publish_id:
            return
        if pub.attempts > 0:
            fail(db, pub, UNCERTAIN, "interrupted")
            return
        pub.attempts = 1  # enregistré AVANT tout contact avec TikTok
        log(db, pub, "Préparation de l'envoi vers TikTok.")

    try:
        with SessionLocal.begin() as db:
            pub = db.get(Publication, pub_id)
            acc = get_account(db)
            if not acc:
                fail(db, pub, "Aucun compte TikTok connecté.", "no_account")
                return
            pub.account_id = acc.id
            token = access_token(db, acc)
            info = creator_info(db, acc)
            clip = db.get(Clip, pub.clip_id)
            path = storage.absolute(clip.file_path)
            validate_post(info, pub.mode, pub.privacy_level, clip.duration_ms / 1000, pub.brand_content_toggle)
            post_info = {
                "title": pub.caption,
                "privacy_level": pub.privacy_level,
                "disable_comment": pub.disable_comment,
                "disable_duet": pub.disable_duet,
                "disable_stitch": pub.disable_stitch,
                "video_cover_timestamp_ms": 1000,
                "brand_content_toggle": pub.brand_content_toggle,
                "brand_organic_toggle": pub.brand_organic_toggle,
                "is_aigc": pub.is_aigc,
            }
            mode = pub.mode
            log(db, pub, f"Compte : @{acc.username or acc.display_name} — mode "
                         f"{'publication directe' if mode == 'direct' else 'brouillon TikTok'}.")
    except ValueError as exc:
        with SessionLocal.begin() as db:
            fail(db, db.get(Publication, pub_id), str(exc), "validation")
        return
    except (tk.TikTokError, RuntimeError) as exc:
        # Rien n'a encore été créé chez TikTok : on peut reprogrammer sans risque de doublon
        _retry_later_or_fail(pub_id, exc)
        return

    size = path.stat().st_size
    try:
        if mode == "direct":
            publish_id, upload_url = tk.init_direct_post(token, post_info, size)
        else:
            publish_id, upload_url = tk.init_inbox_upload(token, size)
    except tk.TikTokError as exc:
        if exc.code == "network_error" or exc.http_status >= 500 or exc.code.startswith("http_"):
            # Réponse perdue ou erreur serveur TikTok : impossible de savoir si la publication a été créée
            with SessionLocal.begin() as db:
                fail(db, db.get(Publication, pub_id), UNCERTAIN + f" (détail : {exc.message})", "uncertain")
            return
        _retry_later_or_fail(pub_id, exc)
        return

    with SessionLocal.begin() as db:
        pub = db.get(Publication, pub_id)
        pub.publish_id = publish_id
        log(db, pub, f"TikTok a accepté l'envoi (publish_id {publish_id}). Envoi du fichier ({size // 1024**2} Mo)…")

    try:
        tk.upload_file(upload_url, path)
    except tk.TikTokError as exc:
        with SessionLocal.begin() as db:
            fail(db, db.get(Publication, pub_id), f"Envoi du fichier échoué : {tk.friendly(exc)}", exc.code)
        return

    with SessionLocal.begin() as db:
        pub = db.get(Publication, pub_id)
        pub.status = "processing"
        log(db, pub, "Fichier envoyé. TikTok traite la vidéo (cela peut prendre quelques minutes).")
        sync_clip_status(db, pub.clip_id)


def _retry_later_or_fail(pub_id: int, exc: Exception) -> None:
    with SessionLocal.begin() as db:
        pub = db.get(Publication, pub_id)
        code = getattr(exc, "code", None)
        msg = tk.friendly(exc) if isinstance(exc, tk.TikTokError) else str(exc)
        if code in tk.RETRYABLE_BEFORE_INIT and pub.publish_id is None:
            delay = 60 if code == "spam_risk_too_many_posts" else 10
            pub.status, pub.attempts, pub.started_at = "scheduled", 0, None
            pub.scheduled_at = utcnow() + timedelta(minutes=delay)
            log(db, pub, f"{msg} Nouvel essai à {pub.scheduled_at.astimezone(tz()):%H:%M}.", "warn")
            sync_clip_status(db, pub.clip_id)
        else:
            fail(db, pub, msg, code)


def poll_processing() -> None:
    """Suit les vidéos en cours de traitement chez TikTok (appelé par le planificateur)."""
    with SessionLocal() as db:
        ids = list(db.scalars(select(Publication.id).where(Publication.status == "processing")))
    for pub_id in ids:
        with SessionLocal.begin() as db:
            pub = db.get(Publication, pub_id, with_for_update=True)
            if not pub or pub.status != "processing":
                continue
            acc = get_account(db)
            if not acc:
                continue
            try:
                data = tk.fetch_status(access_token(db, acc), pub.publish_id)
            except (tk.TikTokError, RuntimeError) as exc:
                log(db, pub, f"Suivi du statut impossible pour l'instant : {exc}", "warn")
                continue
            status = data.get("status")
            if status == "PUBLISH_COMPLETE":
                ids_ = data.get("publicaly_available_post_id") or data.get("publicly_available_post_id") or []
                pub.post_id = str(ids_[0]) if ids_ else None
                pub.status, pub.finished_at = "published", utcnow()
                log(db, pub, "Publiée sur TikTok ✔" + (f" (vidéo {pub.post_id})" if pub.post_id else
                                                       " (visible selon la confidentialité choisie)"))
            elif status == "SEND_TO_USER_INBOX":
                pub.status, pub.finished_at = "inbox", utcnow()
                log(db, pub, "Vidéo envoyée dans tes brouillons TikTok : ouvre l'appli TikTok "
                             "(notifications / boîte de réception) pour la finaliser et la publier.")
            elif status == "FAILED":
                fail(db, pub, f"TikTok a refusé la vidéo : {data.get('fail_reason') or 'raison non précisée'}.",
                     data.get("fail_reason"))
            elif pub.started_at and utcnow() - pub.started_at > timedelta(hours=2):
                fail(db, pub, "TikTok n'a pas terminé le traitement en 2 heures. Vérifie l'état de la vidéo "
                              "dans l'application TikTok.", "timeout")
            sync_clip_status(db, pub.clip_id)


# ---------------------------------------------------------------- planificateur

def claim_next() -> int | None:
    """Réserve la prochaine publication due, si les règles le permettent. Renvoie son id."""
    with SessionLocal.begin() as db:
        conf = app_settings(db)
        if conf["queue_paused"]:
            return None
        acc = get_account(db)
        if not acc:
            return None
        # Jamais deux publications en même temps sur le compte
        busy = db.scalar(select(func.count(Publication.id)).where(Publication.status.in_(("publishing", "processing"))))
        if busy:
            return None
        last_start = db.scalar(select(func.max(Publication.started_at)))
        if last_start and utcnow() - last_start < timedelta(minutes=float(conf["min_gap_minutes"])):
            return None
        started_24h = db.scalar(select(func.count(Publication.id)).where(
            Publication.mode == "direct", Publication.started_at > utcnow() - timedelta(hours=24),
            Publication.status.in_(("publishing", "processing", "published"))))
        from app.db import Folder
        q = (select(Publication).join(Clip, Clip.id == Publication.clip_id).join(Folder, Folder.id == Clip.folder_id)
             .where(Publication.status == "scheduled", Publication.scheduled_at <= utcnow(),
                    Folder.publishing_paused.is_(False))
             .order_by(Publication.scheduled_at, Publication.id).limit(1)
             .with_for_update(skip_locked=True, of=Publication))
        pub = db.scalar(q)
        if not pub:
            return None
        if pub.mode == "direct" and started_24h >= int(conf["daily_limit"]):
            return None  # limite quotidienne : la publication reste en file
        pub.status, pub.started_at, pub.account_id = "publishing", utcnow(), acc.id
        log(db, pub, "Prise en charge par la file de publication.")
        sync_clip_status(db, pub.clip_id)
        return pub.id


def recover_stuck() -> None:
    """Publications restées « en cours d'envoi » sans worker actif (ex. redémarrage du PC)."""
    r = redis_client()
    with SessionLocal.begin() as db:
        stuck = db.scalars(select(Publication).where(
            Publication.status == "publishing", Publication.started_at < utcnow() - timedelta(minutes=15)))
        for pub in stuck:
            if r.exists(f"publication-lock:{pub.id}"):
                continue
            if pub.attempts == 0 and not pub.publish_id:
                # Jamais envoyée à TikTok : on la remet simplement en file
                pub.status, pub.started_at = "scheduled", None
                log(db, pub, "Reprise après interruption : remise en file (TikTok n'avait pas été contacté).",
                    "warn")
                sync_clip_status(db, pub.clip_id)
            elif pub.publish_id:
                pub.status = "processing"  # TikTok a reçu l'envoi : on suit son statut
                log(db, pub, "Reprise après interruption : suivi du statut chez TikTok.", "warn")
                sync_clip_status(db, pub.clip_id)
            else:
                fail(db, pub, UNCERTAIN, "interrupted")
