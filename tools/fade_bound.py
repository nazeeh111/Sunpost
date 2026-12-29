"""Bound every binary movie between appointments on a paired film.

For a fixed pair of frames name their positive tile regions A and B. Let a(t)
and b(t) be the direct power fractions on these regions. This file computes
piecewise linear *lower* bounds for a, b and a+b by summing a selected set
of harmonics, bounding every omitted coefficient and allowing for all
intermediate times. The bounds hold for a specified family of smooth paths
through computed knots. See docs/fades.md for the analytic argument and
the boundary between numerical optics and the Rattle integer comparisons.
"""

from __future__ import annotations

import argparse
import json
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy.special import j1

from sunpost.bundle import read, verify
from sunpost.optics import SPECTRUM, pad_counts
from sunpost.project import json_text
from sunpost.solar import instant, solar

TAU = 2 * np.pi
# Limits defining the interpolation family. Radius is in radians.
ACCEL = 1e-7
RADIUS_RATE = 1e-10
UNIT = 10**7


def projected(job, plate, event, divisions):
    """Knot slopes plus conservative path bounds from divided differences."""
    i = event - 1
    if i < 0 or i + 1 >= len(job.events) or type(divisions) is not int or divisions < 2:
        raise ValueError("Select an adjacent pair and at least two divisions")
    a, b = job.events[i : i + 2]
    start, end = instant(a.utc), instant(b.utc)
    duration = (end - start).total_seconds()
    h = duration / divisions
    if a.track != b.track or a.site != b.site or h <= 0 or h * 1e6 != round(h * 1e6):
        raise ValueError("Need two increasing times on one track and equal microsecond steps")
    sky = [
        solar(a.site, start + timedelta(microseconds=round(h * 1e6) * k))
        for k in range(divisions + 1)
    ]
    q, mu = plate.mount.project([s.vector for s in sky])
    r = np.radians([s.radius for s in sky])
    if np.min([s.el for s in sky]) < job.search.min_elevation_deg or min(mu) < np.cos(
        np.deg2rad(job.search.max_incidence_deg)
    ):
        raise ValueError("A knot lies outside the designed range")
    # On a curve of bounded second derivative, speed differs from the
    # interval's mean velocity by at most h*ACCEL/2. Linear interpolation
    # of the vector differs from the curve by at most h**2*ACCEL/8.
    speed = np.linalg.norm(np.diff(q, axis=0), axis=1).max() / h + h * ACCEL / 2
    deviation = h * h * ACCEL / 8
    eta = np.linalg.norm(q, axis=1).max() + deviation
    rlo, rhi = r.min() - h * RADIUS_RATE / 2, r.max() + h * RADIUS_RATE / 2
    if rlo <= 0 or np.max(abs(np.diff(r))) > h * RADIUS_RATE:
        raise ValueError("Angular radius violates the path specification")
    pad = pad_counts(plate, plate.mount.project(job.vectors)[0])
    if np.any(
        abs(plate.gap * q + np.asarray(plate.offset)) + deviation * plate.gap
        > (pad - 0.5) * plate.pitch
    ):
        raise ValueError("Path may leave the finite front array")
    return h, q, r, dict(q_max=eta, speed=speed, r_min=rlo, r_max=rhi)


def grid(p):
    """One representative from every conjugate pair inside the support disk."""
    radius = np.sqrt(2) * p.aperture * p.pitch / (p.gap * min(w for w, v in SPECTRUM if v))
    n = int(np.ceil(radius)) + 1
    if n > 900:
        raise ValueError("The full spectrum exceeds this study's space limit")
    v, u = np.mgrid[0 : n + 1, -n : n + 1]
    keep = ((v > 0) | (u >= 0)) & (u * u + v * v <= n * n)
    u, v = u[keep], v[keep]
    x, y = u / p.pitch, v / p.pitch
    f = np.hypot(x, y)
    tile = np.where(f > 0, 2.0, 1.0) * np.sinc(u / p.cells) * np.sinc(v / p.cells)
    return x, y, f, v % p.cells, u % p.cells, tile


