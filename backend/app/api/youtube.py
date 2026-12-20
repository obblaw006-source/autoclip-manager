"""Lien YouTube : on récupère seulement le titre et la miniature (API publique oEmbed).

Aucune vidéo n'est téléchargée depuis YouTube : les conditions d'utilisation de
YouTube l'interdisent pour les outils tiers. Pour une vidéo dont tu es
propriétaire, télécharge l'original depuis YouTube Studio puis importe-le.
"""
import re

import httpx
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/youtube", tags=["youtube"])

YT_RE = re.compile(r"^(https?://)?(www\.|m\.)?(youtube\.com/(watch\?v=|shorts/|live/)|youtu\.be/)[\w-]{6,}")


@router.get("/lookup")
def lookup(url: str = Query(..., max_length=500)):
    if not YT_RE.match(url.strip()):
        raise HTTPException(400, "Ce lien ne ressemble pas à un lien de vidéo YouTube.")
    try:
        r = httpx.get("https://www.youtube.com/oembed", params={"url": url.strip(), "format": "json"}, timeout=10)
    except httpx.HTTPError:
        raise HTTPException(502, "YouTube est injoignable pour le moment.")
    if r.status_code in (401, 403, 404):
        raise HTTPException(404, "Vidéo introuvable, privée ou non intégrable.")
    if r.status_code != 200:
        raise HTTPException(502, f"YouTube a répondu {r.status_code}.")
    data = r.json()
    return {
        "title": data.get("title"),
        "author": data.get("author_name"),
        "thumbnail_url": data.get("thumbnail_url"),
        "studio_help": "https://support.google.com/youtube/answer/56100",
    }
