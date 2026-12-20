"""Traitement d'un projet : analyse → plan → rendu → contrôle qualité → clips en base."""
import shutil
import time
from fractions import Fraction
from pathlib import Path

from sqlalchemy import delete, select

from app import storage
from app.db import Clip, Folder, SessionLocal
from app.video import ffmpeg as ff
from app.video.plan import frames_to_ms, plan_segments, total_frames_for

DEFAULT_SETTINGS = {
    "clip_seconds": 90,
    "mode": "exact",              # exact | balanced
    "format": "original",         # original | 9:16 | 1:1
    "fit": "blur",                # crop | blur
    "resolution": None,           # côté court, None = original
    "watermark_text": "",
    "watermark_position": "bottom-right",
    "watermark_opacity": 0.7,
    "name_pattern": "{projet} - Partie {n}",
}


def clip_name(pattern: str, project: str, n: int, total: int) -> str:
    width = max(3, len(str(total)))
    name = (pattern or DEFAULT_SETTINGS["name_pattern"])
    name = name.replace("{nnn}", str(n).zfill(width)).replace("{n}", str(n))
    name = name.replace("{total}", str(total)).replace("{projet}", project)
    return name[:200]


def _set(folder_id: int, **values) -> None:
    with SessionLocal.begin() as db:
        f = db.get(Folder, folder_id)
        for k, v in values.items():
            setattr(f, k, v)


def process_folder(folder_id: int) -> None:
    with SessionLocal() as db:
        folder = db.get(Folder, folder_id)
        if not folder or not folder.source_path:
            return
        settings = {**DEFAULT_SETTINGS, **(folder.settings or {})}
        source = storage.absolute(folder.source_path)
        project_name = folder.name

    _set(folder_id, status="processing", progress=0.0, error=None, qc_report=None)
    try:
        info = ff.probe(source)
        total = total_frames_for(info.duration_s, info.fps)
        clip_s = float(settings["clip_seconds"])
        segments = plan_segments(total, info.fps, clip_s, settings["mode"])

        wm_image = storage.folder_dir(folder_id) / "watermark.png"
        opts = ff.RenderOptions(
            fmt=settings["format"],
            fit=settings["fit"],
            resolution=settings["resolution"],
            watermark_text=settings["watermark_text"] or "",
            watermark_image=wm_image if settings.get("watermark_image") and wm_image.exists() else None,
            watermark_position=settings["watermark_position"],
            watermark_opacity=float(settings["watermark_opacity"]),
        )

        last = [0.0]

        def progress(p: float) -> None:  # 0 → 85 % pendant l'encodage
            if time.monotonic() - last[0] > 1.5:
                last[0] = time.monotonic()
                _set(folder_id, progress=round(p * 0.85, 4))

        work_dir = storage.folder_dir(folder_id) / "render_tmp"
        files = ff.render_segments(source, info, segments, total, work_dir, opts, progress)

        # Contrôle qualité : 85 → 100 %
        probes = []
        for i, f in enumerate(files):
            probes.append(ff.probe_clip(f))
            _set(folder_id, progress=round(0.85 + 0.15 * (i + 1) / max(1, len(files)), 4))
        report = ff.quality_check(files, segments, total, info.fps, clip_s, info.has_audio, probes)

        if not report.passed:
            shutil.rmtree(work_dir, ignore_errors=True)
            _set(folder_id, status="qc_failed", qc_report=report.to_json(), progress=1.0,
                 error="Le contrôle qualité a échoué : aucun clip n'a été enregistré.")
            return

        # Remplace les anciens clips par les nouveaux
        clips_dir, thumbs_dir = storage.clips_dir(folder_id), storage.thumbs_dir(folder_id)
        shutil.rmtree(clips_dir, ignore_errors=True)
        shutil.rmtree(thumbs_dir, ignore_errors=True)
        work_dir.rename(clips_dir)

        w, h = ff.output_size(info, opts.fmt, opts.resolution)
        with SessionLocal.begin() as db:
            db.execute(delete(Clip).where(Clip.folder_id == folder_id))
            for seg, probe in zip(segments, probes):
                path = clips_dir / f"clip_{seg.index:03d}.mp4"
                thumb = thumbs_dir / f"clip_{seg.index:03d}.jpg"
                ff.make_thumbnail(path, thumb, at_s=min(1.0, seg.frames / float(info.fps) / 2))
                db.add(Clip(
                    folder_id=folder_id,
                    position=seg.index,
                    name=clip_name(settings["name_pattern"], project_name, seg.index, len(segments)),
                    origin_folder_id=folder_id,
                    origin_index=seg.index,
                    start_ms=frames_to_ms(seg.start_frame, info.fps),
                    end_ms=frames_to_ms(seg.end_frame, info.fps),
                    frames=probe.frames,
                    file_path=storage.relative(path),
                    thumb_path=storage.relative(thumb),
                    size_bytes=path.stat().st_size,
                    width=w,
                    height=h,
                ))
            f = db.get(Folder, folder_id)
            f.status, f.progress, f.qc_report, f.source_meta = "ready", 1.0, report.to_json(), info.to_json()
    except Exception as exc:  # toute erreur est affichée dans l'interface
        _set(folder_id, status="error", error=str(exc)[:2000])
        raise
