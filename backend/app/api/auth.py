"""Connexion à AutoClip (mot de passe de l'application, session par cookie signé)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import security

router = APIRouter(prefix="/api/auth", tags=["connexion"])


class LoginBody(BaseModel):
    password: str = Field(max_length=200)


class SetupBody(BaseModel):
    password: str = Field(min_length=8, max_length=200)


class ChangeBody(BaseModel):
    current: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=200)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


@router.get("/me")
def me(request: Request):
    source = security.password_source()
    return {
        "authenticated": bool(request.session.get("auth")) and source != "none",
        "needs_setup": source == "none",
        "password_source": source,
        "password_is_default": security.password_is_default(),
    }


@router.post("/setup")
def setup(body: SetupBody, request: Request):
    """Premier lancement : création du mot de passe (possible une seule fois)."""
    if security.password_source() != "none":
        raise HTTPException(409, "Un mot de passe existe déjà.")
    security.set_password(body.password)
    request.session.clear()
    request.session["auth"] = True
    return {"authenticated": True}


@router.post("/login")
def login(body: LoginBody, request: Request):
    if security.password_source() == "none":
        raise HTTPException(409, "Crée d'abord ton mot de passe.")
    if not security.check_password(body.password, _ip(request)):
        raise HTTPException(401, "Mot de passe incorrect.")
    request.session.clear()
    request.session["auth"] = True
    return {"authenticated": True}


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"authenticated": False}


@router.post("/password", dependencies=[Depends(security.require_auth)])
def change_password(body: ChangeBody, request: Request):
    if security.password_source() == "env":
        raise HTTPException(409, "Le mot de passe est défini dans le fichier .env (APP_PASSWORD) : "
                                 "modifie-le là-bas puis relance AutoClip.")
    if not security.check_password(body.current, _ip(request)):
        raise HTTPException(401, "Mot de passe actuel incorrect.")
    security.set_password(body.password)
    return {"ok": True}
