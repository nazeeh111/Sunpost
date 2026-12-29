"""Invert sky directions to find geographic repeats at fixed UTC.

The algebra is exact within the spherical observer model used in solar.py.
No map lookup, location service or iterative latitude search is needed.
"""

from dataclasses import replace
from math import asin, atan2, cos, degrees, pi, radians, sin, sqrt

import numpy as np
from scipy.optimize import brentq

from .optics import kernels, pad_counts
from .solar import Site, angles, direction, instant, separation, solar


def _geocentric(v, epsilon):
    # Topocentric unit ray + radial parallax vector, rescaled to one AU direction.
    a = -epsilon * v[2] + sqrt(1 - epsilon**2 * (1 - v[2] ** 2))
    return v * a + np.array([0, 0, epsilon])


def invert(v, when, atmosphere=None):
    """Return all isolated non-polar solutions for a positive apparent Sun elevation."""
    atm = atmosphere or Site("Standard", 0, 0)
    dt = instant(when, atm.zone)
    ref = solar(Site("Reference", 0, 0, pressure=0), dt)
    parallax = sin(radians(8.794 / 3600)) / ref.distance_au
    origin = _geocentric(ref.vector, parallax)
    delta = asin(np.clip(origin[1], -1, 1))
    greenwich = atan2(-origin[0], origin[2])
    az, el = angles(v)
    if el < 1:
        return []

    def apparent_error(x):
        from math import tan

        refraction = (
            (atm.pressure / 1010)
            * (283 / (273 + atm.temperature))
            * 1.02
            / (60 * tan(radians(x + 10.3 / (x + 5.11))))
        )
        return x + max(0, refraction) - el

    g = brentq(apparent_error, 0, 90, xtol=1.0e-12)
    east, north, up = _geocentric(direction(az, g), parallax)
    sine = -east / cos(delta)
    if abs(sine) > 1 + 1e-11:
        return []
    h = asin(np.clip(sine, -1, 1))
    points = []
    for hour in (h, pi - h):
        lat = degrees(atan2(up, north) - atan2(cos(delta) * cos(hour), sin(delta)))
        lat = (lat + 180) % 360 - 180
        lon = (degrees(hour - greenwich) + 180) % 360 - 180
        if abs(lat) > 90 + 1e-8 or any(abs(lat - s.lat) + abs(lon - s.lon) < 1e-7 for s in points):
            continue
        site = replace(
            atm, name="Repeated direction", lat=float(np.clip(lat, -90, 90)), lon=lon, zone="UTC"
        )
        if separation(solar(site, dt).vector, v) > 1e-6:
            raise ArithmeticError("Directional inverse failed the forward check")
        points.append(site)
    return points


def matches(d, index, when=None, *, evaluate=True):
    """All geographic solutions of that event's exact *lattice phase* in the field.

    Matching phase alone need not match angular spread, cosine loss, or images.
    The optional last step evaluates a separate wave kernel at every solution.
    """
    if not 0 <= index < len(d.job.events):
        raise ValueError("Event index out of range")
    p, j = d.plate, d.job
    event = j.events[index]
    when = instant(when or event.utc, "UTC")
    q, _ = p.mount.project(j.vectors)
    pad = pad_counts(p, q)
    r = q[index]
    phase = r * p.gap + np.array(p.offset)
    bound = (pad - 0.5) * p.pitch
    lo = np.ceil((-bound - phase) / p.pitch).astype(int)
    hi = np.floor((bound - phase) / p.pitch).astype(int)
    sol = []
    for a in range(lo[0], hi[0] + 1):
        for b in range(lo[1], hi[1] + 1):
            direction_q = r + np.array([a, b]) * p.pitch / p.gap
            mu = 1 / sqrt(1 + direction_q @ direction_q)
            if mu < cos(radians(j.search.max_incidence_deg)):
                continue
            v = np.r_[-direction_q, 1.0] * mu @ p.mount.basis()
            if v[2] < sin(radians(j.search.min_elevation_deg)):
                continue
            for s in invert(v, when, event.site):
                same = abs(s.lat - event.site.lat) < 1e-6 and abs(s.lon - event.site.lon) < 1e-6
                sol.append(
                    dict(
                        lat=s.lat,
                        lon=s.lon,
                        periods=[int(a), int(b)],
                        same_site=same,
                        mu=float(mu),
                        q=direction_q,
                    )
                )
    if evaluate and sol:
        test_radius = solar(event.site, when).radius
        H = kernels(p, [x["q"] for x in sol], test_radius, oversample=d.stats["refinement"])
        difference = H - d.H[index]
        signals = difference @ d.mask.patterns.T
        for i, x in enumerate(sol):
            variation = float(abs(difference[i]).sum() / 2)
            x.update(
                tv=variation,
                max_direct_change=float(abs(signals[i]).max()),
                mean_direct_change=float(abs(signals[i][d.mask.index]).mean()),
            )
    return sorted(
        sol,
        key=lambda x: (
            not x["same_site"],
            x.get("tv", 0),
            abs(x["periods"][0]) + abs(x["periods"][1]),
        ),
    )


def viewer_sites(d):
    """Compact, geometry-only coordinate presets. Screen response is calculated live."""
    return [
        [
            [round(x["lat"], 6), round(x["lon"], 6), *x["periods"]]
            for x in matches(d, i, evaluate=False)
            if not x["same_site"]
        ]
        for i in range(len(d.job.events))
    ]
