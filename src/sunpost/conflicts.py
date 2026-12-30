"""Obstructions that have a meaning before choosing the printer or substrate."""

from .daylight import collision
from .envelope import FLOOR
from .placement import available, illumination


def shared_rays(job, frames):
    """Equal directions for overlapping annual windows at the requested times."""
    witnesses = []
    h = job["hold"]
    tracks = job["tracks"]
    for i, f in enumerate(frames):
        a = tracks[f.track]
        if a["date"] != "annual":
            continue
        for j, g in enumerate(frames[:i]):
            b = tracks[g.track]
            if b["date"] != "annual" or abs(f.target - g.target) > 2 * h:
                continue
            if job["share"] and f.word == g.word:
                continue
            t = (f.target + g.target) / 2 - 720
            if abs(t) > 350:
                continue
            ray = collision(b["lat"], a["lat"], t)
            if ray is None or ray["elevation_deg"] < 20:
                continue
            k = next((k for k, (x, y) in enumerate(zip(g.word, f.word)) if x != y), None)
            w = job["size"][0]
            witnesses.append(
                dict(
                    slots=[j + 1, i + 1],
                    solar_minute=t + 720,
                    differing_pixel_xy=None if k is None else [k % w, k // w],
                    contradicts_current_art=k is not None,
                    **ray,
                )
            )
    return witnesses


def lower_bound(job, frames):
    """A packing bound for the ANNUAL, uniform-spherical-disk model.

    For any group inside a 47 degree latitude strip the required center
    spacing exceeds twice the hold plus one minute. Count appointments
    in intervals of requested times. See the proof and scope in planning.md.
    """
    tracks = job["tracks"]
    points = [
        (tracks[f.track]["lat"], f.target, i)
        for i, f in enumerate(frames)
        if tracks[f.track]["date"] == "annual"
    ]
    best = dict(continuous_strict_min=None, grid_min=0, slots=[])
    cutoff = 2 * job["hold"] + 1
    step = job["step"]
    for lo in sorted({v[0] for v in points}):
        # Use a conservative cutoff near exact latitude endpoints.
        group = sorted((t, i) for lat, t, i in points if lo <= lat < lo + 46.999999)
        for a, (s, _) in enumerate(group):
            keys = set()
            ids = []
            for t, j in group[a:]:
                key = frames[j].word if job["share"] else j
                if key in keys:
                    continue
                keys.add(key)
                ids.append(j)
                count = len(ids)
                v = ((count - 1) * cutoff - (t - s)) / 2
                if count < 2 or v < 0:
                    continue
                # If targets have a common step residue, consecutive assigned
                # centers must also be separated by an integer number of steps.
                sep = (
                    (cutoff // step + 1) * step
                    if all((frames[i].target - s) % step == 0 for i in ids)
                    else cutoff + 1
                )
                gap = (count - 1) * sep - (t - s)
                lattice = max(0, (gap + 2 * step - 1) // (2 * step)) * step
                if not best["slots"] or (lattice, v) > (
                    best["grid_min"],
                    best["continuous_strict_min"],
                ):
                    best = dict(
                        continuous_strict_min=v,
                        grid_min=lattice,
                        slots=[k + 1 for k in ids],
                        spacing_strict_min=cutoff,
                        integer_spacing_min=sep,
                        requested_span_min=t - s,
                    )
    return best


def describe(job, frames, result, witnesses):
    profiles = available(job)
    if not profiles:
        return "sheet", "No listed stock fits the width and height, including the 10 mm border."
    ids = result.core
    for f in frames:
        opts = f.options
        if not opts:
            return (
                "time",
                "A frame has no complete, unambiguous window inside the permitted interval.",
            )
        possible = [(p, o) for p in profiles for o in opts if o.bundle.cosine >= p.floor]
        if not possible:
            return "elevation", "The listed stock needs higher Sun throughout a requested window."
        if all(o.bundle.cosine < p.threshold(illumination(job)) for p, o in possible):
            return (
                "light",
                "No listed pupil meets this light and contrast budget at the allowed times.",
            )
    if job["guard"]:
        if any(f.sweep.cosine < FLOOR for f in frames):
            return (
                "elevation",
                "The full protected interval could not clear the 20° elevation floor. Try a shorter guard.",
            )
        for i, a in enumerate(job["tracks"]):
            for b in job["tracks"][:i]:
                if a["date"] == b["date"] == "annual" and abs(a["lat"] - b["lat"]) <= 46.999999:
                    return (
                        "common ray",
                        "Year-round protection is impossible for this pair. At every allowed solar hour the two stations can share a direction on different dates.",
                    )
        return (
            "protection",
            "No listed print kept other stations’ frames out of reach for this entire solar interval with the requested light and times.",
        )
    if any(set(v["slots"]) <= set(i + 1 for i in ids) for v in witnesses):
        return (
            "common ray",
            "The original annual windows share a direction. No allowed schedule cleared all the print constraints.",
        )
    return (
        "packing",
        "The time, order, light and footprint constraints cannot all hold in this catalogue.",
    )
