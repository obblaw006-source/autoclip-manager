"""Bibliothèque de tous les clips, téléchargements, paramètres, tableau de bord."""
import shutil
import zipfile

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app import storage
from app.api.folders import clip_out
from app.api.manage import _Pipe, _zip_name
from app.api.publications import pub_out
from app.db import Clip, Folder, Publication, SessionLocal
from app.security import password_is_default
from app.tiktok import service

router = APIRouter(tags=["bibliothèque"])

# Statut affiché dans la bibliothèque (demandé : en cours de traitement, prêt, programmé,
# en cours de publication, publié, échec)
LIB_STATUS = {
    "none": "ready", "scheduled": "scheduled", "publishing": "publishing", "processing": "publishing",
    "published": "published", "inbox": "published", "failed": "failed", "canceled": "ready",
}


@router.get("/api/clips")
def list_clips(q: str = "", status: str = "", folder_id: int | None = None, limit: int = Query(500, le=5000)):
    with SessionLocal() as db:
        query = select(Clip, Folder).join(Folder, Folder.id == Clip.folder_id)
        if q.strip():
            like = f"%{q.strip()}%"
            query = query.where(or_(Clip.name.ilike(like), Clip.description.ilike(like), Clip.hashtags.ilike(like),
                                    Folder.name.ilike(like)))
        if folder_id:
            query = query.where(Clip.folder_id == folder_id)
        wanted = {s for s in status.split(",") if s}
        if wanted:
            query = query.where(Clip.publish_status.in_([k for k, v in LIB_STATUS.items() if v in wanted]))
        query = query.order_by(Folder.number.desc(), Clip.position).limit(limit)
        rows = db.execute(query).all()
        out = []
        for clip, folder in rows:
            item = clip_out(clip).model_dump()
            item["status"] = LIB_STATUS.get(clip.publish_status, "ready")
            item["folder"] = {"id": folder.id, "number": folder.number, "name": folder.name}
            item["download_url"] = f"/api/clips/{clip.id}/download"
            out.append(item)
        # Dossiers en cours de découpage : statut « en cours de traitement »
        processing = [{"id": f.id, "number": f.number, "name": f.name, "progress": f.progress}
                      for f in db.scalars(select(Folder).where(Folder.status.in_(("queued", "processing"))))]
        return {"clips": out, "processing_folders": processing}


@router.get("/api/clips/{clip_id}/download")
def download_clip(clip_id: int):
    with SessionLocal() as db:
        c = db.get(Clip, clip_id)
        if not c:
            raise HTTPException(404)
        name = _zip_name(c.position, c.name)
        path = storage.absolute(c.file_path)
    return FileResponse(path, media_type="video/mp4", filename=name)


class ZipBody(BaseModel):
    clip_ids: list[int] = Field(min_length=1, max_length=5000)


@router.post("/api/clips/zip")
def zip_clips(body: ZipBody):
    with SessionLocal() as db:
        rows = db.execute(select(Clip, Folder).join(Folder).where(Clip.id.in_(body.clip_ids))
                          .order_by(Folder.number, Clip.position)).all()
        files = [(f"{storage.safe_filename(f.name, 'dossier')}/{_zip_name(c.position, c.name)}",
                  storage.absolute(c.file_path)) for c, f in rows]
    if not files:
        raise HTTPException(404, "Aucun clip.")

    def stream():
        pipe = _Pipe()
        with zipfile.ZipFile(pipe, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
            for arc, path in files:
                with path.open("rb") as src, zf.open(arc, "w", force_zip64=True) as dst:
                    while chunk := src.read(1024 * 1024):
                        dst.write(chunk)
                        yield pipe.take()
        yield pipe.take()

    return StreamingResponse(stream(), media_type="application/zip",
                             headers={"Content-Disposition": 'attachment; filename="clips-autoclip.zip"'})


# ---------------------------------------------------------------- paramètres

class SettingsBody(BaseModel):
    queue_paused: bool | None = None
    daily_limit: int | None = Field(None, ge=1, le=50)
    min_gap_minutes: float | None = Field(None, ge=0, le=24 * 60)
    app_audited: bool | None = None
    default_hashtags: str | None = Field(None, max_length=500)


@router.get("/api/settings")
def get_app_settings():
    with SessionLocal() as db:
        conf = service.app_settings(db)
    disk = shutil.disk_usage(storage.root())
    return {**conf, "timezone": service.tz().key, "password_is_default": password_is_default(),
            "disk": {"free": disk.free, "total": disk.total}}


@router.put("/api/settings")
def put_app_settings(body: SettingsBody):
    with SessionLocal.begin() as db:
        service.set_app_settings(db, body.model_dump(exclude_none=True))
    return get_app_settings()


@router.post("/api/settings/cleanup")
def cleanup(delete_sources: bool = False):
    """Supprime les fichiers temporaires ; optionnellement les vidéos originales des dossiers déjà découpés."""
    freed = 0
    root = storage.root() / "folders"
    for tmp in root.glob("*/render_tmp"):
        freed += sum(f.stat().st_size for f in tmp.rglob("*") if f.is_file())
        shutil.rmtree(tmp, ignore_errors=True)
    for part in root.glob("*/source/*.part"):
        freed += part.stat().st_size
        part.unlink()
    removed_sources = 0
    if delete_sources:
        with SessionLocal.begin() as db:
            for f in db.scalars(select(Folder).where(Folder.status == "ready", Folder.source_path.is_not(None))):
                p = storage.absolute(f.source_path)
                if p.exists():
                    freed += p.stat().st_size
                    p.unlink()
                    removed_sources += 1
                f.source_path = None
    return {"freed_bytes": freed, "removed_sources": removed_sources}


# ---------------------------------------------------------------- tableau de bord

@router.get("/api/dashboard")
def dashboard():
    with SessionLocal() as db:
        by_clip = dict(db.execute(select(Clip.publish_status, func.count(Clip.id)).group_by(Clip.publish_status)).all())
        upcoming = db.scalars(select(Publication).where(Publication.status == "scheduled")
                              .order_by(Publication.scheduled_at).limit(5)).all()
        recent = db.scalars(select(Publication).where(Publication.status.in_(("published", "inbox", "failed")))
                            .order_by(Publication.finished_at.desc().nulls_last()).limit(5)).all()
        in_flight = db.scalars(select(Publication).where(Publication.status.in_(("publishing", "processing")))).all()
        acc = service.get_account(db)
        conf = service.app_settings(db)
        return {
            "videos_imported": db.scalar(select(func.count(Folder.id)).where(Folder.source_filename.is_not(None))) or 0,
            "videos_processing": db.scalar(select(func.count(Folder.id))
                                           .where(Folder.status.in_(("queued", "processing")))) or 0,
            "clips_total": sum(by_clip.values()),
            "clips_published": by_clip.get("published", 0) + by_clip.get("inbox", 0),
            "clips_scheduled": by_clip.get("scheduled", 0),
            "clips_publishing": by_clip.get("publishing", 0) + by_clip.get("processing", 0),
            "publications_failed": db.scalar(select(func.count(Publication.id))
                                             .where(Publication.status == "failed")) or 0,
            "next": [pub_out(p) for p in upcoming],
            "recent": [pub_out(p) for p in recent],
            "in_flight": [pub_out(p) for p in in_flight],
            "queue_paused": conf["queue_paused"],
            "tiktok": {"connected": bool(acc), "display_name": acc.display_name if acc else None,
                       "username": acc.username if acc else None, "avatar_url": acc.avatar_url if acc else None,
                       "last_error": acc.last_error if acc else None},
        }
