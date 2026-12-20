"""Client de l'API officielle TikTok (Login Kit v2 + Content Posting API).

Documentation : https://developers.tiktok.com/doc/login-kit-web
                https://developers.tiktok.com/doc/content-posting-api-reference-direct-post
                https://developers.tiktok.com/doc/content-posting-api-reference-upload-video

Aucune fonction ne « simule » TikTok : chaque appel part vers l'API réelle
(TIKTOK_API_BASE ne sert qu'aux tests automatiques, avec un faux serveur local).
"""
import math
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

import httpx

from app.config import get_settings

TIMEOUT = httpx.Timeout(30.0, connect=10.0)
MIN_CHUNK = 5 * 1024 * 1024     # règles TikTok : morceaux de 5 à 64 Mo
CHUNK = 10 * 1024 * 1024


class TikTokError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 0, log_id: str = ""):
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.http_status, self.log_id = code, message, http_status, log_id


@dataclass
class Tokens:
    access_token: str
    refresh_token: str
    expires_in: int
    refresh_expires_in: int
    open_id: str
    scope: str


def _base() -> str:
    return get_settings().tiktok_api_base.rstrip("/")


def authorize_url(state: str) -> str:
    s = get_settings()
    return s.tiktok_auth_url + "?" + urlencode({
        "client_key": s.tiktok_client_key,
        "scope": s.tiktok_scopes,
        "response_type": "code",
        "redirect_uri": s.tiktok_redirect_uri,
        "state": state,
    })


def _token_request(data: dict) -> Tokens:
    s = get_settings()
    try:
        r = httpx.post(f"{_base()}/v2/oauth/token/", timeout=TIMEOUT,
                       headers={"Content-Type": "application/x-www-form-urlencoded"},
                       data={"client_key": s.tiktok_client_key, "client_secret": s.tiktok_client_secret, **data})
    except httpx.HTTPError as exc:
        raise TikTokError("network_error", f"TikTok injoignable : {exc}")
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200 or "access_token" not in body:
        raise TikTokError(body.get("error", f"http_{r.status_code}"),
                          body.get("error_description", r.text[:300]), r.status_code, body.get("log_id", ""))
    return Tokens(body["access_token"], body["refresh_token"], int(body["expires_in"]),
                  int(body["refresh_expires_in"]), body["open_id"], body.get("scope", ""))


def exchange_code(code: str) -> Tokens:
    return _token_request({"code": code, "grant_type": "authorization_code",
                           "redirect_uri": get_settings().tiktok_redirect_uri})


def refresh(refresh_token: str) -> Tokens:
    return _token_request({"grant_type": "refresh_token", "refresh_token": refresh_token})


def revoke(access_token: str) -> None:
    s = get_settings()
    try:
        httpx.post(f"{_base()}/v2/oauth/revoke/", timeout=TIMEOUT,
                   data={"client_key": s.tiktok_client_key, "client_secret": s.tiktok_client_secret,
                         "token": access_token})
    except httpx.HTTPError:
        pass  # la déconnexion locale se fait quand même


def _api(method: str, path: str, token: str, **kwargs) -> dict:
    try:
        r = httpx.request(method, f"{_base()}{path}", timeout=TIMEOUT,
                          headers={"Authorization": f"Bearer {token}",
                                   "Content-Type": "application/json; charset=UTF-8"}, **kwargs)
    except httpx.HTTPError as exc:
        raise TikTokError("network_error", f"TikTok injoignable : {exc}")
    try:
        body = r.json()
    except ValueError:
        raise TikTokError(f"http_{r.status_code}", r.text[:300], r.status_code)
    err = body.get("error") or {}
    if r.status_code != 200 or err.get("code", "ok") != "ok":
        raise TikTokError(err.get("code", f"http_{r.status_code}"), err.get("message", ""), r.status_code,
                          err.get("log_id", ""))
    return body.get("data") or {}


def user_info(token: str) -> dict:
    data = _api("GET", "/v2/user/info/", token,
                params={"fields": "open_id,union_id,avatar_url,display_name,username"})
    return data.get("user", {})


def creator_info(token: str) -> dict:
    """Infos à afficher AVANT chaque publication (obligatoire selon les règles TikTok) :
    pseudo, options de confidentialité autorisées, commentaires/duo/stitch, durée max."""
    return _api("POST", "/v2/post/publish/creator_info/query/", token)


