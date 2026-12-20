"""Tout ce qui parle à FFmpeg / ffprobe : analyse, rendu des clips, vérifications."""
import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Callable

from app.video.plan import Segment, split_times

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MAX_FPS = Fraction(60)


class FFmpegError(RuntimeError):
    pass


# ---------------------------------------------------------------- analyse

@dataclass
class SourceInfo:
    duration_s: float       # durée à couvrir (max vidéo / audio)
    video_duration_s: float  # durée de la piste vidéo seule
    width: int              # largeur affichée (rotation appliquée)
    height: int
    fps: Fraction           # cadence de sortie (constante)
    has_audio: bool
    video_codec: str
    audio_codec: str | None
    size_bytes: int

    def to_json(self) -> dict:
        return {
            "duration_s": self.duration_s,
            "width": self.width,
            "height": self.height,
            "fps": f"{self.fps.numerator}/{self.fps.denominator}",
            "has_audio": self.has_audio,
            "video_codec": self.video_codec,
            "audio_codec": self.audio_codec,
            "size_bytes": self.size_bytes,
        }


def _run(cmd: list[str], timeout: float | None = None) -> subprocess.CompletedProcess:
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if res.returncode != 0:
        raise FFmpegError(res.stderr.strip()[-2000:] or f"{cmd[0]} a échoué")
    return res


def _fraction(value: str | None) -> Fraction | None:
    try:
        f = Fraction(value)  # "30000/1001"
        return f if f > 0 else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _rotation(stream: dict) -> int:
    for sd in stream.get("side_data_list", []) or []:
        if "rotation" in sd:
            return int(float(sd["rotation"]))
    return int(float(stream.get("tags", {}).get("rotate", 0) or 0))


def probe(path: Path) -> SourceInfo:
    res = _run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], 120)
    data = json.loads(res.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video:
        raise FFmpegError("Ce fichier ne contient pas de piste vidéo.")

    fps = _fraction(video.get("avg_frame_rate")) or _fraction(video.get("r_frame_rate"))
    if not fps or fps > 240:
        fps = Fraction(30)
    fps = min(fps.limit_denominator(1001), MAX_FPS)

    fmt_dur = data.get("format", {}).get("duration")
    v_dur = float(video["duration"]) if video.get("duration") not in (None, "N/A") else float(fmt_dur or 0)
    a_dur = float(audio["duration"]) if audio and audio.get("duration") not in (None, "N/A") else 0.0
    if max(v_dur, a_dur) <= 0:
        raise FFmpegError("Impossible de lire la durée de la vidéo.")

    w, h = int(video["width"]), int(video["height"])
    if abs(_rotation(video)) % 180 == 90:
        w, h = h, w

    return SourceInfo(
        duration_s=max(v_dur, a_dur),
        video_duration_s=v_dur or max(v_dur, a_dur),
        width=w,
        height=h,
        fps=fps,
        has_audio=audio is not None,
        video_codec=video.get("codec_name", "?"),
        audio_codec=audio.get("codec_name") if audio else None,
        size_bytes=path.stat().st_size,
    )


def video_stream_duration(path: Path) -> float:
    res = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration",
                "-of", "default=nw=1:nk=1", str(path)], 60)
    return float(res.stdout.strip() or 0)


# ---------------------------------------------------------------- format de sortie

ASPECTS = {"9:16": Fraction(9, 16), "1:1": Fraction(1, 1)}
RESOLUTIONS = [2160, 1440, 1080, 720, 480]


def available_resolutions(info: SourceInfo) -> list[int]:
    """Résolutions proposées (côté court), jamais au-dessus de l'original."""
    short = min(info.width, info.height)
    return [r for r in RESOLUTIONS if r <= short] or [short - short % 2]


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


