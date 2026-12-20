"""Tests de rendu réels avec FFmpeg (vidéos générées pour l'occasion)."""
import json
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest

from app.video import ffmpeg as ff
from app.video.plan import plan_segments, total_frames_for


def make_video(path: Path, seconds: float, fps: str = "25", size: str = "640x360", audio_extra: float = 0.0,
               numbered: bool = False, rotate: int | None = None) -> Path:
    """Crée une vidéo de test. numbered=True : la luminosité de chaque image code son numéro."""
    if numbered:
        v = f"color=c=black:s={size}:r={fps}:d={seconds},geq=lum='20+mod(N\\,100)*2':cb=128:cr=128"
    else:
        v = f"testsrc2=s={size}:r={fps}:d={seconds}"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", v,
           "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={seconds + audio_extra}",
           "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0" if numbered else "23", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-shortest" if audio_extra == 0 else "-y"]
    cmd += [str(path)]
    subprocess.run(cmd, check=True)
    if rotate is not None:  # comme une vidéo filmée au téléphone tenu verticalement
        rotated = path.with_name("rot_" + path.name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", str(rotate), "-i", str(path),
                        "-c", "copy", str(rotated)], check=True)
        return rotated
    return path


def run_pipeline(src: Path, out: Path, clip_s: float, mode: str = "exact", **opts):
    info = ff.probe(src)
    total = total_frames_for(info.duration_s, info.fps)
    segs = plan_segments(total, info.fps, clip_s, mode)
    ro = ff.RenderOptions(preset="ultrafast", **opts)
    files = ff.render_segments(src, info, segs, total, out, ro)
    probes = [ff.probe_clip(f) for f in files]
    report = ff.quality_check(files, segs, total, info.fps, clip_s, info.has_audio, probes)
    return info, segs, files, report


def frame_lumas(path: Path) -> list[float]:
    out = subprocess.run(["ffprobe", "-v", "error", "-f", "lavfi", "-i", f"movie={path},signalstats",
                          "-show_entries", "frame_tags=lavfi.signalstats.YAVG", "-of", "json"],
                         capture_output=True, text=True, check=True).stdout
    return [float(f["tags"]["lavfi.signalstats.YAVG"]) for f in json.loads(out)["frames"]]


def test_continuite_image_par_image(tmp_path):
    """Dernière image du clip k et première du clip k+1 doivent se suivre exactement."""
    src = make_video(tmp_path / "num.mp4", 23, numbered=True)
    info, segs, files, report = run_pipeline(src, tmp_path / "out", 5)
    assert report.passed, report.checks
    assert len(files) == 5  # 5+5+5+5+3 s
    numbers = []
    for f in files:
        numbers += [round((y - 20) / 2) for y in frame_lumas(f)]
    # 23 s x 25 im/s = 575 images, numérotées 0..99 en boucle, toutes présentes dans l'ordre
    assert len(numbers) == 575
    assert numbers == [n % 100 for n in range(575)]


def test_29_97_ips_format_vertical_flou(tmp_path):
    src = make_video(tmp_path / "src.mp4", 65.3, fps="30000/1001", size="1280x720")
    info, segs, files, report = run_pipeline(src, tmp_path / "out", 30, fmt="9:16", fit="blur", resolution=720)
    assert report.passed, report.checks
    assert len(files) == 3
    w, h = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0", str(files[0])], capture_output=True, text=True).stdout.strip().split(",")
    assert (int(w), int(h)) == (720, 1280)


def test_son_plus_long_que_image_rien_perdu(tmp_path):
    src = make_video(tmp_path / "src.mp4", 20, audio_extra=4)
    info, segs, files, report = run_pipeline(src, tmp_path / "out", 10, fmt="1:1", fit="crop")
    assert report.passed, report.checks
    assert info.duration_s == pytest.approx(24, abs=0.1)
    assert len(files) == 3  # 10 + 10 + 4 s : les 4 s de son final sont conservées


def test_filigrane_texte_et_image_mode_equilibre(tmp_path):
    src = make_video(tmp_path / "src.mp4", 31)
    logo = tmp_path / "logo.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=purple:s=200x80", "-frames:v", "1",
                    str(logo)], check=True)
    info, segs, files, report = run_pipeline(src, tmp_path / "out", 15, mode="balanced",
                                             watermark_text="@moncompte — l'été", watermark_image=logo)
    assert report.passed, report.checks
    assert len(files) == 3 and max(s.frames for s in segs) - min(s.frames for s in segs) <= 1


def test_video_plus_courte_que_un_clip(tmp_path):
    src = make_video(tmp_path / "src.mp4", 7)
    info, segs, files, report = run_pipeline(src, tmp_path / "out", 90)
    assert report.passed, report.checks
    assert len(files) == 1


def test_video_telephone_tournee(tmp_path):
    src = make_video(tmp_path / "src.mp4", 6, size="640x360", rotate=90)
    info = ff.probe(src)
    assert (info.width, info.height) == (360, 640)
    _, _, files, report = run_pipeline(src, tmp_path / "out", 4, fmt="9:16", fit="crop")
    assert report.passed, report.checks