def limits(p, x, y, f, q_max, speed, r_min, r_max, radius_rate=RADIUS_RATE):
    """Bounds for the optical amplitude, amplitude rate and phase curvature."""
    a, g = p.aperture, p.gap
    eta = q_max
    s = np.hypot(1, eta)
    amp_x = 1 / np.maximum(1, np.pi * a * abs(x))
    amp_y = 1 / np.maximum(1, np.pi * a * abs(y))
    # |2J1(t)/t| <= min(1,2/t). Its derivative is -2J2(t)/t and
    # also bounded by the mean |x| of a unit uniform disk, 4/(3 pi).
    disk = 1 / np.maximum(1, np.pi * g * r_min * f)
    disk_rate = (
        np.minimum(disk, 4 / (3 * np.pi))
        * TAU
        * g
        * f
        * (2 * eta * r_max * speed + s * s * radius_rate)
    )
    mean_wave = sum(w * k for w, k in SPECTRUM)
    pupil_rate = mean_wave * (amp_x + amp_y) * 3 * g * eta * s * f * speed / a
    aperture = amp_x * amp_y
    phase = TAU * g * f
    return (
        aperture * disk,
        aperture * disk_rate + pupil_rate * disk,
        (phase * speed) ** 2 + phase * ACCEL,
    )


def knot(p, x, y, f, code, magnitude, curvature, q, r):
    """Power and the amplitude-weighted curvature sum for retained frequencies."""
    proj = x * q[0] + y * q[1]
    z = p.gap * np.sqrt(1 + q @ q)
    bx = z * abs(x + q[0] * proj)
    by = z * abs(y + q[1] * proj)
    a = p.aperture
    pupil = np.zeros_like(f)
    for w, k in SPECTRUM:
        width = np.maximum(0, a - w * bx)
        height = np.maximum(0, a - w * by)
        pupil += k * width * height * np.sinc(width * x) * np.sinc(height * y)
    t = TAU * r * z * np.sqrt(f * f + proj * proj)
    amp = (pupil / (a * a)) * np.divide(2 * j1(t), t, out=np.ones_like(t), where=t != 0)
    center = p.phase(q) - p.feature / 2
    phase = np.exp(-1j * TAU * (x * center[0] + y * center[1]))
    return np.einsum("ij,j->i", code, amp * phase).real, np.einsum(
        "ij,j->i", magnitude, curvature * abs(amp)
    )


def lower_curves(p, groups, geometry, h, slopes, radii, bounds, retain, guard=1e-9, box_mm=0.0):
    """Bound each of A, B, and their union, avoiding subtraction of large tails."""
    x, y, f, v, u, tile = geometry
    sx = np.asarray(groups)
    if (
        sx.shape != (2, p.cells**2)
        or sx.dtype != bool
        or (sx[0] & sx[1]).any()
        or not sx.any(axis=1).all()
        or type(retain) is not int
        or retain < 1
        or guard < 0
        or box_mm < 0
        or not np.isfinite([guard, box_mm]).all()
    ):
        raise ValueError("Expected two disjoint nonempty groups and a positive harmonic budget")
    df = np.fft.ifft2(sx.reshape(2, p.cells, p.cells))
    a, b = df[:, v, u] * tile
    code = np.stack([a, b, a + b])
    bound, rate, curve = limits(p, x, y, f, **bounds)
    impact = abs(code) * bound
    important = impact.max(0)
    if retain >= len(f):
        keep = np.ones(len(f), bool)
    else:
        keep = np.zeros(len(f), bool)
        keep[np.argpartition(-important, retain)[:retain]] = True
    tail = np.sum(impact[:, ~keep], axis=1)
    c = np.ascontiguousarray(code[:, keep])
    ab = np.abs(c)
    rate_cost = (ab @ rate[keep]) * h / 2
    c_rate = ab @ (curve[keep] * rate[keep])
    if box_mm:
        # Simultaneously bound time and every rigid displacement in the
        # closed square. Take extrema on the 3x3 grid, then allow for the
        # curvature between grid points as well as motion between knots.
        dist = np.array([-box_mm, 0.0, box_mm])
        xx, yy = np.meshgrid(dist, dist)
        shifts = np.exp(-1j * TAU * (xx.reshape(-1, 1) * x[keep] + yy.reshape(-1, 1) * y[keep]))
        c = (shifts[:, None, :] * c[None, :, :]).reshape(-1, keep.sum())
    args = (p, x[keep], y[keep], f[keep], c, ab, curve[keep])
    power, wcurve = map(
        np.array, zip(*(knot(*args, q, r) for q, r in zip(slopes, radii, strict=True)))
    )
    # Each intermediate |amplitude| is bounded by the mean of its
    # endpoint absolute values plus h*rate/2, by the triangle inequality.
    err = (wcurve[1:] + wcurve[:-1] + h * c_rate) * h * h / 16
    # At each shared knot charge the larger of the adjacent errors.
    curv = np.maximum(
        err[np.maximum(0, np.arange(len(slopes)) - 1)],
        err[np.minimum(len(err) - 1, np.arange(len(slopes)))],
    )
    extra = {}
    if box_mm:
        P = power.reshape(len(slopes), 9, 3)
        # Temporal interpolation at any fixed offset uses the same
        # curvature. At the knots, (2 pi |f|)^2 is bounded by curve/(g V)^2.
        v = bounds["speed"]
        if v <= 0:
            raise ValueError("Positive speed bound required")
        loss = wcurve * (box_mm / (p.gap * v)) ** 2 / 8
        extra = dict(
            box_mm=box_mm,
            max_shift_interpolation=loss.max(0),
            aligned_sampled_union=P[:, 4, 2].min(),
            smallest_sampled_union=P[:, :, 2].min(),
        )
        power = P.min(axis=1) - loss
    lower = power - curv - rate_cost - tail - guard
    diag = dict(
        total_half_plane=len(f),
        retained=int(keep.sum()),
        tail=tail,
        shape=rate_cost,
        max_curvature=curv.max(0),
        guard=guard,
        smallest_sampled_union=power[:, 2].min(),
    )
    diag.update(extra)
    return lower, diag


