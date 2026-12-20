"""Gestion des dossiers et des clips : couverture, duplication, ZIP, déplacement, ordre."""
import os
import shutil
import zipfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app import storage
from app.api.folders import BUSY, clip_out, detail, get_or_404
from app.api.schemas import ClipOut, FolderDetail
from app.db import Clip, Folder, SessionLocal
from app.video import ffmpeg as ff

router = APIRouter(tags=["gestion"])

# Un clip dans un de ces états ne peut plus être déplacé ni supprimé (étape 6)
LOCKED = ("scheduled", "publishing", "processing")  # clips à ne pas supprimer/déplacer


def _link_or_copy(src: Path, dst: Path) -> None:
    """Lien physique (instantané, ne prend pas de place) ou copie si impossible."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _renumber(db, folder_id: int) -> None:
    """Remet les positions à 1, 2, 3… sans trou, en gardant l'ordre."""
    clips = db.scalars(select(Clip).where(Clip.folder_id == folder_id).order_by(Clip.position)).all()
    for i, c in enumerate(clips, start=1):
        c.position = i


def _check_not_busy(f: Folder) -> None:
    if f.status in BUSY:
        raise HTTPException(409, "Ce dossier est en cours de découpage.")


# ---------------------------------------------------------------- couverture

@router.put("/api/folders/{folder_id}/cover", response_model=FolderDetail)
async def upload_cover(folder_id: int, request: Request):
    data = await request.body()
    if not data or len(data) > 10 * 1024**2:
        raise HTTPException(400, "Image de 10 Mo maximum.")
    with SessionLocal() as db:
        get_or_404(db, folder_id)
    folder_dir = storage.folder_dir(folder_id)
    folder_dir.mkdir(parents=True, exist_ok=True)
    raw, out = folder_dir / "cover_upload", folder_dir / "cover.jpg"
    raw.write_bytes(data)
    try:
        ff._run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-frames:v", "1",
                 "-vf", "scale='min(1280,iw)':-2", "-q:v", "3", str(out)], 60)
    except ff.FFmpegError:
        raise HTTPException(422, "Image illisible.")
    finally:
        raw.unlink(missing_ok=True)
    with SessionLocal.begin() as db:
        f = get_or_404(db, folder_id)
        f.cover_path = storage.relative(out)
        return detail(f)


@router.delete("/api/folders/{folder_id}/cover", response_model=FolderDetail)
def delete_cover(folder_id: int):
    with SessionLocal.begin() as db:
        f = get_or_404(db, folder_id)
        if f.cover_path:
            storage.absolute(f.cover_path).unlink(missing_ok=True)
        f.cover_path = None
        return detail(f)


# ---------------------------------------------------------------- duplication

@router.post("/api/folders/{folder_id}/duplicate", response_model=FolderDetail, status_code=201)
def duplicate_folder(folder_id: int):
    """Copie le projet (vidéo d'origine, réglages, clips). Les publications ne sont pas copiées."""
    with SessionLocal.begin() as db:
        src = get_or_404(db, folder_id)
        _check_not_busy(src)
        number = (db.scalar(select(func.max(Folder.number))) or 0) + 1
        copy = Folder(
            number=number, name=f"{src.name} (copie)"[:200], description=src.description,
            source_type=src.source_type, source_url=src.source_url, source_filename=src.source_filename,
            source_meta=src.source_meta, status=src.status if src.status in ("ready", "uploaded") else "draft",
            progress=src.progress, settings=dict(src.settings or {}), qc_report=src.qc_report,
        )
        db.add(copy)
        db.flush()
        new_id = copy.id

        def clone(rel: str | None, subdir: str) -> str | None:
            if not rel:
                return None
            old = storage.absolute(rel)
            if not old.exists():
                return None
            new = storage.folder_dir(new_id) / subdir / old.name
            _link_or_copy(old, new)
            return storage.relative(new)

        copy.source_path = clone(src.source_path, "source")
        copy.cover_path = clone(src.cover_path, "")
        wm = storage.folder_dir(folder_id) / "watermark.png"
        if wm.exists():
            _link_or_copy(wm, storage.folder_dir(new_id) / "watermark.png")
        for c in src.clips:
            db.add(Clip(
                folder_id=new_id, position=c.position, name=c.name, description=c.description,
                origin_folder_id=c.origin_folder_id, origin_index=c.origin_index, start_ms=c.start_ms,
                end_ms=c.end_ms, frames=c.frames, file_path=clone(c.file_path, "clips"),
                thumb_path=clone(c.thumb_path, "thumbs"), size_bytes=c.size_bytes, width=c.width,
                height=c.height, publish_status="none",
            ))
        db.flush()
        db.refresh(copy)
        return detail(copy)


# ---------------------------------------------------------------- téléchargement ZIP

class _Pipe:
    """Fichier en écriture seule dont le contenu est envoyé au navigateur au fur et à mesure."""

    def __init__(self):
        self.buf = bytearray()
        self.pos = 0

    def write(self, b) -> int:
        self.buf += b
        self.pos += len(b)
        return len(b)

    def tell(self) -> int:
        return self.pos

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        data, self.buf = bytes(self.buf), bytearray()
        return data


def _zip_name(position: int, name: str) -> str:
    return f"{position:03d} - {storage.safe_filename(name, 'clip')}.mp4"


