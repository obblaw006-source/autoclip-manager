from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select

from app import storage
from app.api.schemas import (ClipOut, FolderCreate, FolderDetail, FolderSummary, FolderUpdate, ProcessSettings)
from app.db import Clip, Folder, SessionLocal
from app.processing import DEFAULT_SETTINGS
from app.video import ffmpeg as ff
from app.video.plan import plan_segments, total_frames_for

router = APIRouter(prefix="/api/folders", tags=["dossiers"])

BUSY = ("queued", "processing")
MAX_UPLOAD_BYTES = 50 * 1024**3  # 50 Go


def media_url(rel: str | None) -> str | None:
    return f"/api/media/{rel}" if rel else None


def clip_out(c: Clip) -> ClipOut:
    return ClipOut(
        id=c.id, folder_id=c.folder_id, position=c.position, name=c.name, description=c.description,
        hashtags=c.hashtags or "", interest=c.interest,
        origin_folder_id=c.origin_folder_id, origin_index=c.origin_index, start_ms=c.start_ms, end_ms=c.end_ms,
        duration_ms=c.duration_ms, frames=c.frames, size_bytes=c.size_bytes, width=c.width, height=c.height,
        publish_status=c.publish_status, video_url=media_url(c.file_path), thumb_url=media_url(c.thumb_path),
    )


def summary(f: Folder) -> dict:
    clips = f.clips
    cover = f.cover_path or (clips[0].thumb_path if clips else None)
    return dict(
        id=f.id, number=f.number, name=f.name, description=f.description, status=f.status, progress=f.progress,
        error=f.error, source_type=f.source_type, source_url=f.source_url, source_filename=f.source_filename,
        clip_count=len(clips), total_duration_ms=sum(c.duration_ms for c in clips),
        published_count=sum(1 for c in clips if c.publish_status == "published"),
        cover_url=media_url(cover), publishing_paused=bool(f.publishing_paused),
        created_at=f.created_at, updated_at=f.updated_at,
    )


def detail(f: Folder) -> FolderDetail:
    resolutions: list[int] = []
    if f.source_meta:
        info = _info_from_meta(f.source_meta)
        resolutions = ff.available_resolutions(info)
    return FolderDetail(
        **summary(f), settings={**DEFAULT_SETTINGS, **(f.settings or {})}, source_meta=f.source_meta,
        qc_report=f.qc_report, available_resolutions=resolutions, clips=[clip_out(c) for c in f.clips],
    )


def _info_from_meta(m: dict) -> ff.SourceInfo:
    from fractions import Fraction
    return ff.SourceInfo(duration_s=m["duration_s"], video_duration_s=m.get("video_duration_s", m["duration_s"]),
                         width=m["width"], height=m["height"], fps=Fraction(m["fps"]), has_audio=m["has_audio"],
                         video_codec=m["video_codec"], audio_codec=m.get("audio_codec"), size_bytes=m["size_bytes"])


def get_or_404(db, folder_id: int) -> Folder:
    f = db.get(Folder, folder_id)
    if not f:
        raise HTTPException(404, "Dossier introuvable.")
    return f


# ---------------------------------------------------------------- CRUD

@router.get("", response_model=list[FolderSummary])
def list_folders():
    with SessionLocal() as db:
        return [summary(f) for f in db.scalars(select(Folder).order_by(Folder.number.desc()))]


@router.post("", response_model=FolderDetail, status_code=201)
def create_folder(body: FolderCreate):
    with SessionLocal.begin() as db:
        number = (db.scalar(select(func.max(Folder.number))) or 0) + 1
        f = Folder(number=number, name=body.name, description=body.description,
                   source_type="youtube" if body.source_url else "upload", source_url=body.source_url,
                   settings=dict(DEFAULT_SETTINGS), status="draft")
        db.add(f)
        db.flush()
        return detail(f)


@router.get("/{folder_id}", response_model=FolderDetail)
def get_folder(folder_id: int):
    with SessionLocal() as db:
        return detail(get_or_404(db, folder_id))


@router.patch("/{folder_id}", response_model=FolderDetail)
def update_folder(folder_id: int, body: FolderUpdate):
    with SessionLocal.begin() as db:
        f = get_or_404(db, folder_id)
        if body.name is not None:
            f.name = body.name.strip() or f.name
        if body.description is not None:
            f.description = body.description
        if body.publishing_paused is not None:
            f.publishing_paused = body.publishing_paused
        return detail(f)


@router.delete("/{folder_id}", status_code=204)
def delete_folder(folder_id: int):
    with SessionLocal.begin() as db:
        f = get_or_404(db, folder_id)
        if f.status in BUSY:
            raise HTTPException(409, "Ce dossier est en cours de découpage. Attends la fin avant de le supprimer.")
        db.delete(f)
    storage.remove_folder_files(folder_id)


# ---------------------------------------------------------------- import du fichier