def experiment(d, divisions, retain, only=None, box_mm=0.0):
    if "duplex" not in d.stats:
        raise ValueError("This study uses the positive groups on a paired plate")
    mapping = np.asarray(d.stats["duplex"]["mapping"])
    j, p = d.job, d.plate
    geometry = grid(p)
    rows = []
    for i, e in enumerate(j.events[:-1], 1):
        if e.track != j.events[i].track or (only and i not in only):
            continue
        h, q, r, b = projected(j, p, i, divisions)
        if box_mm:
            pad = pad_counts(p, p.mount.project(j.vectors)[0])
            limit = (pad - 0.5) * p.pitch - box_mm - p.gap * ACCEL * h * h / 8
            if np.any(abs(p.gap * q + np.asarray(p.offset)) > limit):
                raise ValueError("Registration square leaves the front film")
        lower, diag = lower_curves(
            p, [mapping == i, mapping == i + 1], geometry, h, q, r, b, retain, box_mm=box_mm
        )
        # Keep negative lower bounds. Clipping endpoints individually to
        # zero could raise the secant inside the interval.
        raw = np.floor(UNIT * lower).astype(np.int64)
        if raw.max() > UNIT or raw.min() < -UNIT:
            raise ValueError("Invalid lower endpoint. Increase the sample or harmonic budget")
        row = dict(event=i, step_s=h, limits=b, diagnostics=diag, knots=raw)
        rows.append(row)
        print(i, round(diag["smallest_sampled_union"], 7), raw[:, 2].min() / UNIT, flush=True)
    if not rows:
        raise ValueError("No transitions selected")
    return dict(
        unit=UNIT,
        divisions=divisions,
        acceleration=ACCEL,
        radius_rate=RADIUS_RATE,
        keep_at_most=retain,
        transitions=rows,
        **(dict(box_mm=box_mm) if box_mm else {}),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("--divisions", type=int, default=96)
    parser.add_argument("--retain", type=int, default=40000)
    parser.add_argument(
        "--box-mm", type=float, default=0.0, help="Half width for rigid x,y misregistration"
    )
    parser.add_argument("--only", nargs="+", type=int)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    verify(args.edition, deep=False)
    result = experiment(read(args.edition), args.divisions, args.retain, args.only, args.box_mm)
    manifest = json.loads((args.edition / "sha256.json").read_text())
    result["hashes"] = {
        k: manifest[k]
        for k in ["plan.json", "report.json", "fabrication/front.svg", "fabrication/rear.svg"]
    }
    result["model_sha256"] = sha256((args.edition / "plate.npz").read_bytes()).hexdigest()
    with args.out.open("x") as out:
        out.write(json_text(result))