@router.get("/api/folders/{folder_id}/download")
def download_zip(folder_id: int):
    with SessionLocal() as db:
        f = get_or_404(db, folder_id)
        files = [(_zip_name(c.position, c.name), storage.absolute(c.file_path)) for c in f.clips]
        zip_name = f"{storage.safe_filename(f.name, 'dossier')}.zip"
    if not files:
        raise HTTPException(404, "Ce dossier ne contient aucun clip.")

    def stream():
        pipe = _Pipe()
        with zipfile.ZipFile(pipe, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
            for arcname, path in files:
                with path.open("rb") as src, zf.open(arcname, "w", force_zip64=True) as dst:
                    while chunk := src.read(1024 * 1024):
                        dst.write(chunk)
                        yield pipe.take()
                yield pipe.take()
        yield pipe.take()

    return StreamingResponse(stream(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{zip_name}"'})


# ---------------------------------------------------------------- clips : ordre, déplacement, suppression

class ReorderBody(BaseModel):
    clip_ids: list[int] = Field(min_length=1)


@router.post("/api/folders/{folder_id}/reorder", response_model=FolderDetail)
def reorder_clips(folder_id: int, body: ReorderBody):
    with SessionLocal.begin() as db:
        f = get_or_404(db, folder_id)
        _check_not_busy(f)
        current = {c.id: c for c in f.clips}
        if sorted(body.clip_ids) != sorted(current):
            raise HTTPException(400, "La liste doit contenir exactement tous les clips du dossier.")
        for i, cid in enumerate(body.clip_ids, start=1):
            current[cid].position = i
        db.flush()
        db.refresh(f)
        return detail(f)


class MoveBody(BaseModel):
    clip_ids: list[int] = Field(min_length=1)
    target_folder_id: int


@router.post("/api/clips/move", response_model=FolderDetail)
def move_clips(body: MoveBody):
    """Déplace des clips vers un autre dossier (ajoutés à la fin, dans leur ordre actuel)."""
    with SessionLocal.begin() as db:
        target = get_or_404(db, body.target_folder_id)
        _check_not_busy(target)
        clips = db.scalars(select(Clip).where(Clip.id.in_(body.clip_ids))
                           .order_by(Clip.folder_id, Clip.position)).all()
        if len(clips) != len(set(body.clip_ids)):
            raise HTTPException(404, "Clip introuvable.")
        sources = {c.folder_id for c in clips}
        if target.id in sources:
            raise HTTPException(400, "Ces clips sont déjà dans ce dossier.")
        for fid in sources:
            _check_not_busy(db.get(Folder, fid))
        if any(c.publish_status in LOCKED for c in clips):
            raise HTTPException(409, "Un clip programmé ou en cours d'envoi ne peut pas être déplacé.")

        next_pos = (db.scalar(select(func.max(Clip.position)).where(Clip.folder_id == target.id)) or 0) + 1
        clips_dir, thumbs_dir = storage.clips_dir(target.id), storage.thumbs_dir(target.id)
        clips_dir.mkdir(parents=True, exist_ok=True)
        thumbs_dir.mkdir(parents=True, exist_ok=True)
        for c in clips:
            # Nom de fichier unique dans le dossier cible (le fichier est déplacé, pas copié)
            new_file = clips_dir / f"moved_{c.id}.mp4"
            shutil.move(storage.absolute(c.file_path), new_file)
            c.file_path = storage.relative(new_file)
            if c.thumb_path and storage.absolute(c.thumb_path).exists():
                new_thumb = thumbs_dir / f"moved_{c.id}.jpg"
                shutil.move(storage.absolute(c.thumb_path), new_thumb)
                c.thumb_path = storage.relative(new_thumb)
            c.folder_id, c.position = target.id, next_pos
            next_pos += 1
        db.flush()
        for fid in sources:
            _renumber(db, fid)
        db.flush()
        db.refresh(target)
        return detail(target)


@router.delete("/api/clips/{clip_id}", status_code=204)
def delete_clip(clip_id: int):
    with SessionLocal.begin() as db:
        c = db.get(Clip, clip_id)
        if not c:
            raise HTTPException(404, "Clip introuvable.")
        if c.publish_status in LOCKED:
            raise HTTPException(409, "Ce clip est programmé ou en cours d'envoi : annule d'abord sa publication.")
        _check_not_busy(c.folder)
        paths = [c.file_path, c.thumb_path]
        folder_id = c.folder_id
        db.delete(c)
        db.flush()
        _renumber(db, folder_id)
    for rel in paths:
        if rel:
            storage.absolute(rel).unlink(missing_ok=True)


# ---------------------------------------------------------------- statistiques

@router.get("/api/stats")
def stats():
    with SessionLocal() as db:
        folders = db.scalar(select(func.count(Folder.id))) or 0
        cut = db.scalar(select(func.count(Folder.id)).where(Folder.status == "ready")) or 0
        folder_errors = db.scalar(select(func.count(Folder.id)).where(Folder.status.in_(("error", "qc_failed")))) or 0
        by_status = dict(db.execute(select(Clip.publish_status, func.count(Clip.id)).group_by(Clip.publish_status)).all())
        clip_bytes = db.scalar(select(func.coalesce(func.sum(Clip.size_bytes), 0))) or 0
        clips_ms = db.scalar(select(func.coalesce(func.sum(Clip.end_ms - Clip.start_ms), 0))) or 0
        processing = db.scalar(select(func.count(Folder.id)).where(Folder.status.in_(BUSY))) or 0
    total = shutil.disk_usage(storage.root())
    return {
        "projects": folders,
        "videos_cut": cut,
        "processing": processing,
        "clips": sum(by_status.values()),
        "clips_duration_ms": int(clips_ms),
        "published": by_status.get("published", 0),
        "pending": sum(by_status.get(s, 0) for s in LOCKED),
        "errors": by_status.get("failed", 0) + folder_errors,
        "storage": {"clips_bytes": int(clip_bytes), "disk_free_bytes": total.free, "disk_total_bytes": total.total},
    }
