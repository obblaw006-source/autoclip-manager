"""Tests du découpage intelligent (74–90 s, coupures sur silences / scènes)."""
import subprocess
from fractions import Fraction

import pytest

from app.video.analysis import Analysis, analyze
from app.video.plan import total_frames_for
from app.video.smart import plan_smart, select_best

FPS = Fraction(25)


def speech_like(duration, pause_every=10.0, pause=0.8):
    """Analyse simulée : parole continue avec une pause de 0,8 s toutes les 10 s."""
    sil = [(k * pause_every - pause, k * pause_every) for k in range(1, int(duration // pause_every) + 1)]
    return Analysis(duration_s=duration, silences=sil, loudness_db=[-20.0] * int(duration))


@pytest.mark.parametrize("duration", [300, 600, 1234.5, 2700, 3 * 3600])
def test_durees_respectees_et_100_pourcent(duration):
    a = speech_like(duration)
    total = total_frames_for(duration, FPS)
    p = plan_smart(a, total, FPS, 74, 90)
    assert not p.min_relaxed
    assert p.segments[0].start_frame == 0 and p.segments[-1].end_frame == total
    for x, y in zip(p.segments, p.segments[1:]):
        assert y.start_frame == x.end_frame
    for s in p.segments:
        assert 74 <= s.frames / FPS <= 90, s


def test_coupe_dans_les_pauses_pas_au_milieu_des_phrases():
    a = speech_like(1800)
    p = plan_smart(a, total_frames_for(1800, FPS), FPS, 74, 90)
    assert set(p.cut_quality) == {"silence"}
    for s in p.segments[1:]:
        t = float(s.start_frame / FPS)
        assert any(b <= t <= e for b, e in a.silences), t


def test_changement_de_scene_dans_un_silence_prefere():
    a = speech_like(410)
    # Sans scène, 89,6 et 79,6 sont équivalents ; la scène à 89,6 doit faire pencher la balance.
    a.scenes = [(89.6, 0.9)]
    p = plan_smart(a, total_frames_for(410, FPS), FPS, 74, 90)
    cuts = [round(float(s.start_frame / FPS), 1) for s in p.segments[1:]]
    assert 89.6 in cuts
    assert p.cut_quality.count("silence+scène") == 1
    a.scenes = [(159.6, 0.9), (239.6, 0.8)]
    p = plan_smart(a, total_frames_for(400, FPS), FPS, 74, 90)
    assert p.cut_quality.count("silence+scène") == 2


def test_sans_son_ni_scene_decoupe_reguliere_valide():
    a = Analysis(duration_s=1000)
    p = plan_smart(a, total_frames_for(1000, FPS), FPS, 74, 90)
    assert all(74 <= s.frames / FPS <= 90 for s in p.segments)


@pytest.mark.parametrize("duration,expected", [(60, 1), (85, 1), (120, 2), (200, 3)])
def test_video_courte_minimum_assoupli(duration, expected):
    a = speech_like(duration)
    total = total_frames_for(duration, FPS)
    p = plan_smart(a, total, FPS, 74, 90)
    assert len(p.segments) == expected
    assert p.segments[-1].end_frame == total
    assert all(s.frames / FPS <= 90 for s in p.segments)
    feasible = any(74 * k <= duration <= 90 * k for k in range(1, 10))
    assert p.min_relaxed == (not feasible)


def test_meilleurs_passages_ordre_chronologique():
    a = speech_like(900)
    # passage très fort entre 400 et 500 s, silence total entre 100 et 300 s
    a.loudness_db = [-20.0] * 900
    for t in range(400, 500):
        a.loudness_db[t] = -5.0
    a.silences += [(100.0, 300.0)]
    p = plan_smart(a, total_frames_for(900, FPS), FPS, 74, 90)
    best = select_best(p, 3)
    assert len(best) == 3
    assert [s.index for s in best] == sorted(s.index for s in best)  # chronologique
    top = p.segments[max(range(len(p.segments)), key=lambda i: p.interest[i])]
    assert top in best and 400 <= float(top.start_frame / FPS) + 45 <= 500
    quiet = [s for s in p.segments if float(s.end_frame / FPS) <= 300 and float(s.start_frame / FPS) >= 100]
    assert not set(quiet) & set(best)


def test_analyse_reelle_ffmpeg(tmp_path):
    """Vraie vidéo : son coupé 0,8 s toutes les 10 s + changements de couleur connus."""
    src = tmp_path / "v.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", "color=c=red:s=320x180:r=25:d=100,format=yuv420p[a];"
                              "color=c=blue:s=320x180:r=25:d=100,format=yuv420p[b];"
                              "color=c=green:s=320x180:r=25:d=100,format=yuv420p[c];"
                              "[a][b][c]concat=n=3:v=1:a=0" if False else
        "testsrc2=s=320x180:r=25:d=330",
        "-f", "lavfi", "-i", "sine=f=300:d=330,volume='if(lt(mod(t\\,10)\\,9.2)\\,1\\,0)':eval=frame",
        "-vf", "drawbox=c=black:t=fill:enable='between(mod(t,100),99.6,100)'",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(src)], check=True)
    a = analyze(src, 330, True)
    assert len(a.silences) >= 25
    assert all(abs(((b + e) / 2) % 10 - 9.6) < 0.2 for b, e in a.silences[:25])
    assert len(a.loudness_db) >= 320
    assert any(abs(t - 99.6) < 0.5 for t, _ in a.scenes)  # le flash noir est détecté
    p = plan_smart(a, total_frames_for(330, FPS), FPS, 74, 90)
    assert all(74 <= s.frames / FPS <= 90 for s in p.segments)
    assert all(q.startswith("silence") for q in p.cut_quality)
