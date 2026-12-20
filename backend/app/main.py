import shutil
import subprocess
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from sqlalchemy import text

from app import heartbeat
from app.api import clips, folders, manage, youtube
from app.config import get_settings
from app.db import engine

settings = get_settings()

app = FastAPI(title="AutoClip Manager API")
app.include_router(folders.router)
app.include_router(clips.router)
app.include_router(youtube.router)
app.include_router(manage.router)


def _check(fn) -> dict:
    try:
        return {"ok": True, "detail": fn()}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)}


def _db() -> str:
    with engine.connect() as conn:
        return conn.execute(text("select version()")).scalar_one().split(",")[0]


def _redis() -> str:
    heartbeat.client().ping()
    return "PONG"


def _ffmpeg() -> str:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg introuvable")
    out = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True)
    return out.stdout.splitlines()[0]


def _process(name: str):
    def check() -> str:
        beat = heartbeat.last_beat(name)
        if not beat:
            raise RuntimeError(f"{name} ne répond pas")
        return f"dernier signal {beat}"
    return check


@app.get("/api/health")
def health() -> dict:
    checks = {
        "database": _check(_db),
        "redis": _check(_redis),
        "ffmpeg": _check(_ffmpeg),
        "worker": _check(_process("worker")),
        "scheduler": _check(_process("scheduler")),
    }
    return {
        "ok": all(c["ok"] for c in checks.values()),
        "server_time": datetime.now(ZoneInfo(settings.app_timezone)).isoformat(),
        "timezone": settings.app_timezone,
        "checks": checks,
    }


@app.post("/api/health/worker-test")
def worker_test() -> dict:
    """Envoie une vraie tâche au worker et attend qu'il l'exécute."""
    from app.worker import ping

    r = heartbeat.client()
    r.delete("worker:last_ping")
    ping.send()
    for _ in range(50):
        if r.get("worker:last_ping"):
            return {"ok": True, "detail": "Le worker a exécuté la tâche de test."}
        time.sleep(0.2)
    return {"ok": False, "detail": "Le worker n'a pas exécuté la tâche en 10 secondes."}
