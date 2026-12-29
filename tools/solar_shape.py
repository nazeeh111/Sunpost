"""Sensitivity to a reference ephemeris and measured continuum limb profiles.

Use the pinned pvlib v0.13.1 spa.py with --spa, or install that version.
The supported alternative source uses two measured profiles interpolated
in wavelength. It is a comparison model, never a measured local sky.
"""

import argparse
from datetime import timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq
from scipy.special import betainc, gamma, j0, jv
from solar_reference import PVLIB_BLOB, reference

from editions import LABELS
from sunpost.bundle import read
from sunpost.duplex import UNIT, exact_floor
from sunpost.encode import quality, readback, report
from sunpost.optics import SPECTRUM, _fold, _frequencies, _spectrum, kernels
from sunpost.project import json_text
from sunpost.solar import direction, instant, separation

# Numerical measurements from Neckel & Labs, Solar Physics 153 (1994),
# p. 98 Table I, east-west averages. Each row is I(mu)/I(center), powers 0..5.
ANCHORS = (445.125, 640.970)
COEFF = np.array(
    [
        [0.15248, 1.38517, -1.49615, 1.99886, -1.48155, 0.44119],
        [0.33644, 1.30590, -1.79238, 2.45040, -1.89979, 0.59943],
    ]
)
ORDERS = 1 + np.arange(6) / 2


def coefficients(nm):
    t = (nm - ANCHORS[0]) / (ANCHORS[1] - ANCHORS[0])
    if not 0 <= t <= 1:
        raise ValueError("Wavelength outside the interpolation interval")
    return (1 - t) * COEFF[0] + t * COEFF[1]


def disk(x, nm):
    """Radial Fourier transform. x = 2 pi times the dimensionless frequency."""
    a = coefficients(nm)
    x = np.asarray(x)
    z = np.where(x == 0, 1.0, abs(x))
    t = 0.0
    for c, v in zip(a, ORDERS):
        t += c * gamma(v) * jv(v, z) * (2.0 / z) ** v
    return np.where(x == 0, 1.0, t / np.sum(a / ORDERS))


@lru_cache(None)
def fit(nm):
    z = np.arange(20001) * 0.005
    return CubicSpline(z, disk(z, nm), extrapolate=False)


def limb_rows(p, q, r, *, tol=None, cutoff=4):
    q = np.asarray(q, float).reshape(-1, 2)
    r = np.broadcast_to(r, (len(q),))
    m = p.cells
    u, v, _ = _frequencies(m, cutoff)
    ux = u / p.pitch
    vy = v / p.pitch
    out = []
    for i in range(0, len(q), 16):
        t = q[i : i + 16]
        delta = ux * t[:, 0, None, None] + vy * t[:, 1, None, None]
        z = p.gap * np.sqrt(1 + np.sum(t * t, axis=1))
        arg = (2 * np.pi * z * np.radians(r[i : i + 16]))[:, None, None] * np.sqrt(
            ux**2 + vy**2 + delta**2
        )
        if np.max(arg) > 100:
            raise ValueError("Widen the source table before evaluating this design")
        A = 0.0
        for wave, prob in SPECTRUM:
            point = _spectrum(p, t, 0.0, cutoff, tol, [(wave, 1.0)])
            A += point * fit(round(wave * 1.0e6, 5))(arg) * prob
        out.append(_fold(A, p.phase(t), p, cutoff))
    return np.concatenate(out)


def sensitivity():
    mean = COEFF @ (1 / ORDERS)
    assert np.max(abs(mean - [0.7596, 0.8290])) < 0.00006
    assert np.allclose(COEFF.sum(1), 1.0, rtol=0, atol=2.0e-5)
    angle = np.r_[0.0, np.geomspace(1.0e-5, 96, 150)]
    # Independent numerical integration over mu. Intensity increases to the center.
    x, w = np.polynomial.legendre.leggauss(180)
    mu = (x + 1) / 2
    tv = np.zeros(6)
    checks = []
    for wave, prob in SPECTRUM:
        nm = round(wave * 1.0e6, 5)
        a = coefficients(nm)
        g = np.polynomial.Polynomial(a)
        # A polynomial is monotone on [0,1] if its derivative is positive
        # at each possible minimum, including the endpoints.
        critical = [0, 1] + [
            v.real for v in g.deriv(2).roots() if abs(v.imag) < 1.0e-10 and 0 < v.real < 1
        ]
        assert min(g.deriv()(np.array(critical))) > 0 and g(0) > 0
        weights = w * mu * g(mu)
        z = j0(np.outer(angle, np.sqrt(1 - mu * mu))) @ weights / weights.sum()
        delta = np.max(abs(z - fit(nm)(angle)))
        assert delta < 1.0e-9
        checks.append(
            dict(
                band_nm=nm,
                center=round(g(1), 7),
                edge=g(0),
                mean=weights.sum(),
                max_quad_delta=delta,
            )
        )
        tv += prob * (a / ORDERS) / np.sum(a / ORDERS)

    def variation(u):
        return tv @ betainc(0.5, ORDERS + 0.5, u**2)

    separations = []
    for e in [0.0, 0.05, 0.1, 0.2]:
        u = 1.0 if e == 0 else brentq(lambda v: variation(v) - (1 - 2 * e), 0, 1)
        separations.append(dict(error=e, sep_deg=0.533 * u, apparent_equinox_min=4 * 0.533 * u))
    return dict(anchors_nm=list(ANCHORS), observed_means=mean, bands=checks, separation=separations)


