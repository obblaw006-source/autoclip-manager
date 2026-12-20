"""Signal de vie des processus d'arrière-plan.

Chaque processus (worker, scheduler) écrit régulièrement une clé dans Redis
avec une durée de vie courte. Si la clé disparaît, le processus est arrêté.
"""
from datetime import datetime, timezone

import redis

from app.config import get_settings

TTL_SECONDS = 90


def client() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, decode_responses=True)


def beat(name: str) -> None:
    client().set(f"heartbeat:{name}", datetime.now(timezone.utc).isoformat(), ex=TTL_SECONDS)


def last_beat(name: str) -> str | None:
    return client().get(f"heartbeat:{name}")
