"""Tests TikTok contre un FAUX serveur TikTok local (aucun appel au vrai TikTok).

Ils vérifient : connexion OAuth, jetons chiffrés, publication directe / brouillon,
suivi du statut, protections anti-doublon, reprise après coupure, limites, planification.
"""
import os
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from tests.fake_tiktok import FakeTikTok


@pytest.fixture(scope="module")
def fake():
    f = FakeTikTok()
    yield f
    f.stop()


@pytest.fixture()
def env(tmp_path, monkeypatch, fake):
    fake.reset()
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("APP_PASSWORD", "mot-de-passe-de-test")
    monkeypatch.setenv("TIKTOK_CLIENT_KEY", "key-test")
    monkeypatch.setenv("TIKTOK_CLIENT_SECRET", "secret-test")
    monkeypatch.setenv("TIKTOK_REDIRECT_URI", "https://exemple.invalid/tiktok-callback/")
    monkeypatch.setenv("TIKTOK_API_BASE", fake.base)
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:5180")
    from app.config import get_settings
    get_settings.cache_clear()
    from app.db import AppSetting, Folder, Publication, SessionLocal, TikTokAccount
    from app.tiktok import service
    with SessionLocal.begin() as db:
        db.execute(delete(Publication))
        db.execute(delete(TikTokAccount))
        db.execute(delete(AppSetting).where(AppSetting.key != "password_hash"))
        db.execute(delete(Folder))
    r = service.redis_client()
    for k in r.scan_iter("publication-lock:*"):
        r.delete(k)
    yield
    get_settings.cache_clear()


@pytest.fixture()
def client(env, monkeypatch):
    from app import worker
    from app.main import app
    from app.tiktok.service import run_publication
    sent = []
    # En test, le worker exécute la publication tout de suite (même code que le vrai worker)
    monkeypatch.setattr(worker.publish_task, "send", lambda pid: (sent.append(pid), run_publication(pid)))
    with TestClient(app, follow_redirects=False) as c:
        c.sent = sent
        assert c.post("/api/auth/login", json={"password": "mot-de-passe-de-test"}).status_code == 200
        yield c


def make_clips(n=3, size=25 * 1024 * 1024, seconds=80):
    """Crée un dossier et des clips factices (fichiers aléatoires, le faux TikTok ne les lit pas)."""
    from app import storage
    from app.db import Clip, Folder, SessionLocal
    with SessionLocal.begin() as db:
        num = (db.scalar(text("select coalesce(max(number), 0) from folders")) or 0) + 1
        f = Folder(number=num, name=f"Test TikTok {num}", status="ready", settings={})
        db.add(f)
        db.flush()
        ids = []
        for i in range(1, n + 1):
            path = storage.clips_dir(f.id) / f"clip_{i:03d}.mp4"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("wb") as fh:
                fh.truncate(size)
            c = Clip(folder_id=f.id, position=i, name=f"CLIP {i}", description=f"Partie {i}", hashtags="#test",
                     origin_index=i, start_ms=(i - 1) * seconds * 1000, end_ms=i * seconds * 1000, frames=seconds * 30,
                     file_path=storage.relative(path), size_bytes=size, width=1080, height=1920)
            db.add(c)
            db.flush()
            ids.append(c.id)
        return f.id, ids


def connect(client, fake) -> None:
    r = client.get("/api/tiktok/connect")
    assert r.status_code == 302
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q["client_key"] == ["key-test"] and q["response_type"] == ["code"]
    assert q["redirect_uri"] == ["https://exemple.invalid/tiktok-callback/"]
    r = client.get("/api/tiktok/callback", params={"code": "code-ok", "state": q["state"][0]})
    assert r.headers["location"] == "http://localhost:5180/tiktok?connected=1"


def post_now(client, clip_id, **kw):
    body = {"clip_id": clip_id, "when": "now", "mode": "direct", "caption": "Mon clip #test",
            "privacy_level": "SELF_ONLY", "consent": True, **kw}
    return client.post("/api/publications", json=body)


def pub(client, pid):
    return next(p for p in client.get("/api/publications").json() if p["id"] == pid)


# ------------------------------------------------------------------ connexion

def test_statut_sans_configuration(client, monkeypatch):
    monkeypatch.setenv("TIKTOK_CLIENT_SECRET", "")
    from app.config import get_settings
    get_settings.cache_clear()
    s = client.get("/api/tiktok/status").json()
    assert s["configured"] is False and s["missing"] == ["TIKTOK_CLIENT_SECRET"]
    assert client.get("/api/tiktok/connect").status_code == 400