def rays(spa, site, times):
    t = np.array([w.timestamp() for w in times])
    r = spa.solar_position(
        t, site.lat, site.lon, 0, site.pressure, site.temperature, 69, 0.5667, numthreads=1
    )
    d = spa.earthsun_distance(t, 69, 1)
    return np.array([direction(a, e) for a, e in zip(r[4], r[2])]), 0.266563 / d


def rows(spa, j):
    a = []
    b = []
    for i in sorted({e.track for e in j.events}):
        events = [e for e in j.events if e.track == i]
        x, y = rays(spa, events[0].site, [instant(e.utc) for e in events])
        a.extend(x)
        b.extend(y)
    return np.asarray(a), np.asarray(b)


def effect(d, H, mu):
    j, p = d.job, d.plate
    T, L = readback(H, d.mask, p, j.light, mu)
    A, B = readback(d.H, d.mask, p, j.light, p.mount.project(j.vectors)[1])
    result = dict(
        max_row_tv=(0.5 * abs(H - d.H).sum(1)).max(),
        max_direct_change=abs(T - A).max(),
        max_screen_change_cd=abs(L - B).max(),
        wrong_bits=int(((T > 0.5) != (j.targets > 0.5)).sum()) if j.binary else None,
        quality=quality(j, report(j, p, d.mask, H, mu)),
    )
    if "duplex" in d.stats:
        result["min_arbitrary_direct"] = (
            exact_floor(H, np.array(d.stats["duplex"]["mapping"])).min() / UNIT
        )
    if "assignment" in d.stats:
        result["min_arbitrary_direct"] = (
            exact_floor(H, 1 + np.array(d.stats["assignment"]["owners"])).min() / UNIT
        )
    return result


def sweep(spa, editions):
    out = {}
    cache = {}
    for k, _ in LABELS:
        d = read(editions / k)
        j, p = d.job, d.plate
        v, r = rows(spa, j)
        q, mu = p.mount.project(v)
        ref = (p.pitch, p.gap, p.aperture, p.offset, p.cells, q.tobytes(), r.tobytes())
        if ref in cache:
            H, W = cache[ref]
        else:
            H = kernels(p, q, r, oversample=d.stats["refinement"])
            W = limb_rows(p, q, r, cutoff=d.stats["refinement"])
            cache[ref] = (H, W)
        record = dict(
            events=len(j.events),
            max_angle_deg=max(separation(a, b) for a, b in zip(v, j.vectors)),
            max_radius_delta_deg=abs(r - j.radii).max(),
            spa_uniform=effect(d, H, mu),
            spa_limb=effect(d, W, mu),
        )
        print(k, record["spa_limb"], flush=True)
        out[k] = record
    return out


def grid(spa, d, profile, cutoff=4):
    j, p = d.job, d.plate
    rays0 = []
    r = []
    for e in [e for e in j.events if e.frame == 0]:
        times = [instant(e.utc) + timedelta(minutes=n) for n in range(73)]
        V, R = rays(spa, e.site, times)
        rays0.extend(V)
        r.extend(R)
    q, _ = p.mount.project(rays0)
    return (
        limb_rows(p, q, r, tol=j.tol, cutoff=cutoff)
        if profile
        else kernels(p, q, r, tol=j.tol, oversample=cutoff)
    )


def study(spa, folder):
    profile = sensitivity()
    print(profile, flush=True)
    results = sweep(spa, folder)
    a = read(folder / "atlantic")
    clock = read(folder / "postmarks")
    o = np.array(clock.stats["assignment"]["owners"]) + 1
    grid_results = {}
    for label, profile_on in [("uniform", False), ("limb", True)]:
        X = grid(spa, a, profile_on)
        ix = [73 * k + i for k in range(3) for i in range(0, 73, 9)]
        H = X[ix]
        hits = exact_floor(H, o) / UNIT
        grid_results[label] = dict(
            matrix_sha256=sha256(X.astype("<f8").tobytes()).hexdigest(),
            min_hit=hits.min(),
            hits=hits,
            admits_all=bool(hits.min() >= 0.9),
        )
        print(label, hits.min(), flush=True)
    return dict(profile=profile, pvlib_blob=PVLIB_BLOB, editions=results, clock=grid_results)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("editions", type=Path)
    a.add_argument("--out", required=True, type=Path)
    a.add_argument("--spa", type=Path)
    args = a.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    result = study(reference(args.spa), args.editions)
    with args.out.open("x") as file:
        file.write(json_text(result))
