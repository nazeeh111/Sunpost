"""Check and improve playback *between* dated frames at one fixed geometry."""

from dataclasses import replace

import numpy as np

from .capacity import capacity, disjoint_decoders
from .design import Design, Incompatible, preflight
from .encode import encode, quality, readback, report, train_rows
from .optics import kernels, pad_counts, vignette
from .solar import instant, solar


def schedule(job, segments):
    if type(segments) is not int or segments < 2:
        raise ValueError("Use two or more segments between each pair of frames")
    points = []
    adjacent = []
    for i, e in enumerate(job.events[:-1]):
        other = job.events[i + 1]
        if e.track != other.track:
            continue
        t0, t1 = instant(e.utc), instant(other.utc)
        if other.site != e.site or t1 <= t0:
            raise ValueError("Each reel needs one site and increasing times")
        for u in range(segments + 1):
            x = u / segments
            points.append(solar(e.site, t0 + (t1 - t0) * x))
            adjacent.append([i, i + 1, x])
    if not points:
        raise ValueError("Playback needs at least one track with consecutive frames")
    return points, np.array(adjacent)


def field(job, plate, vectors):
    if min(np.asarray(vectors)[:, 2]) < np.sin(np.deg2rad(job.search.min_elevation_deg)):
        raise ValueError("The sampled path leaves the supported daylight range")
    q, mu = plate.mount.project(vectors)
    if min(mu) < np.cos(np.deg2rad(job.search.max_incidence_deg)):
        raise ValueError("The sampled path exceeds the plate incidence limit")
    pads = pad_counts(plate, plate.mount.project(job.vectors)[0])
    if vignette(plate, q, pads).any():
        raise ValueError("The sampled path exceeds the front film coverage")
    return q, mu


def trajectory(d, sample_count=16, *, oversample=3):
    points, t = schedule(d.job, sample_count)
    q, mu = field(d.job, d.plate, [x.vector for x in points])
    K = kernels(d.plate, q, [x.radius for x in points], oversample=oversample)
    return t, mu, K


def assess(d, steps, *, details=True):
    """Project each sample onto the line segment joining its two target frames.

    Bright loss is an average only over pixels lit in both neighbors. Dark leak
    likewise uses only shared zeros. The maximum is over samples with a defined
    class. Repeated identical frames have no fitted fade progression.
    """
    p, j, m = d.plate, d.job, d.mask
    t, mu, K = steps
    A = j.y[t[:, 0].astype(int)]
    B = j.y[t[:, 1].astype(int)]
    T, _ = readback(K, m, p, j.light, mu)
    T = T.reshape(A.shape)
    static = A == B
    on = static & (A == 1)
    off = static & (A == 0)
    v = B - A
    denom = np.sum(v * v, axis=1)
    frac = np.clip(
        np.divide(((T - A) * v).sum(1), denom, out=np.zeros(len(T)), where=denom > 0), 0, 1
    )
    mae = abs(T - (A + v * frac[:, None])).mean(1)
    stable = (abs(T - A) * static).sum(1) / np.maximum(1, static.sum(1))
    loss = ((1 - T) * on).sum(1) / np.maximum(1, on.sum(1))
    leak = (T * off).sum(1) / np.maximum(1, off.sum(1))
    reverse = max([0.0] + [float(-np.diff(frac[t[:, 0] == i]).min()) for i in np.unique(t[:, 0])])
    result = dict(
        samples=len(t),
        mean_fade_residual=float(mae.mean()),
        max_fade_residual=float(mae.max()),
        mean_stable_mae=stable.mean(),
        worst_stable_mae=stable.max(),
        largest_common_on_loss=max(0.0, loss.max()) if on.any() else None,
        largest_common_off_leak=leak.max() if off.any() else None,
        greatest_fade_reversal=reverse,
    )
    if details:
        result.update(
            first_event=t[:, 0].astype(int) + 1,
            phase=t[:, 2],
            fade=frac,
            stable_error=stable,
            common_on_loss=loss,
            common_off_leak=leak,
            common_white=on.sum(1),
            common_black=off.sum(1),
        )
    return result


