"""Search repeated angular codes. Shortlist geometries, then use the diffractive model."""

from dataclasses import asdict, dataclass, replace
from math import cos, log, radians

import numpy as np
from scipy.spatial.distance import pdist
from scipy.special import ndtr

from .capacity import capacity, hard_conflicts
from .encode import Mask, encode, quality, report, train_rows
from .optics import Mount, Plate, kernels, pad_counts, wrapped
from .solar import mean_mount


@dataclass
class Design:
    job: object
    plate: Plate
    mask: Mask
    H: np.ndarray
    train: np.ndarray
    stats: dict


class Incompatible(ValueError):
    def __init__(self, message, failures=None):
        super().__init__(message)
        self.failures = failures or []


def preflight(job):
    s = job.search
    half = s.hold_seconds
    samples = [job.sample(t) for t in ((-half, 0, half) if half else (0,))]
    for v, r in samples:
        if np.min(v[:, 2]) < np.sin(radians(s.min_elevation_deg)):
            raise Incompatible("A requested hold extends into low or absent Sun")
    # Relative dates and coordinates alone are never a valid address.
    conflicts = hard_conflicts(job.vectors, job.radii, job.y, s.error)
    if conflicts:
        f = conflicts[0]
        raise Incompatible(
            f"Angular collision between {job.events[f['i']].tag} and "
            f"{job.events[f['j']].tag}. Separation {f['angle_deg']:.4f}°, "
            f"direct-channel error floor {f['error_floor']:.1%} for the "
            "most different pixel in the uniform-disk model. "
            "Use different instants or compatible artwork.",
            conflicts,
        )
    return samples


def _place(q, gap, pitch):
    """Put lattice seams in the largest empty interval, independently by axis."""
    phase = np.sort(q * gap % pitch, axis=0)
    dist = np.diff(phase, axis=0, append=phase[0:1] + pitch)
    i = np.argmax(dist, axis=0)
    center = phase[i, np.arange(2)] + dist.max(axis=0) / 2
    return tuple(wrapped(-center - pitch / 2, pitch).tolist())


def rough(job, samples):
    """Gaussian proxy ranks candidates only. Never used for final light predictions."""
    s = job.search
    tol = job.tol
    normals = s.normals or [(mean_mount(job.vectors).az, mean_mount(job.vectors).el)]
    n = len(job.events)
    # Downweight similar histories while retaining a price for losing independent channels.
    different = pdist(job.y, metric="cityblock") / job.y.shape[1]
    important = np.where(different > 0, 0.55 + 0.45 * np.minimum(1, 8 * different), 0)
    ai, bi = np.triu_indices(n, 1)
    results = []
    for normal in normals:
        for roll in s.rolls:
            mount = Mount(*normal, roll)
            allv = np.concatenate([v for v, _ in samples])
            if np.min(allv @ mount.basis()[2]) < cos(radians(s.max_incidence_deg)):
                continue
            q, mu = mount.project(job.vectors)
            edgeq = mount.project(allv)[0]
            shift = mount.project(samples[-1][0])[0] - mount.project(samples[0][0])[0]
            for pitch in s.pitches:
                tile = pitch / s.cells
                if tile < s.min_feature_mm - 1e-12:
                    continue
                for gap in s.gaps:
                    offset = _place(q, gap, pitch)
                    p = Plate(pitch, s.cells, gap, s.apertures[0], mount, offset)
                    pads = pad_counts(p, edgeq)
                    extent = (np.array(job.size) + 2 * pads) * pitch + 8
                    if np.any(extent > np.asarray(s.max_plate_mm)):
                        continue
                    points = p.phase(q)
                    distance = np.linalg.norm(wrapped(points[ai] - points[bi], pitch), axis=1)
                    miss = (
                        gap**2
                        * (radians(tol.aim_deg) ** 2 + (np.deg2rad(job.radii) / 2) ** 2)
                        / mu**4
                    )
                    miss += (
                        tol.register_mm**2
                        + tile**2 / 12
                        + np.sum(q * q, axis=1)
                        * (tol.gap_mm**2 + (gap * radians(tol.roll_deg)) ** 2)
                        + np.sum(shift * shift, axis=1) * gap**2 / 8
                    )
                    for a in s.apertures:
                        if min(a - 2 * tol.aperture_mm, pitch - a) < s.min_feature_mm:
                            continue
                        current = replace(p, aperture=a)
                        sigma = np.sqrt(
                            miss + (a * a / 12) + (0.48 * 0.00055 * gap / (a * mu**3)) ** 2
                        )
                        tail = ndtr(-distance / (sigma[ai] + sigma[bi])) * important
                        worst = float(tail.max(initial=0))
                        crowded = float(tail.sum() * 2 / n)
                        base, veil, gain = job.light.factors(mu.min(), current.fill)
                        cr = 1 + gain / (max(0.1, base + veil * 0.28) + 0.003 * gain)
                        proxy = worst + crowded * 0.65 + 0.0015 * np.sqrt(np.prod(extent)) / 100
                        proxy -= 0.012 * log(float(cr))
                        proxy += 0.006 * (pitch / min(s.pitches) - 1) + 0.006 * gap / max(s.gaps)
                        results.append((float(proxy), current))
    if not results:
        raise Incompatible(
            "No search candidate fits the plate, feature or incidence limits. "
            "Adjust the mount, image size, fabrication limits or schedule."
        )
    results.sort(key=lambda e: e[0])
    return results