def test_routes_protegees_sans_session(env):
    from app.main import app
    with TestClient(app) as anon:
        for method, url in [("get", "/api/tiktok/status"), ("get", "/api/publications"), ("get", "/api/clips"),
                            ("get", "/api/dashboard"), ("get", "/api/settings"), ("post", "/api/tiktok/disconnect")]:
            assert getattr(anon, method)(url).status_code == 401, url
        assert anon.post("/api/auth/login", json={"password": "faux"}).status_code == 401
        assert anon.get("/api/auth/me").json()["authenticated"] is False


def test_connexion_oauth_et_jetons_chiffres(client, fake):
    # state invalide : refusé
    r = client.get("/api/tiktok/callback", params={"code": "code-ok", "state": "inventé"})
    assert "error=" in r.headers["location"]
    # refus de l'utilisateur chez TikTok
    r = client.get("/api/tiktok/callback", params={"error": "access_denied", "error_description": "refusé"})
    assert "error=" in r.headers["location"]

    connect(client, fake)
    s = client.get("/api/tiktok/status").json()
    acc = s["account"]
    assert acc["display_name"] == "Nathan Test" and acc["username"] == "nathan_test"
    assert acc["can_direct_post"] and acc["can_upload_draft"]
    assert "access_token" not in str(s) and "act." not in str(s) and "rft." not in str(s)

    from app.db import SessionLocal, TikTokAccount
    with SessionLocal() as db:
        row = db.scalar(select(TikTokAccount))
        assert "act." not in row.access_token_enc and "rft." not in row.refresh_token_enc  # chiffrés en base

    # le state est à usage unique : rejouer le même retour échoue
    r = client.get("/api/tiktok/connect")
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    client.get("/api/tiktok/callback", params={"code": "code-ok", "state": state})
    r = client.get("/api/tiktok/callback", params={"code": "code-ok", "state": state})
    assert "error=" in r.headers["location"]

    assert client.post("/api/tiktok/disconnect").json() == {"ok": True}
    assert fake.revoked and client.get("/api/tiktok/status").json()["account"] is None


def test_renouvellement_du_jeton(client, fake):
    connect(client, fake)
    from app.db import SessionLocal, TikTokAccount
    from app.tiktok import service
    with SessionLocal.begin() as db:
        db.scalar(select(TikTokAccount)).access_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    service.refresh_if_needed()
    assert "token:refresh_token" in fake.calls
    with SessionLocal() as db:
        assert db.scalar(select(TikTokAccount)).access_expires_at > datetime.now(timezone.utc) + timedelta(hours=20)


# ------------------------------------------------------------------ publication

def test_publication_directe_complete(client, fake):
    _, (c1, c2, _) = make_clips()
    assert post_now(client, c1).status_code == 400  # pas de compte connecté
    connect(client, fake)

    assert post_now(client, c1, consent=False).status_code == 400
    assert post_now(client, c1, privacy_level=None).status_code == 400  # pas de visibilité par défaut
    r = post_now(client, c1, privacy_level="PUBLIC_TO_EVERYONE")
    assert r.status_code == 400 and "audit" in r.json()["detail"]  # appli non validée

    r = post_now(client, c1)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert client.sent == [pid]
    assert len(fake.inits) == 1
    init = fake.inits[0]
    assert init["post_info"]["privacy_level"] == "SELF_ONLY" and init["post_info"]["title"] == "Mon clip #test"
    assert init["source_info"] == {"source": "FILE_UPLOAD", "video_size": 25 * 1024 * 1024,
                                   "chunk_size": 10 * 1024 * 1024, "total_chunk_count": 2}
    assert fake.uploads[init["publish_id"]] == 25 * 1024 * 1024  # fichier entièrement envoyé
    p = pub(client, pid)
    assert p["status"] == "processing" and p["publish_id"] == init["publish_id"]

    from app.tiktok import service
    service.poll_processing()
    p = pub(client, pid)
    assert p["status"] == "published" and p["post_id"] == "7300000000000000001"
    assert any("Publiée" in l["message"] for l in p["logs"])
    lib = client.get("/api/clips").json()["clips"]
    assert next(c for c in lib if c["id"] == c1)["status"] == "published"

    # Anti-doublon : impossible de republier ou reprogrammer ce clip
    r = post_now(client, c1)
    assert r.status_code == 409
    r = client.post("/api/publications", json={"clip_id": c1, "when": "2099-01-01T12:00", "mode": "direct",
                                                "privacy_level": "SELF_ONLY", "consent": True})
    assert r.status_code == 409
    assert len(fake.inits) == 1

    dash = client.get("/api/dashboard").json()
    assert dash["clips_published"] >= 1 and dash["tiktok"]["connected"] is True


