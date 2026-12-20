"""Planificateur : se réveille toutes les 15 secondes.

- lance les publications TikTok dont l'heure est arrivée (une à la fois par compte),
- suit les vidéos que TikTok est en train de traiter,
- renouvelle le jeton TikTok avant son expiration,
- répare ce qui a été interrompu (redémarrage du PC, coupure).
"""
import time
import traceback
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import heartbeat
from app.db import Folder, SessionLocal
from app.tiktok import service

TICK_SECONDS = 15
REFRESH_EVERY = 600  # vérifie le jeton toutes les 10 minutes


def _step(name: str, fn) -> None:
    try:
        fn()
    except Exception:
        print(f"[scheduler] erreur pendant « {name} » :\n{traceback.format_exc()}")


def recover_folders() -> None:
    """Découpage interrompu (worker arrêté) : relance automatique une fois, puis erreur claire."""
    from app.worker import process_folder_task

    r = heartbeat.client()
    limit = datetime.now(timezone.utc) - timedelta(minutes=3)
    with SessionLocal.begin() as db:
        folders = db.scalars(select(Folder).where(Folder.status == "processing", Folder.updated_at < limit)
                             .with_for_update(skip_locked=True))
        for f in folders:
            if r.exists(f"folder-running:{f.id}"):
                continue
            if r.set(f"folder-resumed:{f.id}", 1, nx=True, ex=24 * 3600):
                f.status, f.progress, f.error = "queued", 0.0, None
                print(f"[scheduler] dossier {f.id} : découpage interrompu, relance automatique")
                process_folder_task.send(f.id)
            else:
                f.status = "error"
                f.error = ("Le découpage a été interrompu deux fois (arrêt du PC ou manque de mémoire). "
                           "Relance-le depuis le dossier ; si ça recommence, choisis une résolution plus basse.")


def tick(state: dict) -> None:
    _step("reprise des publications", service.recover_stuck)
    _step("reprise des découpages", recover_folders)
    if time.time() - state.get("refresh", 0) > REFRESH_EVERY:
        state["refresh"] = time.time()
        _step("renouvellement du jeton", service.refresh_if_needed)
    _step("suivi TikTok", service.poll_processing)

    def dispatch() -> None:
        from app.worker import publish_task

        pub_id = service.claim_next()
        if pub_id:
            print(f"[scheduler] publication {pub_id} confiée au worker")
            publish_task.send(pub_id)

    _step("lancement des publications", dispatch)


def main() -> None:
    print(f"[scheduler] démarré, fuseau {service.tz()}")
    state: dict = {}
    while True:
        try:
            heartbeat.beat("scheduler")
        except Exception as exc:
            print(f"[scheduler] heartbeat échoué : {exc}")
        tick(state)
        time.sleep(TICK_SECONDS)


if __name__ == "__main__":
    main()