def output_size(info: SourceInfo, fmt: str, resolution: int | None) -> tuple[int, int]:
    short_src = min(info.width, info.height)
    # « Maximale » : 9:16 et 1:1 plafonnés à 1080 (1080x1920 = format TikTok recommandé)
    default = short_src if fmt == "original" else min(short_src, 1080)
    short = min(resolution or default, short_src)
    if fmt == "original":
        scale = short / short_src
        return _even(info.width * scale), _even(info.height * scale)
    aspect = ASPECTS[fmt]  # largeur / hauteur
    if aspect < 1:  # vertical : la largeur est le côté court
        return _even(short), _even(short / aspect)
    return _even(short), _even(short)


@dataclass
class RenderOptions:
    fmt: str = "original"            # original | 9:16 | 1:1
    fit: str = "blur"                # crop | blur (pour 9:16 et 1:1)
    resolution: int | None = None    # côté court en pixels, None = original
    watermark_text: str = ""
    watermark_image: Path | None = None
    watermark_position: str = "bottom-right"  # top-left | top-right | bottom-left | bottom-right
    watermark_opacity: float = 0.7
    crf: int = 18
    preset: str = "fast"


def _position(pos: str, margin: str = "24") -> tuple[str, str]:
    x = margin if "left" in pos else f"W-w-{margin}"
    y = margin if "top" in pos else f"H-h-{margin}"
    return x, y


def build_filter(info: SourceInfo, opts: RenderOptions, total_frames: int, text_file: Path | None) -> str:
    W, H = output_size(info, opts.fmt, opts.resolution)
    fps = f"{opts_fps(info)}"
    # Si le son dure plus longtemps que l'image, on prolonge la dernière image : rien n'est perdu.
    pad = max(0.0, info.duration_s - info.video_duration_s) + 1.0
    chain = [f"[0:v]fps={fps},tpad=stop_mode=clone:stop_duration={pad:.3f},setsar=1[v0]"]

    if opts.fmt == "original" or opts.fit == "crop":
        if opts.fmt == "original":
            chain.append(f"[v0]scale={W}:{H}:flags=lanczos[v1]")
        else:
            chain.append(f"[v0]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}[v1]")
    else:  # fond flouté : rien n'est coupé à l'image
        chain.append(
            f"[v0]split[a][b];"
            f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=20:2,eq=brightness=-0.08[bg];"
            f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v1]"
        )

    last = "v1"
    if opts.watermark_image:
        x, y = _position(opts.watermark_position)
        chain.append(f"[1:v]scale={_even(W * 0.2)}:-2,format=rgba,colorchannelmixer=aa={opts.watermark_opacity:.2f}[wm]")
        chain.append(f"[{last}][wm]overlay={x}:{y}[v2]")
        last = "v2"
    if text_file:
        pos = opts.watermark_position
        if opts.watermark_image:  # texte sur le bord opposé pour ne pas recouvrir l'image
            pos = pos.replace("top", "B").replace("bottom", "top").replace("B", "bottom")
        x, y = _position(pos, "32")
        x, y = x.replace("w", "tw"), y.replace("h", "th")
        chain.append(
            f"[{last}]drawtext=fontfile={FONT}:textfile='{text_file}':fontsize={max(16, int(H * 0.032))}:"
            f"fontcolor=white@{opts.watermark_opacity:.2f}:borderw=2:bordercolor=black@0.45:x={x}:y={y}[v3]"
        )
        last = "v3"
    chain.append(f"[{last}]format=yuv420p,trim=end_frame={total_frames}[vout]")
    return ";".join(chain)


def opts_fps(info: SourceInfo) -> str:
    return f"{info.fps.numerator}/{info.fps.denominator}"


# ---------------------------------------------------------------- rendu

ProgressFn = Callable[[float], None]


