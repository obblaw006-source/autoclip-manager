"""Traitement d'un projet : analyse → plan → rendu → contrôle qualité → clips en base.

Modes :
- smart    : découpage intelligent, clips entre min_seconds et clip_seconds, coupés
             sur les silences et changements de scène. Option clip_count : ne garder
             que les N passages les plus intéressants (toujours dans l'ordre chronologique).
- exact    : durée fixe, le dernier clip est plus court.
- balanced : durées réparties également.

Reprise après interruption : si le worker s'arrête (redémarrage du PC, panne), la tâche
est redonnée automatiquement au prochain démarrage et le dossier est retraité depuis le
début (les fichiers partiels sont effacés). Le planificateur relance aussi les dossiers
restés bloqués « en cours ».
"""
import shutil
import time

from sqlalchemy import delete

from app import storage
from app.db import Clip, Folder, SessionLocal
from app.video import ffmpeg as ff
from app.video.analysis import analyze
from app.video.plan import frames_to_ms, plan_segments, total_frames_for
from app.video.smart import plan_smart, select_best

DEFAULT_SETTINGS = {
    "mode": "smart",
    "clip_seconds": 90,
    "min_seconds": 74,
    "clip_count": None,
    "format": "9:16",
    "fit": "blur",
    "resolution": None,
    "watermark_text": "",
    "watermark_image": False,
    "watermark_position": "bottom-right",
    "watermark_opacity": 0.7,
    "name_pattern": "CLIP {n}",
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
        if f:
            for k, v in values.items():
                setattr(f, k, v)


class _Progress:
    """Envoie la progression en base au plus toutes les 1,5 s, sur une plage [lo, hi]."""

    def __init__(self, folder_id: int):
        self.folder_id, self.last = folder_id, 0.0

    def range(self, lo: float, hi: float):
        def report(p: float) -> None:
            if time.monotonic() - self.last > 1.5:
                self.last = time.monotonic()
                _set(self.folder_id, progress=round(lo + (hi - lo) * min(1.0, max(0.0, p)), 4))
        return report


def process_folder(folder_id: int) -> None:
    with SessionLocal() as db:
        folder = db.get(Folder, folder_id)
        if not folder or not folder.source_path:
            return
        settings = {**DEFAULT_SETTINGS, **(folder.settings or {})}
        source = storage.absolute(folder.source_path)
        project_name = folder.name

    _set(folder_id, status="processing", progress=0.0, error=None, qc_report=None)
    work_dir = storage.folder_dir(folder_id) / "render_tmp"
    progress = _Progress(folder_id)
    try:
        info = ff.probe(source)
        total = total_frames_for(info.duration_s, info.fps)
        max_s = float(settings["clip_seconds"])
        smart = settings["mode"] == "smart"
        warnings: list[str] = []
        analysis_info: dict = {}
        interest: list[float] = []

        if smart:
            min_s = float(settings["min_seconds"])
            a = analyze(source, info.duration_s, info.has_audio, progress.range(0.0, 0.2))
            sp = plan_smart(a, total, info.fps, min_s, max_s)
            segments, interest = sp.segments, sp.interest
            if sp.min_relaxed:
                warnings.append(f"La vidéo est trop courte pour que tous les clips durent au moins {min_s:g} s : "
                                "les durées ont été réparties au mieux, sans jamais dépasser le maximum.")
            counts: dict[str, int] = {}
            for q in sp.cut_quality:
                counts[q] = counts.get(q, 0) + 1
            analysis_info = {**a.to_json(), "cuts": counts}
            if counts.get("parole"):
                warnings.append(f"{counts['parole']} coupure(s) n'ont pas trouvé de pause dans la plage autorisée "
                                "et tombent pendant la parole.")
            render_range = (0.2, 0.85)
        else:
            min_s = 0.0
            segments = plan_segments(total, info.fps, max_s, settings["mode"])
            render_range = (0.0, 0.85)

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
        files = ff.render_segments(source, info, segments, total, work_dir, opts, progress.range(*render_range))

        # Contrôle qualité sur l'ENSEMBLE du découpage (avant toute sélection) : 85 → 100 %
        probes = []
        qc_progress = progress.range(0.85, 1.0)
        for i, f in enumerate(files):
            probes.append(ff.probe_clip(f))
            qc_progress((i + 1) / max(1, len(files)))
        report = ff.quality_check(files, segments, total, info.fps, max_s, info.has_audio, probes)
        if smart and len(segments) > 1:
            frame_s = float(1 / info.fps)
            short = [s.index for s, p in zip(segments, probes) if p.frames * frame_s < min_s - 1e-6]
            ok = not short or bool(warnings and "trop courte" in warnings[0])
            report.add("Durée minimale respectée", ok,
                       f"tous les clips durent au moins {min_s:g} s" if not short
                       else f"clips plus courts (vidéo trop courte) : {short}")

        if not report.passed:
            shutil.rmtree(work_dir, ignore_errors=True)
            _set(folder_id, status="qc_failed", qc_report=report.to_json(), progress=1.0,
                 error="Le contrôle qualité a échoué : aucun clip n'a été enregistré.")
            return

        # Sélection des meilleurs passages (facultatif)
        count = settings.get("clip_count")
        if smart and count and count < len(segments):
            keep = select_best(sp, int(count))
            report.add("Sélection des meilleurs passages", True,
                       f"{len(keep)} passages gardés sur {len(segments)} (classés par intérêt : volume, parole, "
                       "rythme), remis dans l'ordre chronologique")
        else:
            keep = list(segments)

        # Renomme les fichiers gardés en clip_001, clip_002… et supprime les autres
        keep_idx = {s.index for s in keep}
        for s, f in zip(segments, files):
            if s.index not in keep_idx:
                f.unlink()
        staged = []
        for n, s in enumerate(keep, start=1):
            src = work_dir / f"clip_{s.index:03d}.mp4"
            dst = work_dir / f"final_{n:03d}.mp4"
            src.rename(dst)
            staged.append((n, s, dst))

        clips_dir, thumbs_dir = storage.clips_dir(folder_id), storage.thumbs_dir(folder_id)
        shutil.rmtree(clips_dir, ignore_errors=True)
        shutil.rmtree(thumbs_dir, ignore_errors=True)
        clips_dir.mkdir(parents=True)
        probe_by_index = {s.index: p for s, p in zip(segments, probes)}
        interest_by_index = {s.index: v for s, v in zip(segments, interest)} if interest else {}

        w, h = ff.output_size(info, opts.fmt, opts.resolution)
        with SessionLocal.begin() as db:
            db.execute(delete(Clip).where(Clip.folder_id == folder_id))
            for n, seg, staged_file in staged:
                path = clips_dir / f"clip_{n:03d}.mp4"
                staged_file.rename(path)
                thumb = thumbs_dir / f"clip_{n:03d}.jpg"
                ff.make_thumbnail(path, thumb, at_s=min(1.0, seg.frames / float(info.fps) / 2))
                db.add(Clip(
                    folder_id=folder_id,
                    position=n,
                    name=clip_name(settings["name_pattern"], project_name, n, len(staged)),
                    origin_folder_id=folder_id,
                    origin_index=seg.index,
                    interest=interest_by_index.get(seg.index),
                    start_ms=frames_to_ms(seg.start_frame, info.fps),
                    end_ms=frames_to_ms(seg.end_frame, info.fps),
                    frames=probe_by_index[seg.index].frames,
                    file_path=storage.relative(path),
                    thumb_path=storage.relative(thumb),
                    size_bytes=path.stat().st_size,
                    width=w,
                    height=h,
                ))
            f = db.get(Folder, folder_id)
            qc = report.to_json()
            qc["warnings"] = warnings
            qc["analysis"] = analysis_info
            f.status, f.progress, f.qc_report, f.source_meta = "ready", 1.0, qc, info.to_json()
    except Exception as exc:  # toute erreur est affichée dans l'interface
        _set(folder_id, status="error", error=str(exc)[:2000])
        raise
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)  # nettoyage des fichiers temporaires
