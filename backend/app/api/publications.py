"""Publications : publier maintenant, planifier, planification groupée, file d'attente, calendrier."""
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.folders import media_url
from app.db import ACTIVE_PUB_STATUSES, Clip, Folder, Publication, SessionLocal
from app.tiktok import service

router = APIRouter(prefix="/api/publications", tags=["publications"])

PRIVACY = Literal["PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY"]


class PostOptions(BaseModel):
    mode: Literal["direct", "inbox"] = "direct"
    caption: str = Field("", max_length=2200)
    privacy_level: PRIVACY | None = None
    disable_comment: bool = False
    disable_duet: bool = False
    disable_stitch: bool = False
    brand_content_toggle: bool = False
    brand_organic_toggle: bool = False
    is_aigc: bool = False
    consent: bool = False   # l'utilisateur a accepté les conditions musicales TikTok


class CreateBody(PostOptions):
    clip_id: int
    when: str = "now"       # "now" ou "AAAA-MM-JJTHH:MM" (heure de Bruxelles)


class UpdateBody(BaseModel):
    when: str | None = None
    caption: str | None = Field(None, max_length=2200)
    privacy_level: PRIVACY | None = None
    disable_comment: bool | None = None
    disable_duet: bool | None = None
    disable_stitch: bool | None = None


class BulkBody(PostOptions):
    clip_ids: list[int] = Field(min_length=1, max_length=1000)
    start_date: date
    end_date: date | None = None
    days_of_week: list[int] = Field(default_factory=lambda: list(range(7)))  # 0 = lundi … 6 = dimanche
    dates: list[date] = Field(default_factory=list)   # dates précises (en plus / à la place des jours)
    start_time: time = time(12, 0)
    end_time: time = time(20, 0)
    interval_minutes: int = Field(60, ge=1, le=24 * 60)
    caption_template: str = Field("{description} {hashtags}", max_length=2200)


def parse_when(when: str) -> datetime:
    if when == "now":
        return service.utcnow()
    try:
        local = datetime.fromisoformat(when)
    except ValueError:
        raise HTTPException(400, "Date invalide.")
    if local.tzinfo is None:
        local = local.replace(tzinfo=service.tz())
    dt = local.astimezone(service.tz())
    if dt < service.utcnow() - timedelta(minutes=1):
        raise HTTPException(400, "Cette date est déjà passée.")
    return dt


def pub_out(p: Publication) -> dict:
    c, f = p.clip, p.clip.folder
    local = p.scheduled_at.astimezone(service.tz())
    return {
        "id": p.id, "status": p.status, "mode": p.mode, "caption": p.caption, "privacy_level": p.privacy_level,
        "disable_comment": p.disable_comment, "disable_duet": p.disable_duet, "disable_stitch": p.disable_stitch,
        "brand_content_toggle": p.brand_content_toggle, "brand_organic_toggle": p.brand_organic_toggle,
        "is_aigc": p.is_aigc,
        "scheduled_at": p.scheduled_at, "scheduled_local": local.strftime("%Y-%m-%dT%H:%M"),
        "publish_id": p.publish_id, "post_id": p.post_id, "error": p.error, "error_code": p.error_code,
        "started_at": p.started_at, "finished_at": p.finished_at, "created_at": p.created_at,
        "clip": {"id": c.id, "name": c.name, "position": c.position, "duration_ms": c.duration_ms,
                 "thumb_url": media_url(c.thumb_path), "video_url": media_url(c.file_path)},
        "folder": {"id": f.id, "number": f.number, "name": f.name, "paused": f.publishing_paused},
        "logs": [{"at": l.at, "level": l.level, "message": l.message} for l in p.logs],
    }


def _check_options(db, body: PostOptions, clip: Clip) -> None:
    if not body.consent:
        raise HTTPException(400, "Coche la case d'accord avec les conditions de TikTok.")
    acc = service.get_account(db)
    if not acc:
        raise HTTPException(400, "Connecte d'abord ton compte TikTok (page Compte TikTok).")
    scopes = acc.scopes or ""
    if body.mode == "direct" and "video.publish" not in scopes:
        raise HTTPException(400, "Ton compte n'a pas donné l'autorisation « publier » (video.publish). "
                                 "Utilise le mode Brouillon TikTok ou reconnecte-toi.")
    if body.mode == "inbox" and "video.upload" not in scopes:
        raise HTTPException(400, "Autorisation « video.upload » manquante : reconnecte ton compte TikTok.")
    if body.mode == "direct" and body.privacy_level and body.privacy_level != "SELF_ONLY" \
            and not service.app_settings(db)["app_audited"]:
        raise HTTPException(400, "Ton application TikTok n'est pas encore validée par TikTok (audit) : seules les "
                                 "publications « Moi uniquement » sont acceptées. Choisis « Moi uniquement », utilise "
                                 "le mode Brouillon TikTok, ou indique dans Paramètres que l'audit est validé.")
    info = acc.creator_info or {}
    try:
        service.validate_post(info, body.mode, body.privacy_level, clip.duration_ms / 1000,
                              body.brand_content_toggle)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