def chunk_plan(size: int) -> tuple[int, int]:
    """(taille d'un morceau, nombre de morceaux) selon les règles TikTok."""
    if size <= CHUNK or size < MIN_CHUNK:
        return size, 1
    count = size // CHUNK  # le dernier morceau absorbe le reste (≤ 2 × 10 Mo < 128 Mo)
    return CHUNK, count


def init_direct_post(token: str, post_info: dict, size: int) -> tuple[str, str]:
    chunk, count = chunk_plan(size)
    data = _api("POST", "/v2/post/publish/video/init/", token, json={
        "post_info": post_info,
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk,
                        "total_chunk_count": count},
    })
    return data["publish_id"], data["upload_url"]


def init_inbox_upload(token: str, size: int) -> tuple[str, str]:
    """Envoi dans les brouillons TikTok : l'utilisateur termine la publication dans l'appli TikTok."""
    chunk, count = chunk_plan(size)
    data = _api("POST", "/v2/post/publish/inbox/video/init/", token, json={
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk,
                        "total_chunk_count": count},
    })
    return data["publish_id"], data["upload_url"]


def upload_file(upload_url: str, path: Path, on_progress=None) -> None:
    size = path.stat().st_size
    chunk, count = chunk_plan(size)
    with path.open("rb") as f, httpx.Client(timeout=httpx.Timeout(300.0, connect=15.0)) as http:
        for i in range(count):
            start = i * chunk
            end = size - 1 if i == count - 1 else start + chunk - 1
            f.seek(start)
            data = f.read(end - start + 1)
            try:
                r = http.put(upload_url, content=data, headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(data)),
                    "Content-Range": f"bytes {start}-{end}/{size}",
                })
            except httpx.HTTPError as exc:
                raise TikTokError("upload_network_error", f"Envoi interrompu : {exc}")
            if r.status_code not in (200, 201, 206):
                raise TikTokError(f"upload_http_{r.status_code}", r.text[:300], r.status_code)
            if on_progress:
                on_progress((i + 1) / count)


def fetch_status(token: str, publish_id: str) -> dict:
    return _api("POST", "/v2/post/publish/status/fetch/", token, json={"publish_id": publish_id})


# Messages clairs pour les erreurs connues de l'API
FRIENDLY = {
    "unaudited_client_can_only_post_to_private_accounts":
        "Ton application TikTok n'est pas encore validée (audit) : TikTok n'autorise que les publications en "
        "« Moi uniquement », sur un compte réglé en privé. Choisis la visibilité « Moi uniquement » et mets ton "
        "compte en privé, ou utilise le mode « Brouillon TikTok », ou demande l'audit sur developers.tiktok.com.",
    "privacy_level_option_mismatch":
        "Cette visibilité n'est pas autorisée pour ce compte. Choisis une des options proposées.",
    "spam_risk_too_many_posts":
        "TikTok a atteint la limite de publications du jour pour ce compte. Les clips suivants restent en file.",
    "spam_risk_user_banned_from_posting": "Ce compte TikTok n'a plus le droit de publier pour le moment.",
    "reached_active_user_cap":
        "Ton application TikTok non validée a atteint la limite d'utilisateurs actifs (5 par 24 h).",
    "rate_limit_exceeded": "Trop de requêtes vers TikTok : nouvel essai automatique dans quelques minutes.",
    "access_token_invalid": "La connexion TikTok a expiré : reconnecte ton compte.",
    "scope_not_authorized":
        "Autorisation manquante : reconnecte ton compte TikTok et accepte la publication de vidéos.",
    "scope_permission_missed":
        "Ton application TikTok n'a pas l'autorisation demandée (video.publish / video.upload). Active-la "
        "dans le portail développeur TikTok.",
    "url_ownership_unverified": "Domaine non vérifié chez TikTok.",
    "picture_size_check_failed": "Format de vidéo refusé par TikTok.",
    "file_format_check_failed": "Format de vidéo refusé par TikTok.",
    "duration_check_failed": "Durée de vidéo refusée par TikTok pour ce compte.",
    "frame_rate_check_failed": "Cadence d'images refusée par TikTok.",
}

# Erreurs renvoyées AVANT toute création côté TikTok : on peut réessayer plus tard sans risque de doublon
RETRYABLE_BEFORE_INIT = {"rate_limit_exceeded", "spam_risk_too_many_posts", "spam_risk_too_many_pending_share",
                         "reached_active_user_cap", "network_error"}


def friendly(err: TikTokError) -> str:
    base = FRIENDLY.get(err.code)
    if base:
        return base
    return f"Erreur TikTok « {err.code} » : {err.message or 'sans détail'}"


def ceil_div(a: int, b: int) -> int:
    return math.ceil(a / b)
