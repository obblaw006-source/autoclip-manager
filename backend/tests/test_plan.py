"""Tests du plan de découpage : couverture 100 %, ordre, aucun doublon, durée max."""
from fractions import Fraction

import pytest

from app.video.plan import plan_segments, split_times, total_frames_for

FPS_LIST = [Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30), Fraction(50), Fraction(60000, 1001), Fraction(60)]


def test_exemple_45_minutes_90s():
    fps = Fraction(30)
    total = total_frames_for(45 * 60, fps)
    segs = plan_segments(total, fps, 90)
    assert len(segs) == 30
    assert segs[0].start_frame == 0 and segs[-1].end_frame == total
    assert all(s.frames == 90 * 30 for s in segs)  # 01:30 pile chacun


def test_dernier_clip_plus_court():
    fps = Fraction(25)
    total = total_frames_for(200, fps)  # 3 min 20 s
    segs = plan_segments(total, fps, 90)
    assert [s.frames for s in segs] == [2250, 2250, 500]  # 90 s, 90 s, 20 s


@pytest.mark.parametrize("fps", FPS_LIST)
@pytest.mark.parametrize("clip_s", [30, 45, 60, 90, 17, 89.5])
@pytest.mark.parametrize("duration", [0.5, 29.9, 90, 90.01, 181.37, 2700, 3 * 3600 + 7.3])
@pytest.mark.parametrize("mode", ["exact", "balanced"])
def test_regles_toujours_respectees(fps, clip_s, duration, mode):
    total = total_frames_for(duration, fps)
    segs = plan_segments(total, fps, clip_s, mode)
    # couverture + ordre + aucun chevauchement
    assert segs[0].start_frame == 0
    assert segs[-1].end_frame == total
    for a, b in zip(segs, segs[1:]):
        assert b.start_frame == a.end_frame
    # durée max jamais dépassée
    assert all(s.frames / fps <= clip_s for s in segs)
    # instants de coupe strictement croissants et entre deux images
    times = split_times(segs, fps)
    assert times == sorted(times)
    for t, s in zip(times, segs[1:]):
        assert (s.start_frame - 1) / fps < t < s.start_frame / fps


def test_mode_equilibre_evite_un_minuscule_dernier_clip():
    fps = Fraction(30)
    total = total_frames_for(182, fps)  # 3 min 02 s
    exact = plan_segments(total, fps, 90, "exact")
    bal = plan_segments(total, fps, 90, "balanced")
    assert exact[-1].frames == 2 * 30          # dernier clip de 2 s
    assert len(bal) == len(exact) == 3
    assert max(s.frames for s in bal) - min(s.frames for s in bal) <= 1


@pytest.mark.parametrize("bad", [0, 0.5, 91, 120])
def test_duree_invalide_refusee(bad):
    with pytest.raises(ValueError):
        plan_segments(1000, Fraction(30), bad)
