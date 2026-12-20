"""Plan de découpage : couvre 100 % de la vidéo, dans l'ordre, sans doublon.

On travaille en NOMBRES D'IMAGES entiers (pas en secondes à virgule), ce qui
supprime toute erreur d'arrondi :
- chaque image de la vidéo appartient à exactement un clip ;
- le clip k commence exactement là où le clip k-1 se termine ;
- aucun clip ne dépasse la durée maximale choisie.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor

MAX_CLIP_SECONDS = 90
MIN_CLIP_SECONDS = 1


@dataclass(frozen=True)
class Segment:
    index: int        # 1, 2, 3...
    start_frame: int  # inclus
    end_frame: int    # exclu

    @property
    def frames(self) -> int:
        return self.end_frame - self.start_frame


def total_frames_for(duration_s: float, fps: Fraction) -> int:
    """Nombre d'images d'une vidéo convertie à cadence constante."""
    return max(1, round(Fraction(duration_s).limit_denominator(10**6) * fps))


def plan_segments(total_frames: int, fps: Fraction, clip_seconds: float, mode: str = "exact") -> list[Segment]:
    """Découpe [0, total_frames) en segments consécutifs.

    mode "exact"    : tous les clips font la durée choisie, le dernier est plus court.
    mode "balanced" : même nombre de clips, mais durées réparties également
                      (évite un dernier clip de 2 secondes).
    """
    if total_frames < 1:
        raise ValueError("La vidéo ne contient aucune image.")
    if not (MIN_CLIP_SECONDS <= clip_seconds <= MAX_CLIP_SECONDS):
        raise ValueError(f"La durée des clips doit être entre {MIN_CLIP_SECONDS} et {MAX_CLIP_SECONDS} secondes.")
    if mode not in ("exact", "balanced"):
        raise ValueError("Mode inconnu.")

    # Nombre d'images max par clip, arrondi VERS LE BAS : jamais plus que la durée choisie.
    max_frames = floor(Fraction(clip_seconds).limit_denominator(1000) * fps)
    if max_frames < 1:
        raise ValueError("Durée de clip trop courte pour cette cadence d'images.")

    count = ceil(total_frames / max_frames)

    if mode == "exact":
        bounds = [min(k * max_frames, total_frames) for k in range(count + 1)]
    else:
        # Répartition égale en entiers : écart max d'une image entre deux clips.
        bounds = [(k * total_frames) // count for k in range(count + 1)]

    segments = [Segment(i + 1, bounds[i], bounds[i + 1]) for i in range(count)]
    verify_plan(segments, total_frames, max_frames)
    return segments


def verify_plan(segments: list[Segment], total_frames: int, max_frames: int) -> None:
    """Vérification mathématique du plan (lève une erreur si une règle est violée)."""
    assert segments, "aucun segment"
    assert segments[0].start_frame == 0, "le premier clip ne commence pas au début"
    assert segments[-1].end_frame == total_frames, "le dernier clip ne va pas jusqu'à la fin"
    for prev, cur in zip(segments, segments[1:]):
        assert cur.start_frame == prev.end_frame, f"trou ou chevauchement entre {prev.index} et {cur.index}"
        assert cur.index == prev.index + 1, "ordre incorrect"
    for s in segments:
        assert 0 < s.frames <= max_frames, f"clip {s.index} : durée invalide ({s.frames} images)"
    assert sum(s.frames for s in segments) == total_frames, "le total ne correspond pas"


def split_times(segments: list[Segment], fps: Fraction) -> list[float]:
    """Instants (en secondes) où FFmpeg doit couper.

    On vise le MILIEU entre deux images (début de l'image - ½ image) : FFmpeg coupe
    sur la première image dont l'horodatage est >= à cet instant, donc exactement
    sur l'image prévue, sans ambiguïté d'arrondi.
    """
    return [float((Fraction(s.start_frame) - Fraction(1, 2)) / fps) for s in segments[1:]]


def frames_to_ms(frames: int, fps: Fraction) -> int:
    return round(Fraction(frames) * 1000 / fps)
