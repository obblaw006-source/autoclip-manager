"""Tests de la gestion des dossiers : couverture, duplication, ZIP, déplacement, ordre, statistiques."""
import io
import subprocess
import zipfile

import pytest

from tests.test_api import client  # noqa: F401  (fixture)
from tests.test_render import make_video


def make_folder(client, tmp_path, name, seconds, clip_s):
    fid = client.post("/api/folders", json={"name": name}).json()["id"]
    src = make_video(tmp_path / f"{fid}.mp4", seconds)
    assert client.put(f"/api/folders/{fid}/source", content=src.read_bytes(),
                      headers={"x-filename": "v.mp4"}).status_code == 200
    assert client.post(f"/api/folders/{fid}/process", json={"mode": "exact", "clip_seconds": clip_s, "format": "original", "name_pattern": "{projet} - Partie {n}"}).status_code == 200
    d = client.get(f"/api/folders/{fid}").json()
    assert d["status"] == "ready", d["error"]
    return d


@pytest.fixture()
def two_folders(client, tmp_path):  # noqa: F811
    a = make_folder(client, tmp_path, "Projet A", 25, 5)   # 5 clips
    b = make_folder(client, tmp_path, "Projet B", 12, 5)   # 3 clips
    yield a, b
    for f in client.get("/api/folders").json():
        client.delete(f"/api/folders/{f['id']}")


def test_renommer_description_couverture(client, two_folders, tmp_path):  # noqa: F811
    a, _ = two_folders
    r = client.patch(f"/api/folders/{a['id']}", json={"name": "Nouveau nom", "description": "Ma description"})
    assert r.json()["name"] == "Nouveau nom" and r.json()["description"] == "Ma description"

    img = tmp_path / "cover.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=purple:s=1600x900",
                    "-frames:v", "1", str(img)], check=True)
    r = client.put(f"/api/folders/{a['id']}/cover", content=img.read_bytes())
    assert r.status_code == 200 and r.json()["cover_url"].endswith("cover.jpg")
    assert client.get(r.json()["cover_url"]).status_code == 200
    assert client.put(f"/api/folders/{a['id']}/cover", content=b"pas une image").status_code == 422
    r = client.delete(f"/api/folders/{a['id']}/cover")
    assert r.json()["cover_url"].endswith(".jpg") and "thumbs" in r.json()["cover_url"]  # repli : 1re miniature


def test_dupliquer(client, two_folders):  # noqa: F811
    a, _ = two_folders
    r = client.post(f"/api/folders/{a['id']}/duplicate")
    assert r.status_code == 201
    c = r.json()
    assert c["name"] == "Projet A (copie)" and c["number"] > a["number"]
    assert c["clip_count"] == 5 and c["total_duration_ms"] == a["total_duration_ms"]
    assert all(x["publish_status"] == "none" for x in c["clips"])
    # les fichiers de la copie sont lisibles et indépendants
    assert client.get(c["clips"][0]["video_url"]).status_code == 200
    client.delete(f"/api/folders/{a['id']}")
    assert client.get(c["clips"][0]["video_url"]).status_code == 200


def test_zip(client, two_folders):  # noqa: F811
    a, _ = two_folders
    r = client.get(f"/api/folders/{a['id']}/download")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert zf.testzip() is None
    names = zf.namelist()
    assert names == [f"{i:03d} - Projet_A_-_Partie_{i}.mp4" for i in range(1, 6)]
    sizes = [c["size_bytes"] for c in a["clips"]]
    assert [zf.getinfo(n).file_size for n in names] == sizes


def test_reordonner(client, two_folders):  # noqa: F811
    a, _ = two_folders
    ids = [c["id"] for c in a["clips"]]
    new = [ids[2], ids[0], ids[1], ids[3], ids[4]]
    r = client.post(f"/api/folders/{a['id']}/reorder", json={"clip_ids": new})
    assert [c["id"] for c in r.json()["clips"]] == new
    assert [c["position"] for c in r.json()["clips"]] == [1, 2, 3, 4, 5]
    assert client.post(f"/api/folders/{a['id']}/reorder", json={"clip_ids": ids[:3]}).status_code == 400


def test_deplacer_entre_dossiers(client, two_folders):  # noqa: F811
    a, b = two_folders
    moving = [a["clips"][1]["id"], a["clips"][3]["id"]]
    r = client.post("/api/clips/move", json={"clip_ids": moving, "target_folder_id": b["id"]})
    assert r.status_code == 200, r.text
    tb = r.json()
    assert tb["clip_count"] == 5
    assert [c["id"] for c in tb["clips"][-2:]] == moving
    assert [c["position"] for c in tb["clips"]] == [1, 2, 3, 4, 5]
    # l'origine est conservée (quel passage de quelle vidéo)
    assert tb["clips"][-2]["origin_index"] == 2 and tb["clips"][-1]["origin_index"] == 4
    for c in tb["clips"][-2:]:
        assert client.get(c["video_url"]).status_code == 200
    ta = client.get(f"/api/folders/{a['id']}").json()
    assert ta["clip_count"] == 3 and [c["position"] for c in ta["clips"]] == [1, 2, 3]
    # déplacer vers le même dossier : refusé
    assert client.post("/api/clips/move", json={"clip_ids": moving, "target_folder_id": b["id"]}).status_code == 400


def test_supprimer_clip(client, two_folders):  # noqa: F811
    a, _ = two_folders
    cid = a["clips"][0]["id"]
    assert client.delete(f"/api/clips/{cid}").status_code == 204
    d = client.get(f"/api/folders/{a['id']}").json()
    assert d["clip_count"] == 4 and [c["position"] for c in d["clips"]] == [1, 2, 3, 4]
    assert client.get(a["clips"][0]["video_url"]).status_code == 404


def test_description_clip(client, two_folders):  # noqa: F811
    a, _ = two_folders
    r = client.patch(f"/api/clips/{a['clips'][0]['id']}", json={"description": "Partie 1 #podcast"})
    assert r.json()["description"] == "Partie 1 #podcast"


def test_statistiques(client, two_folders):  # noqa: F811
    s = client.get("/api/stats").json()
    assert s["projects"] == 2 and s["videos_cut"] == 2
    assert s["clips"] == 8 and s["published"] == 0 and s["pending"] == 0 and s["errors"] == 0
    assert s["clips_duration_ms"] == 37000
    assert s["storage"]["clips_bytes"] > 0
