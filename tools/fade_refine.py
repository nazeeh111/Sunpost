"""All-word control of a synchronized passive dissolve using alias sums.

On a selected part of a transition, calculate all harmonics and the true worst
signed words. For each possible word, bound interpolation error by Cauchy-
Schwarz on the discrete spectrum of that word. Complement pairs make its AC
energy *independent of the movie*. See docs/fades.md for the argument.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
from fade_bound import ACCEL, RADIUS_RATE, TAU, UNIT, grid, limits, projected
from registration import full_cutoff
from scipy.special import j1

from sunpost.bundle import check_manifest, read
from sunpost.optics import SPECTRUM, kernels
from sunpost.project import json_text


def certificate_radius(mapping, n, m):
    """By Parseval, every allowed binary print has this AC norm."""
    if mapping.shape != (m * m,) or mapping.dtype.kind != "i" or abs(mapping).max() != n:
        raise ValueError("Bad signed mapping")
    for i in range(1, n + 1):
        if (mapping == i).sum() != (mapping == -i).sum() or not (mapping == i).any():
            raise ValueError("Opposite groups must have equal area")
    a = float((mapping > 0).mean())
    return np.sqrt(a * (1 - a))


def alias_norm(weights, indices, m, radius):
    """Supremum on an AC sphere, an upper bound on every paired print.

    weights combine both conjugate frequencies. Split them equally before
    collecting terms with identical residues. Exclude DC. For the rate and
    curvature used here the true constant term vanishes. Nonzero multiples
    of m in either dimension have an exact zero tile integral.
    """
    if weights[0] != 0 or indices[0] != 0 or (weights < 0).any():
        raise ValueError("Use nonnegative conjugate weights with a zero origin")
    B = np.bincount(indices, weights=weights, minlength=m * m).reshape(m, m)
    rev = -np.arange(m)
    folded = (B + B[np.ix_(rev, rev)]) * 0.5
    folded[0, 0] = 0.0
    return radius * np.linalg.norm(folded)


def signed_minimum(row, mapping, event, n):
    """Minimum direct signal for left alone, right alone and both."""
    plus = np.bincount(mapping[mapping >= 0], weights=row[mapping >= 0], minlength=n + 1)
    minus = np.bincount(-mapping[mapping < 0], weights=row[mapping < 0], minlength=n + 1)
    a, b = event, event + 1
    other = np.minimum(plus, minus)
    other[a] = other[b] = 0.0
    return other.sum() + np.array([plus[a] + minus[b], minus[a] + plus[b], plus[a] + plus[b]])


def analytic_row(p, x, y, f, tile, idx, q, r):
    """Fold the complete supported spectrum into one exact period."""
    proj = x * q[0] + y * q[1]
    z = p.gap * np.sqrt(1 + q @ q)
    bx = z * abs(x + q[0] * proj)
    by = z * abs(y + q[1] * proj)
    a = p.aperture
    pupil = np.zeros_like(f)
    for wavelength, weight in SPECTRUM:
        wx = np.maximum(0, a - wavelength * bx)
        wy = np.maximum(0, a - wavelength * by)
        pupil += weight * wx * wy * np.sinc(wx * x) * np.sinc(wy * y)
    t = TAU * r * z * np.sqrt(f * f + proj * proj)
    amp = (pupil / (a * a)) * np.divide(2 * j1(t), t, out=np.ones_like(t), where=t != 0)
    dx, dy = p.phase(q) - p.feature / 2
    field = tile * amp * np.exp(-1j * TAU * (x * dx + y * dy))
    m = p.cells
    folded = np.bincount(idx, weights=field.real, minlength=m * m) + 1j * np.bincount(
        idx, weights=field.imag, minlength=m * m
    )
    row = np.fft.ifft2(folded.reshape(m, m)).real.ravel()
    if row.min() < -1e-10 or abs(row.sum() - 1) > 1e-10:
        raise ArithmeticError("Nonphysical full-spectrum response")
    return row, abs(amp)


def refine(d, event, N, start, end, check=True):
    p = d.plate
    m = p.cells
    n = len(d.job.events)
    mapping = np.asarray(d.stats["duplex"]["mapping"])
    radius = certificate_radius(mapping, n, m)
    h, q, r, b = projected(d.job, p, event, N)
    if not (0 <= start < end <= N):
        raise ValueError("Use a subinterval of the transition")
    x, y, f, v, u, tile = grid(p)
    # Drop exact zeros of the square-tile integral.
    nonzero = ((u != 0) | (x == 0)) & ((v != 0) | (y == 0))
    x, y, f, v, u, tile = (z[nonzero] for z in (x, y, f, v, u, tile))
    idx = v * m + u
    _, rate, curv = limits(p, x, y, f, **b)

    def error_norm(C):
        return alias_norm(abs(tile) * C, idx, m, radius)

    rate_cost = h / 2 * error_norm(rate)
    curve_rate = h * error_norm(curv * rate)
    powers = []
    curves = []
    verify_error = 0.0
    for k in range(start, end + 1):
        K, amp = analytic_row(p, x, y, f, tile, idx, q[k], r[k])
        if check and k in (start, (start + end) // 2, end):
            ref = kernels(p, q[k], np.degrees(r[k]), oversample=full_cutoff(p))[0]
            verify_error = max(verify_error, abs(ref - K).sum())
            if verify_error > 1e-10:
                raise ArithmeticError("Folded response disagrees with the uncompressed grid")
        powers.append(signed_minimum(K, mapping, event, n))
        curves.append(error_norm(amp * curv))
        if (k - start) % 48 == 0:
            print("event", event, "sample", k, "of", end, flush=True)
    C = np.asarray(curves)
    err = (C[:-1] + C[1:] + curve_rate) * h**2 / 16
    guard = 1e-9
    pen = rate_cost + guard + np.maximum(np.r_[err[0], err], np.r_[err, err[-1]])
    raw = np.asarray(powers)
    lower = np.floor(UNIT * (raw - pen[:, None])).astype(np.int64)
    return dict(
        event=event,
        divisions=N,
        start=start,
        end=end,
        step_s=h,
        limits=b,
        ac_norm=radius,
        conjugate_pairs=len(f) - 1,
        shape=rate_cost,
        max_curvature=err.max(),
        guard=guard,
        side_check_L1=verify_error if check else None,
        smallest_sampled=raw.min(0),
        minimum_union=lower[:, 2].min(),
        knots=lower,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("--events", nargs="+", type=int, default=[9, 20, 5])
    parser.add_argument("--divisions", type=int, default=1440)
    parser.add_argument("--start", type=int, default=588)
    parser.add_argument("--end", type=int, default=792)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    hashes = check_manifest(a.edition)
    d = read(a.edition)
    a.out.mkdir(parents=True)
    for i in a.events:
        data = refine(d, i, a.divisions, a.start, a.end)
        data.update(
            unit=UNIT,
            acceleration=ACCEL,
            radius_rate=RADIUS_RATE,
            report_sha256=hashes["report.json"],
            plan_sha256=hashes["plan.json"],
            model_sha256=sha256((a.edition / "plate.npz").read_bytes()).hexdigest(),
        )
        with (a.out / f"event-{i}.json").open("x") as out:
            out.write(json_text(data))
        print(i, data["shape"], data["max_curvature"], data["side_check_L1"], flush=True)