def test_double_execution_du_worker_ne_publie_quune_fois(client, fake):
    _, (c1, *_) = make_clips(1)
    connect(client, fake)
    pid = post_now(client, c1).json()["id"]
    from app.tiktok.service import run_publication
    run_publication(pid)  # message redistribué en double
    run_publication(pid)
    assert len(fake.inits) == 1


def test_coupure_pendant_lenvoi_jamais_relancee(client, fake):
    _, (c1, c2) = make_clips(2)
    connect(client, fake)
    from app.db import Publication, SessionLocal
    from app.tiktok import service
    # Cas 1 : le serveur s'est arrêté après avoir commencé (attempts déjà enregistré)
    pid = client.post("/api/publications", json={"clip_id": c1, "when": "2099-01-01T12:00", "mode": "direct",
                                                  "privacy_level": "SELF_ONLY", "consent": True}).json()["id"]
    with SessionLocal.begin() as db:
        p = db.get(Publication, pid)
        p.status, p.attempts, p.started_at = "publishing", 1, datetime.now(timezone.utc) - timedelta(hours=1)
    service.recover_stuck()
    p = pub(client, pid)
    assert p["status"] == "failed" and p["error_code"] == "interrupted"
    assert fake.inits == []  # TikTok n'a pas été recontacté

    # Cas 2 : TikTok a créé la publication mais la réponse s'est perdue
    fake.drop_init_response = True
    pid2 = post_now(client, c2).json()["id"]
    p = pub(client, pid2)
    assert p["status"] == "failed" and p["error_code"] == "uncertain"
    assert len(fake.inits) == 1
    service.recover_stuck()
    service.poll_processing()
    assert len(fake.inits) == 1  # aucune relance automatique

    # Relance manuelle (après vérification sur TikTok) : nouvelle publication, l'ancienne reste dans l'historique
    fake.drop_init_response = False
    r = client.post(f"/api/publications/{pid2}/retry")
    assert r.status_code == 201
    assert pub(client, r.json()["id"])["status"] == "scheduled"  # écart minimal de 2 min respecté
    client.post(f"/api/publications/{r.json()['id']}/cancel")
    client.put("/api/settings", json={"min_gap_minutes": 0})
    r = client.post(f"/api/publications/{pid2}/retry")
    assert r.status_code == 201
    assert pub(client, r.json()["id"])["status"] == "processing"
    assert pub(client, pid2)["status"] == "failed"


def test_reprise_si_tiktok_jamais_contacte(client, fake):
    _, (c1,) = make_clips(1)
    connect(client, fake)
    from app.db import Publication, SessionLocal
    from app.tiktok import service
    pid = client.post("/api/publications", json={"clip_id": c1, "when": "2099-01-01T12:00", "mode": "direct",
                                                  "privacy_level": "SELF_ONLY", "consent": True}).json()["id"]
    with SessionLocal.begin() as db:
        p = db.get(Publication, pid)
        p.status, p.attempts, p.started_at = "publishing", 0, datetime.now(timezone.utc) - timedelta(hours=1)
    service.recover_stuck()
    assert pub(client, pid)["status"] == "scheduled"


def test_limite_de_debit_reprogramme_sans_doublon(client, fake):
    _, (c1,) = make_clips(1)
    connect(client, fake)
    fake.init_error = "rate_limit_exceeded"
    pid = post_now(client, c1).json()["id"]
    p = pub(client, pid)
    assert p["status"] == "scheduled" and p["publish_id"] is None
    assert datetime.fromisoformat(p["scheduled_at"]) > datetime.now(timezone.utc) + timedelta(minutes=5)
    assert any(l["level"] == "warn" for l in p["logs"])


def test_refus_tiktok_affiche_clairement(client, fake):
    _, (c1,) = make_clips(1)
    connect(client, fake)
    fake.init_error = "unaudited_client_can_only_post_to_private_accounts"
    p = pub(client, post_now(client, c1).json()["id"])
    assert p["status"] == "failed" and "audit" in p["error"]
    # échec : le clip peut être reprogrammé
    fake.init_error = None
    assert post_now(client, c1).status_code == 201