def _new_pub(db, clip: Clip, body: PostOptions, at: datetime, caption: str) -> Publication:
    p = Publication(clip_id=clip.id, mode=body.mode, caption=caption, privacy_level=body.privacy_level,
                    disable_comment=body.disable_comment, disable_duet=body.disable_duet,
                    disable_stitch=body.disable_stitch, brand_content_toggle=body.brand_content_toggle,
                    brand_organic_toggle=body.brand_organic_toggle, is_aigc=body.is_aigc, scheduled_at=at,
                    status="scheduled")
    name = clip.name
    try:
        with db.begin_nested():  # savepoint : un refus ne casse pas le reste de la transaction
            db.add(p)
    except IntegrityError:
        raise HTTPException(409, f"« {name} » est déjà programmé ou publié : pas de double publication.")
    service.log(db, p, f"Programmée pour le {at.astimezone(service.tz()):%d/%m/%Y à %H:%M}.")
    service.sync_clip_status(db, clip.id)
    return p


def _dispatch_now() -> None:
    """Lance tout de suite la prochaine publication due (sans attendre le planificateur)."""
    pub_id = service.claim_next()
    if pub_id:
        from app.worker import publish_task
        publish_task.send(pub_id)


# ---------------------------------------------------------------- routes

@router.get("")
def list_publications(status: str | None = None, start: date | None = None, end: date | None = None,
                      folder_id: int | None = None, limit: int = 500):
    with SessionLocal() as db:
        q = select(Publication).join(Clip, Clip.id == Publication.clip_id)
        if status:
            q = q.where(Publication.status.in_(status.split(",")))
        if folder_id:
            q = q.where(Clip.folder_id == folder_id)
        if start:
            q = q.where(Publication.scheduled_at >= datetime.combine(start, time(), service.tz()))
        if end:
            q = q.where(Publication.scheduled_at < datetime.combine(end + timedelta(days=1), time(), service.tz()))
        q = q.order_by(Publication.scheduled_at, Publication.id).limit(min(limit, 2000))
        return [pub_out(p) for p in db.scalars(q)]


@router.post("", status_code=201)
def create_publication(body: CreateBody):
    at = parse_when(body.when)
    with SessionLocal.begin() as db:
        clip = db.get(Clip, body.clip_id)
        if not clip:
            raise HTTPException(404, "Clip introuvable.")
        _check_options(db, body, clip)
        out = pub_out(_new_pub(db, clip, body, at, body.caption.strip()))
    if body.when == "now":
        _dispatch_now()
    return out


def compute_slots(body: BulkBody, taken: list[datetime], gap: timedelta, count: int) -> list[datetime]:
    """Créneaux libres (heure de Bruxelles) selon les jours, dates, heures et intervalle choisis."""
    tzinfo, slots = service.tz(), []
    now = service.utcnow()
    end_date = body.end_date or (body.start_date + timedelta(days=365))
    days = sorted(set(body.dates)) if body.dates and not body.days_of_week else None
    d = body.start_date
    while d <= end_date and len(slots) < count:
        if (days is not None and d in days) or (days is None and (d.weekday() in body.days_of_week or d in body.dates)):
            t = datetime.combine(d, body.start_time, tzinfo)
            last = datetime.combine(d, body.end_time, tzinfo)
            while t <= last and len(slots) < count:
                if t > now and all(abs(t - x) >= gap for x in taken + slots):
                    slots.append(t)
                t += timedelta(minutes=body.interval_minutes)
        d += timedelta(days=1)
    return slots


