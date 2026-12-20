from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app import storage
from app.api.folders import clip_out
from app.api.schemas import ClipOut, ClipUpdate
from app.db import Clip, SessionLocal

router = APIRouter(tags=["clips"])


@router.patch("/api/clips/{clip_id}", response_model=ClipOut)
def update_clip(clip_id: int, body: ClipUpdate):
    with SessionLocal.begin() as db:
        c = db.get(Clip, clip_id)
        if not c:
            raise HTTPException(404, "Clip introuvable.")
        if body.name is not None:
            c.name = body.name.strip() or c.name
        if body.description is not None:
            c.description = body.description
        if body.hashtags is not None:
            c.hashtags = body.hashtags.strip()
        return clip_out(c)


@router.get("/api/media/{rel_path:path}")
def media(rel_path: str):
    """Sert les vidéos et miniatures (avec prise en charge de la lecture partielle)."""
    try:
        path = storage.absolute(rel_path)
    except ValueError:
        raise HTTPException(404)
    if not path.is_file() or path.parent.name == "source":
        raise HTTPException(404)
    return FileResponse(path)
