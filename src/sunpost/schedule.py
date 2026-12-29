"""Optional whole-track rescheduling on a finite grid. No implicit clock changes."""

from dataclasses import replace
from datetime import timedelta

import numpy as np

from .design import Incompatible, preflight, rough
from .solar import instant, solar


def move(job, shifts):
    ids = sorted(set(e.track for e in job.events))
    if len(shifts) != len(ids):
        raise ValueError("Supply one shift per track")
    events = []
    for e in job.events:
        when = instant(e.utc) + timedelta(minutes=int(shifts[ids.index(e.track)]))
        events.append(replace(e, utc=when.isoformat(), sun=solar(e.site, when)))
    return replace(job, events=events)


def suggest(job, window, step, *, width=20):
    """Beam search for separable times, then rerank on the actual printable grid."""
    if step < 1 or window < step or width < 1:
        raise ValueError(
            "Use a positive step, a window at least one step long and a positive beam width"
        )
    options = np.arange(-(window // step), window // step + 1) * step
    ids = sorted(set(e.track for e in job.events))
    groups = [np.array([i for i, e in enumerate(job.events) if e.track == index]) for index in ids]
    candidates = []
    for i, g in enumerate(groups):
        feasible = []
        for offset in options:
            samples = []
            for ix in g:
                e = job.events[ix]
                t = instant(e.utc) + timedelta(minutes=int(offset))
                samples.append(solar(e.site, t))
            if min(s.el for s in samples) >= job.search.min_elevation_deg:
                feasible.append((int(offset), np.array([s.vector for s in samples])))
        candidates.append(feasible)
    # Maintain angular separation primarily across tracks with different targets.
    beam = [(0, [], np.empty((0, 3)), 180.0)]
    indices = []
    for group, positions in zip(groups, candidates):
        next_items = []
        for _, prior, vectors, minimum in beam:
            for offset, v in positions:
                current = minimum
                for h, i in enumerate(group):
                    if indices:
                        take = (job.y[indices] != job.y[i]).any(1)
                        if take.any():
                            closest = (vectors[take] @ v[h]).max()
                            current = min(
                                current, float(np.rad2deg(np.arccos(np.clip(closest, -1, 1))))
                            )
                shifts = prior + [offset]
                score = min(4.0, current) - 0.0025 * sum(abs(x) for x in shifts)
                next_items.append((score, shifts, np.vstack((vectors, v)), current))
        indices.extend(group)
        next_items.sort(key=lambda e: (-e[0], sum(map(abs, e[1])), e[1]))
        beam = next_items[:width]
    ranked = []
    for _, shifts, _, separation in beam:
        alternative = move(job, shifts)
        try:
            shortlist = rough(alternative, preflight(alternative))
        except Incompatible:
            continue
        score = shortlist[0][0] + 0.0003 * sum(map(abs, shifts))
        ranked.append((score, shifts, alternative))
    if not ranked:
        raise Incompatible(
            "No feasible shift in the explored beam. Widen the search, or change the dates"
        )
    ranked.sort(key=lambda x: x[:2])
    _, shifts, alternative = ranked[0]
    return alternative, shifts