@router.post("/bulk", status_code=201)
def bulk_schedule(body: BulkBody):
    """Planifie plusieurs clips dans l'ordre chronologique, sur les créneaux libres."""
    if body.end_time < body.start_time:
        raise HTTPException(400, "L'heure de fin doit être après l'heure de début.")
    if not body.days_of_week and not body.dates:
        raise HTTPException(400, "Choisis au moins un jour de la semaine ou une date.")
    with SessionLocal.begin() as db:
        clips = list(db.scalars(select(Clip).where(Clip.id.in_(body.clip_ids))
                                .order_by(Clip.folder_id, Clip.position)))
        if not clips:
            raise HTTPException(404, "Aucun clip trouvé.")
        active = set(db.scalars(select(Publication.clip_id).where(Publication.clip_id.in_(body.clip_ids),
                                                                  Publication.status.in_(ACTIVE_PUB_STATUSES))))
        todo = [c for c in clips if c.id not in active]
        for c in todo[:1]:
            _check_options(db, body, c)
        for c in todo:
            try:
                service.validate_post((service.get_account(db).creator_info or {}), body.mode, body.privacy_level,
                                      c.duration_ms / 1000, body.brand_content_toggle)
            except ValueError as exc:
                raise HTTPException(400, f"{c.name} : {exc}")
        conf = service.app_settings(db)
        taken = list(db.scalars(select(Publication.scheduled_at).where(Publication.status == "scheduled")))
        slots = compute_slots(body, taken, timedelta(minutes=float(conf["min_gap_minutes"])), len(todo))
        created = []
        for clip, at in zip(todo, slots):
            caption = (body.caption_template.replace("{description}", clip.description or "")
                       .replace("{hashtags}", clip.hashtags or "").replace("{titre}", clip.name)
                       .replace("{n}", str(clip.position)).strip())[:2200]
            created.append(pub_out(_new_pub(db, clip, body, at, caption or body.caption)))
        return {
            "created": created,
            "skipped_already_scheduled": [c.id for c in clips if c.id in active],
            "waiting_no_slot": [c.id for c in todo[len(slots):]],
        }


@router.patch("/{pub_id}")
def update_publication(pub_id: int, body: UpdateBody):
    with SessionLocal.begin() as db:
        p = db.get(Publication, pub_id, with_for_update=True)
        if not p:
            raise HTTPException(404)
        if p.status != "scheduled":
            raise HTTPException(409, "Seule une publication programmée (pas encore envoyée) peut être modifiée.")
        if body.when:
            p.scheduled_at = parse_when(body.when)
        for field in ("caption", "privacy_level", "disable_comment", "disable_duet", "disable_stitch"):
            v = getattr(body, field)
            if v is not None:
                setattr(p, field, v)
        service.log(db, p, f"Modifiée : {p.scheduled_at.astimezone(service.tz()):%d/%m/%Y %H:%M}.")
        return pub_out(p)


@router.post("/{pub_id}/cancel")
def cancel_publication(pub_id: int):
    with SessionLocal.begin() as db:
        p = db.get(Publication, pub_id, with_for_update=True)
        if not p:
            raise HTTPException(404)
        if p.status != "scheduled":
            raise HTTPException(409, "Trop tard : l'envoi vers TikTok a déjà commencé.")
        p.status = "canceled"
        service.log(db, p, "Annulée.")
        service.sync_clip_status(db, p.clip_id)
        return pub_out(p)


@router.post("/{pub_id}/retry", status_code=201)
def retry_publication(pub_id: int):
    """Relance un échec : crée une NOUVELLE publication (l'ancienne reste dans l'historique)."""
    with SessionLocal.begin() as db:
        old = db.get(Publication, pub_id)
        if not old:
            raise HTTPException(404)
        if old.status not in ("failed", "canceled"):
            raise HTTPException(409, "Seule une publication échouée ou annulée peut être relancée.")
        body = PostOptions(mode=old.mode, caption=old.caption, privacy_level=old.privacy_level,
                           disable_comment=old.disable_comment, disable_duet=old.disable_duet,
                           disable_stitch=old.disable_stitch, brand_content_toggle=old.brand_content_toggle,
                           brand_organic_toggle=old.brand_organic_toggle, is_aigc=old.is_aigc, consent=True)
        _check_options(db, body, old.clip)
        out = pub_out(_new_pub(db, old.clip, body, service.utcnow(), old.caption))
    _dispatch_now()
    return out


class SwapBody(BaseModel):
    a: int
    b: int


@router.post("/swap")
def swap(body: SwapBody):
    """Change l'ordre de deux publications programmées (échange leurs horaires)."""
    with SessionLocal.begin() as db:
        pa, pb = db.get(Publication, body.a, with_for_update=True), db.get(Publication, body.b, with_for_update=True)
        if not pa or not pb or pa.status != "scheduled" or pb.status != "scheduled":
            raise HTTPException(409, "Les deux publications doivent être programmées.")
        pa.scheduled_at, pb.scheduled_at = pb.scheduled_at, pa.scheduled_at
        return [pub_out(pa), pub_out(pb)]


class PostponeBody(BaseModel):
    minutes: int = Field(ge=1, le=60 * 24 * 60)


@router.post("/{pub_id}/postpone")
def postpone(pub_id: int, body: PostponeBody):
    with SessionLocal.begin() as db:
        p = db.get(Publication, pub_id, with_for_update=True)
        if not p or p.status != "scheduled":
            raise HTTPException(409, "Seule une publication programmée peut être reportée.")
        p.scheduled_at = max(p.scheduled_at, service.utcnow()) + timedelta(minutes=body.minutes)
        service.log(db, p, f"Reportée au {p.scheduled_at.astimezone(service.tz()):%d/%m/%Y %H:%M}.")
        return pub_out(p)