def shortlist(candidates, count):
    """Reserve part of the budget for aperture and gap diversity."""
    seen = set()
    chosen = []
    for i, (_, p) in enumerate(candidates):
        key = p.gap, p.aperture
        if key not in seen:
            chosen.append(i)
            seen.add(key)
        if len(chosen) >= max(1, count // 2):
            break
    for i in range(len(candidates)):
        if len(chosen) >= count:
            break
        if i not in chosen:
            chosen.append(i)
    return [candidates[i] for i in sorted(chosen)]


def evaluate(job, plate, samples, precision=2):
    train = train_rows(job, plate, precision, samples=samples)
    mask = encode(job, plate, train)
    q, mu = plate.mount.project(job.vectors)
    diag = []
    H = kernels(plate, q, job.radii, oversample=precision, diagnostics=diag)
    actual = report(job, plate, mask, H, mu)
    robust = report(job, plate, mask, train, mu)
    nom = quality(job, actual)
    risk = quality(job, robust)
    score = 0.0
    for w, record in ((0.35, nom), (0.65, risk)):
        c = record["min_contrast"]
        ratio = min(c, 100) if c is not None else 1.0
        excess = max(0.0, record["worst_class_error"] - job.search.error)
        low = 0.0 if c is None else max(0.0, 1 - c / job.search.contrast)
        score += w * (
            record["worst_class_error"]
            + 0.65 * record["mean_class_error"]
            + 3 * excess
            + low * 0.6
            - 0.031 * log(max(0.01, ratio))
        )
    # Explicit size and alignment allowance. Larger optics can otherwise win by scale alone.
    score += 0.006 * plate.pitch + 0.00055 * plate.gap
    # The direct light term remains meaningful when no on/off pair exists.
    score -= 0.003 * log(max(0.0001, plate.fill))
    return Design(
        job,
        plate,
        mask,
        H,
        train,
        dict(
            score=float(score),
            nominal=nom,
            expected=risk,
            frames=actual,
            training_frames=robust,
            negative_mass=max(diag),
            fill=plate.fill,
            open_fraction=float(mask.raster().mean()),
        ),
    )


def design(job, *, oversample=4, progress=None):
    samples = preflight(job)
    grid = rough(job, samples)
    short = shortlist(grid, job.search.shortlist)
    trials = []
    for rank, (proxy, p) in enumerate(short):
        d = evaluate(job, p, samples)
        row = {
            key: d.stats[key] for key in ("score", "nominal", "expected", "fill", "open_fraction")
        }
        row.update(plate=asdict(p), proxy=proxy)
        trials.append((row, p))
        if progress:
            progress(rank + 1, len(short), row)
    trials.sort(key=lambda item: item[0]["score"])
    # The three finalists get a higher angular cutoff. Recompute both mask and readout.
    finalists = [evaluate(job, p, samples, oversample) for _, p in trials[:3]]
    d = min(finalists, key=lambda x: x.stats["score"])
    d.stats.update(
        candidates=len(grid),
        tested=len(trials),
        shortlist=[x for x, _ in trials],
        refinement=oversample,
        final_scores=[dict(score=x.stats["score"], plate=asdict(x.plate)) for x in finalists],
        capacity=capacity(d.train, job.search.error, job.y),
        nominal_capacity=capacity(d.H, job.search.error, job.y),
    )
    d.stats["meets"] = d.stats["nominal"]["meets"] and d.stats["expected"]["meets"]
    return d
