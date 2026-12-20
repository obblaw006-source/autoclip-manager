"""Worker Dramatiq : exécute les tâches longues (découpage, envois TikTok)."""
import threading
import time

import dramatiq
from dramatiq.brokers.redis import RedisBroker

from app import heartbeat
from app.config import get_settings

broker = RedisBroker(url=get_settings().redis_url)
dramatiq.set_broker(broker)


@dramatiq.actor(max_retries=0)
def ping() -> None:
    """Tâche de test : prouve que le worker reçoit et exécute les tâches."""
    heartbeat.client().set("worker:last_ping", time.time(), ex=300)


def _heartbeat_loop() -> None:
    while True:
        try:
            heartbeat.beat("worker")
        except Exception as exc:  # Redis momentanément indisponible
            print(f"[worker] heartbeat échoué : {exc}")
        time.sleep(20)


threading.Thread(target=_heartbeat_loop, daemon=True).start()
