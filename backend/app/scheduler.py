"""Planificateur : se réveille toutes les 30 secondes.

Étape 2 : il signale seulement qu'il est vivant.
Étape 6 : il lancera les publications dont l'heure est arrivée.
"""
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from app import heartbeat
from app.config import get_settings

TICK_SECONDS = 30


def main() -> None:
    tz = ZoneInfo(get_settings().app_timezone)
    print(f"[scheduler] démarré, fuseau {tz}")
    while True:
        try:
            heartbeat.beat("scheduler")
        except Exception as exc:
            print(f"[scheduler] heartbeat échoué : {exc}")
        print(f"[scheduler] tick {datetime.now(tz):%Y-%m-%d %H:%M:%S %Z}")
        time.sleep(TICK_SECONDS)


if __name__ == "__main__":
    main()