def alternatives(d, seconds, segments=16):
    """Compute real masks at the saved refinement. Yields one design at a time."""
    if "assignment" in d.stats:
        raise ValueError(
            "A window scan would replace the exclusive assignment. Use a normal parent"
        )
    if "cloud" in d.stats:
        raise ValueError("Smooth the parent directional film, then add the overcast picture")
    steps = trajectory(d, segments)
    p, j = d.plate, d.job
    mu = p.mount.project(j.vectors)[1]
    for half in sorted(set([j.search.hold_seconds, *seconds])):
        trial = replace(j, search=replace(j.search, hold_seconds=half))
        try:
            samples = preflight(trial)
            for v, _ in samples:
                field(trial, p, v)
        except ValueError as exc:
            yield dict(half_window_s=half, eligible=False, reason=str(exc)), None
            continue
        if half != j.search.hold_seconds:
            H = train_rows(trial, p, d.stats["refinement"], samples=samples)
            m = encode(trial, p, H)
        else:
            H = d.train
            m = d.mask
        frames = report(trial, p, m, d.H, mu)
        training = report(trial, p, m, H, mu)
        nom, expected = quality(trial, frames), quality(trial, training)
        trial_d = Design(
            trial,
            p,
            m,
            d.H,
            H,
            dict(
                nominal=nom,
                expected=expected,
                frames=frames,
                training_frames=training,
                meets=nom["meets"] and expected["meets"],
                refinement=d.stats["refinement"],
                fill=p.fill,
                open_fraction=float(m.raster().mean()),
            ),
        )
        motion = assess(trial_d, steps, details=False)
        peak = max(r["max_error"] for r in frames + training)
        # Keep the path objective separate from the center and contrast constraints.
        score = motion["mean_fade_residual"] + max(
            motion["largest_common_on_loss"] or 0.0,
            motion["largest_common_off_leak"] or 0.0,
            motion["greatest_fade_reversal"],
        )
        keep = trial_d.stats["meets"] and (not j.binary or peak <= j.search.error)
        yield (
            dict(
                half_window_s=half,
                nominal=nom,
                expected=expected,
                max_direct_error=peak,
                min_partition_hit=float(np.diag(disjoint_decoders(H)[0]).min()),
                path=motion,
                score=score,
                eligible=bool(keep),
            ),
            trial_d,
        )


def scan(d, seconds, segments=16):
    return [row for row, _ in alternatives(d, seconds, segments)]


def smooth(d, seconds=None, segments=16):
    """Select a training window under pointwise binary and mean contrast constraints."""
    if seconds is None:
        spans = [
            (instant(b.utc) - instant(a.utc)).total_seconds()
            for a, b in zip(d.job.events, d.job.events[1:])
            if a.track == b.track
        ]
        if not spans:
            raise ValueError("Smooth requires consecutive frames")
        seconds = np.rint(np.linspace(0, min(1800, 0.45 * min(spans)), 10)).astype(int).tolist()
    best = None
    best_score = float("inf")
    rows = []
    for row, candidate in alternatives(d, seconds, segments):
        rows.append(row)
        if row["eligible"] and row["score"] < best_score:
            best, best_score = candidate, row["score"]
    if best is None:
        raise Incompatible("No evaluated window fits the center and contrast limits", rows)
    j = best.job
    best.stats.update(
        capacity=capacity(best.train, j.search.error, j.y),
        nominal_capacity=capacity(best.H, j.search.error, j.y),
        motion=dict(
            segments=segments,
            candidates=rows,
            initial_half_s=d.job.search.hold_seconds,
            selected_half_s=j.search.hold_seconds,
        ),
        negative_mass=d.stats.get("negative_mass"),
        shifts_minutes=d.stats.get("shifts_minutes"),
    )
    return best