@router.put("/{folder_id}/source", response_model=FolderDetail)
async def upload_source(folder_id: int, request: Request):
    """Reçoit le fichier vidéo en flux continu (fonctionne pour des fichiers de plusieurs Go)."""
    filename = storage.safe_filename(unquote(request.headers.get("x-filename", "video.mp4")))
    length = int(request.headers.get("content-length") or 0)
    if length > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Fichier trop volumineux (50 Go maximum).")
    if length and length * 2.2 > storage.disk_free_bytes():
        raise HTTPException(507, "Espace disque insuffisant pour importer et découper cette vidéo.")

    with SessionLocal() as db:
        f = get_or_404(db, folder_id)
        if f.status in BUSY:
            raise HTTPException(409, "Ce dossier est en cours de découpage.")

    src_dir = storage.source_dir(folder_id)
    if src_dir.exists():
        for old in src_dir.iterdir():
            old.unlink()
    src_dir.mkdir(parents=True, exist_ok=True)
    dest = src_dir / filename
    tmp = dest.with_suffix(dest.suffix + ".part")
    written = 0
    try:
        with tmp.open("wb") as out:
            async for chunk in request.stream():
                written += len(chunk)
                if written > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Fichier trop volumineux.")
                out.write(chunk)
        if written == 0:
            raise HTTPException(400, "Fichier vide.")
        tmp.rename(dest)
        info = ff.probe(dest)
    except ff.FFmpegError as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(422, f"Ce fichier n'est pas une vidéo lisible : {exc}")
    finally:
        tmp.unlink(missing_ok=True)

    with SessionLocal.begin() as db:
        f = get_or_404(db, folder_id)
        f.source_filename, f.source_path, f.source_meta = filename, storage.relative(dest), info.to_json()
        f.status, f.progress, f.error, f.qc_report = "uploaded", 0.0, None, None
        return detail(f)


@router.put("/{folder_id}/watermark", response_model=FolderDetail)
async def upload_watermark(folder_id: int, request: Request):
    data = await request.body()
    if not data or len(data) > 5 * 1024**2:
        raise HTTPException(400, "Image de 5 Mo maximum.")
    folder_dir = storage.folder_dir(folder_id)
    folder_dir.mkdir(parents=True, exist_ok=True)
    raw = folder_dir / "watermark_upload"
    raw.write_bytes(data)
    try:  # conversion en PNG (accepte PNG, JPG, WEBP…)
        ff._run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-frames:v", "1", str(folder_dir / "watermark.png")], 60)
    except ff.FFmpegError:
        raise HTTPException(422, "Image illisible.")
    finally:
        raw.unlink(missing_ok=True)
    with SessionLocal.begin() as db:
        f = get_or_404(db, folder_id)
        f.settings = {**DEFAULT_SETTINGS, **(f.settings or {}), "watermark_image": True}
        return detail(f)


# ---------------------------------------------------------------- découpage

@router.post("/{folder_id}/preview-plan")
def preview_plan(folder_id: int, body: ProcessSettings):
    """Liste des clips qui seront créés (avant de lancer le découpage)."""
    with SessionLocal() as db:
        f = get_or_404(db, folder_id)
        if not f.source_meta:
            raise HTTPException(400, "Importe d'abord une vidéo.")
        info = _info_from_meta(f.source_meta)
    total = total_frames_for(info.duration_s, info.fps)
    estimate = body.mode == "smart"
    if estimate:
        # Estimation sans analyse : les coupures exactes seront placées sur les silences / scènes
        from app.video.analysis import Analysis
        from app.video.smart import plan_smart
        sp = plan_smart(Analysis(duration_s=info.duration_s), total, info.fps, body.min_seconds, body.clip_seconds)
        segs, relaxed = sp.segments, sp.min_relaxed
    else:
        segs, relaxed = plan_segments(total, info.fps, body.clip_seconds, body.mode), False
    ms = lambda fr: round(fr * 1000 / info.fps)  # noqa: E731
    kept = min(body.clip_count, len(segs)) if (estimate and body.clip_count) else len(segs)
    return {
        "estimate": estimate,
        "total_segments": len(segs),
        "min_relaxed": relaxed,
        "count": kept,
        "output_size": ff.output_size(info, body.format, body.resolution),
        "segments": [{"index": s.index, "start_ms": ms(s.start_frame), "end_ms": ms(s.end_frame)} for s in segs],
    }


@router.post("/{folder_id}/process", response_model=FolderDetail)
def start_processing(folder_id: int, body: ProcessSettings):
    from app.worker import process_folder_task

    with SessionLocal.begin() as db:
        # Verrou de ligne : deux clics rapides ne lancent jamais deux découpages.
        f = db.get(Folder, folder_id, with_for_update=True)
        if not f:
            raise HTTPException(404, "Dossier introuvable.")
        if f.status in BUSY:
            raise HTTPException(409, "Le découpage est déjà en cours.")
        if not f.source_path:
            raise HTTPException(400, "Importe d'abord une vidéo.")
        if any(c.publish_status in ("scheduled", "publishing", "processing", "published", "inbox") for c in f.clips):
            raise HTTPException(409, "Des clips de ce dossier sont programmés ou publiés : redécoupage impossible.")
        if body.resolution and body.resolution not in ff.available_resolutions(_info_from_meta(f.source_meta)):
            raise HTTPException(400, "Résolution non disponible pour cette vidéo.")
        settings = body.model_dump()
        if settings["watermark_image"] and not (storage.folder_dir(folder_id) / "watermark.png").exists():
            settings["watermark_image"] = False
        f.settings = settings
        f.status, f.progress, f.error, f.qc_report = "queued", 0.0, None, None
        result = detail(f)
    process_folder_task.send(folder_id)
    return result
