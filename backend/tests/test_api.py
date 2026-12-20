"""Test de bout en bout de l'API : créer un projet, importer, découper, vérifier.

Nécessite PostgreSQL et Redis (DATABASE_URL, REDIS_URL).
"""
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.test_render import make_video


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    from app.config import get_settings
    get_settings.cache_clear()
    from app import worker
    from app.main import app
    from app.processing import process_folder
    # En test, le découpage s'exécute immédiatement au lieu de passer par le worker.
    monkeypatch.setattr(worker.process_folder_task, "send", lambda fid: process_folder(fid))
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


def test_parcours_complet(client, tmp_path):
    src = make_video(tmp_path / "ma video été.mp4", 47)

    r = client.post("/api/folders", json={"name": "Mon premier projet"})
    assert r.status_code == 201, r.text
    folder = r.json()
    fid = folder["id"]
    assert folder["status"] == "draft"

    # import en flux continu
    r = client.put(f"/api/folders/{fid}/source", content=src.read_bytes(),
                   headers={"x-filename": "ma%20video%20%C3%A9t%C3%A9.mp4"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "uploaded"
    assert r.json()["source_meta"]["duration_s"] == pytest.approx(47, abs=0.1)

    settings = {"clip_seconds": 20, "format": "9:16", "fit": "crop", "name_pattern": "{projet} #{nnn}"}
    plan = client.post(f"/api/folders/{fid}/preview-plan", json=settings).json()
    assert plan["count"] == 3
    assert [(s["start_ms"], s["end_ms"]) for s in plan["segments"]] == [(0, 20000), (20000, 40000), (40000, 47000)]

    r = client.post(f"/api/folders/{fid}/process", json=settings)
    assert r.status_code == 200, r.text

    d = client.get(f"/api/folders/{fid}").json()
    assert d["status"] == "ready", d["error"]
    assert d["qc_report"]["passed"] is True
    assert d["clip_count"] == 3
    assert d["total_duration_ms"] == 47000
    names = [c["name"] for c in d["clips"]]
    assert names == ["Mon premier projet #001", "Mon premier projet #002", "Mon premier projet #003"]
    assert [c["position"] for c in d["clips"]] == [1, 2, 3]

    # lecture partielle (nécessaire pour le lecteur vidéo)
    clip = d["clips"][0]
    r = client.get(clip["video_url"], headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    assert client.get(clip["thumb_url"]).status_code == 200

    # renommer
    r = client.patch(f"/api/clips/{clip['id']}", json={"name": "Intro"})
    assert r.json()["name"] == "Intro"

    # le fichier original n'est pas exposé
    assert client.get(f"/api/media/folders/{fid}/source/ma_video_ete.mp4").status_code == 404
    assert client.get("/api/media/../../etc/passwd").status_code == 404

    # la liste contient le dossier, numéroté
    lst = client.get("/api/folders").json()
    assert any(f["id"] == fid and f["clip_count"] == 3 for f in lst)

    # suppression
    assert client.delete(f"/api/folders/{fid}").status_code == 204
    assert client.get(f"/api/folders/{fid}").status_code == 404


def test_fichier_non_video_refuse(client, tmp_path):
    fid = client.post("/api/folders", json={"name": "Test"}).json()["id"]
    r = client.put(f"/api/folders/{fid}/source", content=b"ceci n'est pas une video" * 100,
                   headers={"x-filename": "faux.mp4"})
    assert r.status_code == 422
    client.delete(f"/api/folders/{fid}")


def test_parametres_invalides(client):
    fid = client.post("/api/folders", json={"name": "Test"}).json()["id"]
    assert client.post(f"/api/folders/{fid}/process", json={"clip_seconds": 120}).status_code == 422
    assert client.post(f"/api/folders/{fid}/process", json={"clip_seconds": 60}).status_code == 400  # pas de vidéo
    assert client.post("/api/folders", json={"name": "   "}).status_code == 422
    client.delete(f"/api/folders/{fid}")
