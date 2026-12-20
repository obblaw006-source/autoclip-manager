"""Connexion du compte TikTok (OAuth 2.0 officiel — jamais de mot de passe TikTok ici)."""
import secrets
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse

from app.config import get_settings
from app.db import SessionLocal
from app.security import require_auth
from app.tiktok import client as tk
from app.tiktok import service

router = APIRouter(prefix="/api/tiktok", tags=["tiktok"])
STATE_TTL = 600


def account_out(acc) -> dict | None:
    if not acc:
        return None
    scopes = [s for s in (acc.scopes or "").replace(" ", "").split(",") if s]
    return {
        "open_id_suffix": acc.open_id[-6:],
        "display_name": acc.display_name,
        "username": acc.username,
        "avatar_url": acc.avatar_url,
        "scopes": scopes,
        "can_direct_post": "video.publish" in scopes,
        "can_upload_draft": "video.upload" in scopes,
        "access_expires_at": acc.access_expires_at,
        "refresh_expires_at": acc.refresh_expires_at,
        "connected_at": acc.connected_at,
        "last_error": acc.last_error,
        "creator_info": acc.creator_info,
    }


@router.get("/status", dependencies=[Depends(require_auth)])
def status():
    s = get_settings()
    with SessionLocal() as db:
        conf = service.app_settings(db)
        return {
            "configured": s.tiktok_configured,
            "missing": [k for k, v in {"TIKTOK_CLIENT_KEY": s.tiktok_client_key,
                                       "TIKTOK_CLIENT_SECRET": s.tiktok_client_secret,
                                       "TIKTOK_REDIRECT_URI": s.tiktok_redirect_uri}.items() if not v],
            "redirect_uri": s.tiktok_redirect_uri,
            "requested_scopes": s.tiktok_scopes.split(","),
            "app_audited": conf["app_audited"],
            "account": account_out(service.get_account(db)),
        }


@router.get("/connect", dependencies=[Depends(require_auth)])
def connect():
    """Redirige le navigateur vers la page d'autorisation officielle de TikTok."""
    if not get_settings().tiktok_configured:
        raise HTTPException(400, "TikTok n'est pas configuré : remplis TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET et "
                                 "TIKTOK_REDIRECT_URI dans le fichier .env, puis redémarre AutoClip.")
    state = secrets.token_urlsafe(32)
    service.redis_client().set(f"tiktok-oauth-state:{state}", "1", ex=STATE_TTL)
    return RedirectResponse(tk.authorize_url(state), status_code=302)


@router.get("/callback")
def callback(code: str | None = None, state: str | None = None, error: str | None = None,
             error_description: str | None = None):
    """Retour de TikTok. Protégé par le paramètre `state` (usage unique, 10 minutes)."""
    back = get_settings().public_base_url.rstrip("/") + "/tiktok"
    if error:
        return RedirectResponse(f"{back}?error={quote(error_description or error)}")
    if not state or not service.redis_client().delete(f"tiktok-oauth-state:{state}"):
        return RedirectResponse(f"{back}?error={quote('Lien de connexion expiré ou invalide : réessaie.')}")
    if not code:
        return RedirectResponse(f"{back}?error={quote('TikTok n’a pas renvoyé de code d’autorisation.')}")
    try:
        tokens = tk.exchange_code(code)
        try:
            profile = tk.user_info(tokens.access_token)
        except tk.TikTokError:
            profile = {}
        with SessionLocal.begin() as db:
            acc = service.save_tokens(db, tokens, profile)
            try:
                service.creator_info(db, acc)
            except tk.TikTokError as exc:
                acc.last_error = f"Infos créateur indisponibles : {tk.friendly(exc)}"
    except tk.TikTokError as exc:
        return RedirectResponse(f"{back}?error={quote(tk.friendly(exc))}")
    return RedirectResponse(f"{back}?connected=1")


@router.post("/disconnect", dependencies=[Depends(require_auth)])
def disconnect():
    with SessionLocal.begin() as db:
        acc = service.get_account(db)
        if not acc:
            return {"ok": True}
        try:
            tk.revoke(service.security.decrypt(acc.access_token_enc))
        except RuntimeError:
            pass
        db.delete(acc)
    return {"ok": True}


@router.get("/creator-info", dependencies=[Depends(require_auth)])
def creator_info():
    """Appelé à chaque ouverture de la fenêtre « Publier » (règle TikTok)."""
    with SessionLocal.begin() as db:
        acc = service.get_account(db)
        if not acc:
            raise HTTPException(400, "Connecte d'abord ton compte TikTok.")
        try:
            return service.creator_info(db, acc)
        except tk.TikTokError as exc:
            raise HTTPException(502, tk.friendly(exc))
        except RuntimeError as exc:
            raise HTTPException(400, str(exc))