def test_mode_brouillon_inbox(client, fake):
    _, (c1,) = make_clips(1, size=3 * 1024 * 1024)
    connect(client, fake)
    r = post_now(client, c1, mode="inbox", privacy_level=None)
    assert r.status_code == 201, r.text
    assert fake.inits[0]["kind"] == "inbox" and fake.inits[0]["source_info"]["total_chunk_count"] == 1
    from app.tiktok import service
    service.poll_processing()
    p = pub(client, r.json()["id"])
    assert p["status"] == "inbox" and "brouillons" in p["logs"][-1]["message"]


def test_echec_traitement_tiktok(client, fake):
    _, (c1,) = make_clips(1)
    connect(client, fake)
    fake.final_status = "FAILED"
    pid = post_now(client, c1).json()["id"]
    from app.tiktok import service
    service.poll_processing()
    p = pub(client, pid)
    assert p["status"] == "failed" and "file_format_check_failed" in p["error"]


# ------------------------------------------------------------------ planification

def test_file_dattente_regles(client, fake):
    fid, (c1, c2, c3) = make_clips(3)
    connect(client, fake)
    from app.db import Publication, SessionLocal
    from app.tiktok import service
    ids = []
    for c in (c1, c2, c3):
        r = client.post("/api/publications", json={"clip_id": c, "when": "2099-01-01T12:00", "mode": "direct",
                                                    "privacy_level": "SELF_ONLY", "consent": True})
        ids.append(r.json()["id"])
    with SessionLocal.begin() as db:  # rendre les 3 publications « dues »
        for i, pid in enumerate(ids):
            db.get(Publication, pid).scheduled_at = datetime.now(timezone.utc) - timedelta(minutes=10 - i)

    client.put("/api/settings", json={"queue_paused": True})
    assert service.claim_next() is None
    client.put("/api/settings", json={"queue_paused": False, "min_gap_minutes": 0})

    client.patch(f"/api/folders/{fid}", json={"publishing_paused": True})
    assert service.claim_next() is None
    client.patch(f"/api/folders/{fid}", json={"publishing_paused": False})

    first = service.claim_next()
    assert first == ids[0]  # ordre chronologique
    assert service.claim_next() is None  # jamais deux publications en même temps
    service.run_publication(first)
    assert service.claim_next() is None  # la première est encore en traitement chez TikTok
    service.poll_processing()
    second = service.claim_next()
    assert second == ids[1]

    # limite quotidienne
    service.run_publication(second)
    service.poll_processing()
    client.put("/api/settings", json={"daily_limit": 2})
    assert service.claim_next() is None
    assert pub(client, ids[2])["status"] == "scheduled"


def test_planification_groupee(client, fake):
    _, clips = make_clips(5)
    connect(client, fake)
    start = date.today() + timedelta(days=1)
    body = {"clip_ids": list(reversed(clips)), "start_date": start.isoformat(), "days_of_week": [0, 1, 2, 3, 4, 5, 6],
            "start_time": "18:00", "end_time": "20:00", "interval_minutes": 60, "mode": "direct",
            "privacy_level": "SELF_ONLY", "consent": True, "caption_template": "{titre} {description} {hashtags}"}
    r = client.post("/api/publications/bulk", json=body)
    assert r.status_code == 201, r.text
    created = r.json()["created"]
    assert [p["clip"]["name"] for p in created] == ["CLIP 1", "CLIP 2", "CLIP 3", "CLIP 4", "CLIP 5"]
    slots = [p["scheduled_local"] for p in created]
    assert slots[:3] == [f"{start}T18:00", f"{start}T19:00", f"{start}T20:00"]
    assert slots[3] == f"{start + timedelta(days=1)}T18:00"
    assert created[0]["caption"] == "CLIP 1 Partie 1 #test"
    # relancer la même planification ne crée aucun doublon
    r2 = client.post("/api/publications/bulk", json=body).json()
    assert r2["created"] == [] and len(r2["skipped_already_scheduled"]) == 5

    # modifier / reporter / échanger / annuler
    a, b = created[0]["id"], created[1]["id"]
    assert client.patch(f"/api/publications/{a}", json={"when": f"{start}T21:30"}).json()["scheduled_local"] == \
        f"{start}T21:30"
    client.post("/api/publications/swap", json={"a": a, "b": b})
    assert pub(client, a)["scheduled_local"] == f"{start}T19:00"
    assert client.post(f"/api/publications/{b}/postpone", json={"minutes": 30}).json()["scheduled_local"] == \
        f"{start}T22:00"
    assert client.post(f"/api/publications/{a}/cancel").json()["status"] == "canceled"
    lib = {c["id"]: c["status"] for c in client.get("/api/clips").json()["clips"]}
    assert lib[clips[0]] == "ready" and lib[clips[1]] == "scheduled"
    # date passée refusée
    assert client.patch(f"/api/publications/{b}", json={"when": "2000-01-01T10:00"}).status_code == 400


