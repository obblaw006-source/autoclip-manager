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


@dramatiq.actor(max_retries=0, time_limit=24 * 3600 * 1000, queue_name="video")
def process_folder_task(folder_id: int) -> None:
    """Découpe un projet (peut durer longtemps : n'empêche pas le site de fonctionner)."""
    from app.processing import process_folder

    process_folder(folder_id)
