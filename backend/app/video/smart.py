"""Découpage intelligent : clips de durée [min, max] coupés aux meilleurs endroits.

1. Chaque instant possible de coupure reçoit une note :
   - au milieu d'un silence (pause entre deux phrases) : très bonne note ;
   - sur un changement de scène : bonne note (meilleure encore s'il y a aussi un silence) ;
   - ailleurs, pendant que quelqu'un parle : mauvaise note (couperait une phrase).
2. Un calcul (programmation dynamique) choisit la suite de coupures qui donne la
   meilleure note totale tout en respectant min ≤ durée ≤ max pour CHAQUE clip,
   et en couvrant 100 % de la vidéo.
3. Facultatif : on note l'intérêt de chaque clip (volume, parole, rythme des
   scènes) pour ne garder que les N meilleurs, dans l'ordre chronologique.

Tout est calculé en nombre d'images entiers, comme le découpage classique.
"""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from statistics import mean, pstdev

from app.video.analysis import Analysis
from app.video.plan import Segment, verify_plan

GRID_S = 0.5           # coupure possible au moins toutes les 0,5 s
SCORE_SPEECH = -3.0    # couper en pleine parole
SCORE_PLAIN = 0.0      # couper ailleurs (pas de son / musique continue)


@dataclass
class SmartPlan:
    segments: list[Segment]
    cut_quality: list[str]       # pour chaque coupure : "silence", "scène", "silence+scène", "parole"
    min_relaxed: bool            # True si la vidéo est trop courte pour respecter le minimum partout
    interest: list[float]        # note d'intérêt de chaque segment (0..100)


def _cut_candidates(a: Analysis, fps: Fraction, total_frames: int) -> dict[int, tuple[float, str]]:
    """Image de coupure → (note, raison)."""
    cands: dict[int, tuple[float, str]] = {}

    def put(frame: int, score: float, why: str):
        if 0 < frame < total_frames and (frame not in cands or cands[frame][0] < score):
            cands[frame] = (score, why)

    has_speech_info = bool(a.loudness_db) or bool(a.silences)
    sil = sorted(a.silences)
    sil_starts = [s for s, _ in sil]

    def in_silence(t: float) -> bool:
        i = bisect_right(sil_starts, t) - 1
        return i >= 0 and sil[i][0] <= t <= sil[i][1]

    # Grille régulière : garantit qu'une solution existe toujours
    step = max(1, round(GRID_S * fps))
    for f in range(step, total_frames, step):
        t = float(f / fps)
        if has_speech_info and not in_silence(t):
            put(f, SCORE_SPEECH, "parole")
        else:
            put(f, SCORE_PLAIN, "régulier")

    for s, e in sil:
        mid = (s + e) / 2
        put(round(mid * float(fps)), 3.0 + min(e - s, 2.0), "silence")
    for t, strength in a.scenes:
        f = round(t * float(fps))
        if in_silence(t):
            put(f, 6.0 + strength, "silence+scène")
        else:
            put(f, 1.5 + strength, "scène")
    return cands


def _interest(a: Analysis, segs: list[Segment], fps: Fraction) -> list[float]:
    """Note d'intérêt 0..100 : volume moyen, part de parole, rythme des scènes."""
    if not segs:
        return []

    def stats(s: Segment) -> tuple[float, float, float]:
        t0, t1 = float(s.start_frame / fps), float(s.end_frame / fps)
        secs = a.loudness_db[int(t0):max(int(t0) + 1, int(t1))]
        loud = mean(secs) if secs else -90.0
        silent = sum(max(0.0, min(e, t1) - max(b, t0)) for b, e in a.silences)
        speech = 1 - silent / max(t1 - t0, 0.001)
        scenes = sum(1 for t, _ in a.scenes if t0 <= t < t1) / max((t1 - t0) / 60, 0.01)
        return loud, speech, scenes

    raw = [stats(s) for s in segs]

    def z(values: list[float]) -> list[float]:
        m, sd = mean(values), pstdev(values)
        return [(v - m) / sd if sd > 1e-9 else 0.0 for v in values]

    zl, zs, zc = (z([r[i] for r in raw]) for i in range(3))
    combined = [0.5 * l + 0.3 * s + 0.2 * min(c, 2.0) for l, s, c in zip(zl, zs, zc)]
    lo, hi = min(combined), max(combined)
    return [round(50.0 if hi - lo < 1e-9 else 100 * (c - lo) / (hi - lo), 1) for c in combined]


def plan_smart(a: Analysis, total_frames: int, fps: Fraction, min_s: float, max_s: float) -> SmartPlan:
    if not (1 <= min_s <= max_s <= 90):
        raise ValueError("Durées invalides : il faut 1 ≤ minimum ≤ maximum ≤ 90 secondes.")
    lo = ceil(Fraction(min_s).limit_denominator(1000) * fps)
    hi = floor(Fraction(max_s).limit_denominator(1000) * fps)

    if total_frames <= hi:  # tient en un seul clip
        segs = [Segment(1, 0, total_frames)]
        return SmartPlan(segs, [], total_frames < lo, _interest(a, segs, fps))

    cands = _cut_candidates(a, fps, total_frames)
    positions = [0] + sorted(cands) + [total_frames]
    score = {0: 0.0, total_frames: 0.0, **{f: s for f, (s, _) in cands.items()}}

    def solve(min_frames: int) -> list[int] | None:
        best: dict[int, float] = {0: 0.0}
        prev: dict[int, int] = {}
        reachable = [0]  # positions atteintes, triées
        for p in positions[1:]:
            i0 = bisect_left(reachable, p - hi)
            i1 = bisect_right(reachable, p - min_frames)
            if i0 >= i1:
                continue
            # meilleur prédécesseur ; à égalité, préfère des clips proches de la durée max (moins de clips)
            j = max(reachable[i0:i1], key=lambda q: (best[q], -q))
            best[p] = best[j] + score[p]
            prev[p] = j
            reachable.append(p)
        if total_frames not in best:
            return None
        path, p = [total_frames], total_frames
        while p:
            p = prev[p]
            path.append(p)
        return path[::-1]

    path = solve(lo)
    relaxed = False
    if path is None:
        # Vidéo trop courte pour respecter le minimum partout (ex. 2 min : 1 clip serait trop long,
        # 2 clips trop courts) → on garde le maximum et on accepte des clips plus courts.
        relaxed = True
        n = ceil(total_frames / hi)
        path = solve(max(1, floor(total_frames / n) - round(GRID_S * fps) * 2)) or \
            [(k * total_frames) // n for k in range(n + 1)]

    segs = [Segment(i + 1, path[i], path[i + 1]) for i in range(len(path) - 1)]
    verify_plan(segs, total_frames, hi)
    quality = [cands[p][1] if p in cands else "régulier" for p in path[1:-1]]
    return SmartPlan(segs, quality, relaxed, _interest(a, segs, fps))


def select_best(plan: SmartPlan, count: int) -> list[Segment]:
    """Les `count` segments les plus intéressants, remis dans l'ordre chronologique."""
    if count >= len(plan.segments):
        return list(plan.segments)
    ranked = sorted(range(len(plan.segments)), key=lambda i: (-plan.interest[i], i))[:count]
    return [plan.segments[i] for i in sorted(ranked)]