def test_heure_de_bruxelles(client, fake):
    _, (c1,) = make_clips(1)
    connect(client, fake)
    r = client.post("/api/publications", json={"clip_id": c1, "when": "2099-07-01T12:00", "mode": "direct",
                                                "privacy_level": "SELF_ONLY", "consent": True}).json()
    utc = datetime.fromisoformat(r["scheduled_at"]).astimezone(timezone.utc)
    assert utc == datetime(2099, 7, 1, 10, 0, tzinfo=timezone.utc)  # 12:00 été Bruxelles = 10:00 UTC
    assert r["scheduled_local"] == "2099-07-01T12:00"


def test_boucle_du_planificateur(client, fake, monkeypatch):
    fid, (c1,) = make_clips(1)
    connect(client, fake)
    from app import scheduler, worker
    from app.db import Folder, Publication, SessionLocal
    pid = client.post("/api/publications", json={"clip_id": c1, "when": "2099-01-01T12:00", "mode": "direct",
                                                  "privacy_level": "SELF_ONLY", "consent": True}).json()["id"]
    with SessionLocal.begin() as db:
        db.get(Publication, pid).scheduled_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    state = {}
    scheduler.tick(state)   # lance la publication (worker simulé = exécution immédiate)
    assert pub(client, pid)["status"] == "processing"
    scheduler.tick(state)   # suit le statut chez TikTok
    assert pub(client, pid)["status"] == "published"

    # Découpage interrompu (worker arrêté) : relancé une fois, puis erreur claire
    relaunched = []
    monkeypatch.setattr(worker.process_folder_task, "send", lambda f: relaunched.append(f))
    from app.heartbeat import client as rc
    rc().delete(f"folder-resumed:{fid}")
    for expected in ("queued", "error"):
        with SessionLocal.begin() as db:
            f = db.get(Folder, fid)
            f.status = "processing"
        with SessionLocal.begin() as db:
            db.execute(text("update folders set updated_at = now() - interval '10 minutes' where id = :i"), {"i": fid})
        scheduler.recover_folders()
        with SessionLocal() as db:
            assert db.get(Folder, fid).status == expected
    assert relaunched == [fid]
    rc().delete(f"folder-resumed:{fid}")


def test_bibliotheque_et_parametres(client):
    fid, (c1, c2, c3) = make_clips(3, size=1024)
    client.patch(f"/api/clips/{c2}", json={"description": "Le passage avec le chat"})
    lib = client.get("/api/clips", params={"q": "chat"}).json()["clips"]
    assert [c["id"] for c in lib] == [c2]
    assert {c["id"] for c in client.get("/api/clips", params={"folder_id": fid, "status": "ready"}).json()["clips"]} \
        == {c1, c2, c3}
    assert client.get("/api/clips", params={"status": "published"}).json()["clips"] == []
    r = client.get(f"/api/clips/{c1}/download")
    assert r.status_code == 200 and "CLIP_1" in r.headers["content-disposition"] and len(r.content) == 1024
    import io
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(client.post("/api/clips/zip", json={"clip_ids": [c3, c1]}).content))
    assert [n.split("/")[-1] for n in z.namelist()] == ["001 - CLIP_1.mp4", "003 - CLIP_3.mp4"]

    s = client.get("/api/settings").json()
    assert s["daily_limit"] == 15 and s["timezone"] == "Europe/Brussels" and s["app_audited"] is False
    assert client.put("/api/settings", json={"daily_limit": 99}).status_code == 422
    assert client.put("/api/settings", json={"app_audited": True}).json()["app_audited"] is True
    assert client.post("/api/settings/cleanup").status_code == 200
    d = client.get("/api/dashboard").json()
    assert d["clips_total"] == 3 and d["tiktok"]["connected"] is False