def render_segments(
    source: Path,
    info: SourceInfo,
    segments: list[Segment],
    total_frames: int,
    out_dir: Path,
    opts: RenderOptions,
    on_progress: ProgressFn | None = None,
) -> list[Path]:
    """Encode la vidéo UNE seule fois et la coupe aux images prévues.

    Le « segment muxer » de FFmpeg écrit chaque image dans exactement un fichier :
    aucun passage ne peut être perdu ni dupliqué entre deux clips.
    """
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    times = split_times(segments, info.fps)
    target_duration = float(Fraction(total_frames) / info.fps)

    with tempfile.TemporaryDirectory() as tmp:
        text_file = None
        if opts.watermark_text.strip():
            text_file = Path(tmp) / "wm.txt"
            text_file.write_text(opts.watermark_text.strip(), encoding="utf-8")

        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-i", str(source)]
        if opts.watermark_image:
            cmd += ["-i", str(opts.watermark_image)]
        cmd += ["-filter_complex", build_filter(info, opts, total_frames, text_file), "-map", "[vout]"]
        if info.has_audio:
            cmd += ["-map", "0:a:0", "-af", f"aresample=async=1,apad,atrim=end={target_duration:.6f}",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
        cmd += [
            "-c:v", "libx264", "-preset", opts.preset, "-crf", str(opts.crf),
            "-profile:v", "high", "-r", opts_fps(info), "-frames:v", str(total_frames),
        ]
        if times:
            ts = ",".join(f"{t:.6f}" for t in times)
            cmd += ["-force_key_frames", ts, "-f", "segment", "-segment_times", ts]
        else:
            cmd += ["-f", "segment", "-segment_times", f"{target_duration + 10:.3f}"]
        cmd += [
            "-segment_format", "mp4", "-segment_format_options", "movflags=+faststart",
            "-reset_timestamps", "1", "-segment_start_number", "1",
            "-progress", "pipe:1", "-nostats",
            str(out_dir / "clip_%03d.mp4"),
        ]

        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        stderr_tail: list[str] = []

        import threading

        def _drain():
            for line in proc.stderr:  # type: ignore[union-attr]
                stderr_tail.append(line)
                del stderr_tail[:-40]

        t = threading.Thread(target=_drain, daemon=True)
        t.start()
        for line in proc.stdout:  # type: ignore[union-attr]
            if line.startswith("out_time_us=") and on_progress:
                try:
                    done = int(line.split("=", 1)[1]) / 1e6
                    on_progress(min(0.999, max(0.0, done / target_duration)))
                except ValueError:
                    pass
        proc.wait()
        t.join(timeout=5)
        if proc.returncode != 0:
            raise FFmpegError("".join(stderr_tail)[-2000:])

    files = sorted(out_dir.glob("clip_*.mp4"))
    return files


def make_thumbnail(clip: Path, out: Path, at_s: float = 1.0) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at_s:.2f}", "-i", str(clip), "-frames:v", "1",
          "-vf", "scale=-2:480", "-q:v", "4", str(out)], 120)


# ---------------------------------------------------------------- contrôle qualité

@dataclass
class ClipProbe:
    frames: int
    video_s: float
    audio_s: float | None
    decode_errors: str = ""


def probe_clip(path: Path, decode: bool = True) -> ClipProbe:
    res = _run(["ffprobe", "-v", "error", "-count_packets", "-show_entries",
                "stream=codec_type,nb_read_packets,duration", "-of", "json", str(path)], 300)
    streams = json.loads(res.stdout)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    errors = ""
    if decode:
        dec = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-f", "null", "-"],
                             capture_output=True, text=True, timeout=1800)
        errors = (dec.stderr.strip() or ("" if dec.returncode == 0 else "décodage impossible"))[:500]
    return ClipProbe(
        frames=int(v["nb_read_packets"]),
        video_s=float(v.get("duration") or 0),
        audio_s=float(a["duration"]) if a and a.get("duration") else None,
        decode_errors=errors,
    )


@dataclass
class QCReport:
    passed: bool = True
    checks: list[dict] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str) -> None:
        self.checks.append({"name": name, "ok": ok, "detail": detail})
        self.passed = self.passed and ok

    def to_json(self) -> dict:
        return {"passed": self.passed, "checks": self.checks}


