"""Analyse d'une vidéo pour bien placer les coupures et repérer les passages intéressants.

Deux lectures rapides avec FFmpeg :
1. le son : silences (pauses entre les phrases) + volume moyen de chaque seconde ;
2. l'image (réduite, 4 images/s) : changements de scène.

Tout est mesuré, rien n'est inventé : si la vidéo n'a pas de son, seuls les
changements de scène sont utilisés ; s'il n'y a ni l'un ni l'autre, on coupe
de façon régulière.
"""
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

SILENCE_DB = -35       # en dessous : considéré comme silence
SILENCE_MIN_S = 0.30   # durée minimale d'une pause
SCENE_THRESHOLD = 0.30


@dataclass
class Analysis:
    duration_s: float
    silences: list[tuple[float, float]] = field(default_factory=list)   # (début, fin)
    scenes: list[tuple[float, float]] = field(default_factory=list)     # (instant, intensité 0..1)
    loudness_db: list[float] = field(default_factory=list)              # une valeur par seconde

    def to_json(self) -> dict:
        return {
            "silences": len(self.silences),
            "scenes": len(self.scenes),
            "seconds_measured": len(self.loudness_db),
        }


def _run_with_progress(cmd: list[str], duration_s: float, on_progress: Callable[[float], None] | None) -> str:
    proc = subprocess.Popen(cmd + ["-progress", "pipe:1", "-nostats"], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    import threading

    err: list[str] = []
    t = threading.Thread(target=lambda: err.extend(proc.stderr), daemon=True)  # type: ignore[arg-type]
    t.start()
    for line in proc.stdout:  # type: ignore[union-attr]
        if on_progress and line.startswith("out_time_us="):
            try:
                on_progress(min(1.0, int(line.split("=", 1)[1]) / 1e6 / max(duration_s, 0.001)))
            except ValueError:
                pass
    proc.wait()
    t.join(timeout=5)
    if proc.returncode != 0:
        raise RuntimeError("".join(err)[-1500:])
    return "".join(err)


def _audio_pass(source: Path, duration_s: float, on_progress) -> tuple[list[tuple[float, float]], list[float]]:
    with tempfile.TemporaryDirectory() as tmp:
        meta = Path(tmp) / "rms.txt"
        af = (f"silencedetect=noise={SILENCE_DB}dB:d={SILENCE_MIN_S},"
              f"aresample=8000,asetnsamples=n=8000,astats=metadata=1:reset=1,"
              f"ametadata=print:key=lavfi.astats.Overall.RMS_level:file={meta}")
        stderr = _run_with_progress(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(source), "-vn", "-map", "0:a:0",
                                     "-af", af, "-f", "null", "-"], duration_s, on_progress)
        rms = []
        if meta.exists():
            for line in meta.read_text().splitlines():
                if "RMS_level=" in line:
                    v = line.split("=", 1)[1].strip()
                    rms.append(-90.0 if v in ("-inf", "nan") else max(-90.0, float(v)))

    silences: list[tuple[float, float]] = []
    start = None
    for line in stderr.splitlines():
        if m := re.search(r"silence_start: (-?[\d.]+)", line):
            start = max(0.0, float(m.group(1)))
        elif (m := re.search(r"silence_end: ([\d.]+)", line)) and start is not None:
            silences.append((start, float(m.group(1))))
            start = None
    if start is not None:  # silence jusqu'à la fin
        silences.append((start, duration_s))
    return silences, rms


def _scene_pass(source: Path, duration_s: float, on_progress) -> list[tuple[float, float]]:
    with tempfile.TemporaryDirectory() as tmp:
        meta = Path(tmp) / "scenes.txt"
        vf = f"fps=4,scale=192:-2,select='gt(scene\\,{SCENE_THRESHOLD})',metadata=print:file={meta}"
        _run_with_progress(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(source), "-an", "-map", "0:v:0",
                            "-vf", vf, "-f", "null", "-"], duration_s, on_progress)
        scenes, t = [], None
        if meta.exists():
            for line in meta.read_text().splitlines():
                if m := re.search(r"pts_time:([\d.]+)", line):
                    t = float(m.group(1))
                elif "lavfi.scene_score=" in line and t is not None:
                    scenes.append((t, min(1.0, float(line.split("=", 1)[1]))))
                    t = None
        return scenes


def analyze(source: Path, duration_s: float, has_audio: bool,
            on_progress: Callable[[float], None] | None = None) -> Analysis:
    a = Analysis(duration_s=duration_s)
    report = (lambda lo, hi: (lambda p: on_progress(lo + (hi - lo) * p))) if on_progress else (lambda lo, hi: None)
    if has_audio:
        a.silences, a.loudness_db = _audio_pass(source, duration_s, report(0.0, 0.4))
    a.scenes = _scene_pass(source, duration_s, report(0.4 if has_audio else 0.0, 1.0))
    return a
