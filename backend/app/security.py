"""Sécurité : mot de passe de l'application, session, chiffrement des jetons TikTok.

- Les jetons TikTok sont chiffrés (Fernet / AES) avant d'être enregistrés en base
  et ne sont JAMAIS envoyés au navigateur.
- La clé secrète vient de SECRET_KEY ; si elle est vide, une clé aléatoire est
  générée une fois et conservée dans le dossier de stockage (volume Docker).
"""
import base64
import hashlib
import hmac
import os
import secrets
import time
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request

from app.config import get_settings

DEFAULT_PASSWORDS = {"", "change-moi", "changeme", "password", "admin"}


@lru_cache
def secret_key() -> str:
    s = get_settings()
    if s.secret_key and s.secret_key not in ("change-moi", "changeme"):
        return s.secret_key
    path = Path(s.storage_dir) / ".secret_key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # Création atomique : si plusieurs services démarrent ensemble, un seul fichier gagne
        tmp = path.with_name(f".secret_key.{secrets.token_hex(4)}")
        tmp.write_text(secrets.token_urlsafe(48))
        tmp.chmod(0o600)
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
        finally:
            tmp.unlink()
    return path.read_text().strip()


def _fernet() -> Fernet:
    key = hashlib.sha256(("autoclip-tokens:" + secret_key()).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        raise RuntimeError("Jeton TikTok illisible (la clé secrète a changé) : reconnecte ton compte TikTok.")


def _stored_hash() -> str | None:
    from app.db import AppSetting, SessionLocal

    with SessionLocal() as db:
        row = db.get(AppSetting, "password_hash")
        return row.value if row else None


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()
    return f"pbkdf2_sha256$600000${salt}${digest}"


def _verify_hash(password: str, stored: str) -> bool:
    try:
        _, rounds, salt, digest = stored.split("$")
        cand = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(cand, digest)
    except ValueError:
        return False


def password_source() -> str:
    """« env » (APP_PASSWORD), « db » (créé dans l'appli) ou « none » (premier lancement)."""
    if get_settings().app_password.strip():
        return "env"
    return "db" if _stored_hash() else "none"


def set_password(password: str) -> None:
    from app.db import AppSetting, SessionLocal

    with SessionLocal.begin() as db:
        row = db.get(AppSetting, "password_hash")
        if row:
            row.value = hash_password(password)
        else:
            db.add(AppSetting(key="password_hash", value=hash_password(password)))


def password_is_default() -> bool:
    return password_source() == "env" and get_settings().app_password.strip() in DEFAULT_PASSWORDS


_failed: dict[str, list[float]] = {}


def check_password(candidate: str, client_ip: str) -> bool:
    """Compare le mot de passe ; bloque 5 minutes après 10 échecs depuis la même adresse."""
    now = time.time()
    recent = [t for t in _failed.get(client_ip, []) if now - t < 300]
    if len(recent) >= 10:
        raise HTTPException(429, "Trop de tentatives. Réessaie dans 5 minutes.")
    env_pw = get_settings().app_password.strip()
    if env_pw:
        ok = hmac.compare_digest(candidate.encode(), env_pw.encode())
    else:
        stored = _stored_hash()
        ok = bool(stored) and _verify_hash(candidate, stored)
    if not ok:
        recent.append(now)
        _failed[client_ip] = recent
        time.sleep(0.5)
    else:
        _failed.pop(client_ip, None)
    return ok


def require_auth(request: Request) -> None:
    """Protège toutes les routes de l'API : il faut être connecté à AutoClip."""
    if not request.session.get("auth"):
        raise HTTPException(401, "Connexion requise.")