def quality_check(
    files: list[Path],
    segments: list[Segment],
    total_frames: int,
    fps: Fraction,
    max_clip_s: float,
    has_audio: bool,
    probes: list[ClipProbe],
) -> QCReport:
    r = QCReport()
    r.add("Nombre de clips", len(files) == len(segments),
          f"{len(files)} fichiers créés pour {len(segments)} prévus")

    expected_names = [f"clip_{i:03d}.mp4" for i in range(1, len(segments) + 1)]
    r.add("Ordre chronologique", [f.name for f in files] == expected_names,
          "les fichiers sont numérotés dans l'ordre 001, 002, 003…")

    frame_s = float(1 / fps)

    def tc(frame: int) -> str:
        cs = round(frame * frame_s * 100)  # arrondi une seule fois (jamais « 09:60.00 »)
        h, m, sec = cs // 360000, cs % 360000 // 6000, cs % 6000 / 100
        return f"{h}:{m:02d}:{sec:05.2f}" if h else f"{m:02d}:{sec:05.2f}"

    # Position RÉELLE de chaque clip, reconstruite à partir du nombre d'images mesuré dans chaque fichier
    starts = [s.start_frame for s in segments]
    real_ends = [s.start_frame + p.frames for s, p in zip(segments, probes)]

    r.add("Le premier clip commence à 00:00", bool(segments) and segments[0].start_frame == 0,
          f"CLIP 1 commence à {tc(segments[0].start_frame) if segments else '?'}")

    joints = list(zip(real_ends[:-1], starts[1:]))
    gaps = [i + 2 for i, (end, nxt) in enumerate(joints) if nxt > end]
    overlaps = [i + 2 for i, (end, nxt) in enumerate(joints) if nxt < end]
    r.add("Chaque clip commence exactement à la fin du précédent", not gaps and not overlaps,
          f"{len(joints)} raccords vérifiés à l'image près" if not (gaps or overlaps)
          else f"raccords incorrects aux clips {sorted(gaps + overlaps)[:10]}")
    r.add("Aucun trou temporel", not gaps,
          "aucune image de la vidéo n'est oubliée" if not gaps else f"trous avant les clips {gaps[:10]}")
    r.add("Aucun chevauchement", not overlaps,
          "aucune image n'est répétée dans deux clips" if not overlaps else f"chevauchements aux clips {overlaps[:10]}")

    last_end = real_ends[-1] if real_ends else 0
    r.add("Le dernier clip termine à la fin de la vidéo", bool(probes) and last_end == total_frames
          and probes[-1].frames > 0,
          f"dernier clip : {tc(starts[-1] if starts else 0)} → {tc(last_end)} ; fin de la vidéo : {tc(total_frames)}")

    actual_total = sum(p.frames for p in probes)
    r.add("La durée totale des clips couvre toute la vidéo", actual_total == total_frames,
          f"{tc(actual_total)} de clips pour {tc(total_frames)} de vidéo "
          f"({actual_total} / {total_frames} images, 100 %)" if actual_total == total_frames
          else f"{actual_total} images dans les clips / {total_frames} dans la vidéo")

    mismatched = [s.index for s, p in zip(segments, probes) if p.frames != s.frames]
    r.add("Chaque clip correspond au plan de découpage", not mismatched and len(probes) == len(segments),
          "chaque clip contient exactement les images prévues" if not mismatched
          else f"clips différents du plan : {mismatched[:10]}")

    too_long = [s.index for s, p in zip(segments, probes) if p.frames * frame_s > max_clip_s + 1e-6]
    r.add("Durée maximale respectée", not too_long,
          f"aucun clip ne dépasse {max_clip_s:g} s" if not too_long else f"clips trop longs : {too_long}")

    unreadable = [i + 1 for i, p in enumerate(probes) if p.decode_errors]
    r.add("Clips lisibles", not unreadable,
          "tous les clips ont été décodés entièrement sans erreur" if not unreadable
          else f"erreurs de lecture dans les clips : {unreadable}")

    if has_audio:
        drift = [i + 1 for i, p in enumerate(probes) if p.audio_s is None or abs(p.audio_s - p.frames * frame_s) > 0.15]
        r.add("Son présent et synchronisé", not drift,
              "son présent dans chaque clip, écart < 0,15 s" if not drift else f"problème de son : {drift}")
    return r
