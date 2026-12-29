"""Rate bounds for the analytic Sunpost ephemeris on daylight animation arcs.

Absolute value, first and second derivative estimates use scalar triangle and
product inequalities. No finite difference estimate is used as a proof. The
sampled data fix the elevation and incidence range, with a nearest-knot allowance.
All rates are per SI second. See docs/fades.md for the vector identities.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import timedelta
from math import cos, degrees, pi, radians, sin, tan
from pathlib import Path

import numpy as np
from fade_bound import ACCEL, RADIUS_RATE

from sunpost.bundle import check_manifest, read
from sunpost.project import json_text
from sunpost.solar import instant, solar


@dataclass(frozen=True)
class Limits:
    value: float
    first: float = 0.0
    second: float = 0.0

    def __add__(self, other):
        other = limit(other)
        return Limits(
            self.value + other.value, self.first + other.first, self.second + other.second
        )

    __radd__ = __add__

    def __mul__(self, other):
        b = limit(other)
        return Limits(
            self.value * b.value,
            self.first * b.value + self.value * b.first,
            self.second * b.value + 2 * self.first * b.first + self.value * b.second,
        )

    __rmul__ = __mul__

    def rotation(self):
        """A planar rotation or a scalar sine/cosine of this phase."""
        return Limits(1, self.first, self.second + self.first**2)

    def reciprocal(self, lo):
        if lo <= 0:
            raise ValueError("A positive lower denominator is required")
        return Limits(1 / lo, self.first / lo**2, self.second / lo**2 + 2 * self.first**2 / lo**3)

    def unit_vector(self, lo):
        """Derivatives after normalizing a vector of length >= lo."""
        if lo <= 0:
            raise ValueError("A positive lower norm is required")
        return Limits(1, self.first / lo, self.second / lo + 3 * (self.first / lo) ** 2)


def limit(x):
    return x if isinstance(x, Limits) else Limits(abs(x))


def terms():
    # |Julian centuries| < 1.01 from 1901 to 2099. Add absolute values
    # of terms with unlike signs. Angles used inside rotations are radians.
    rad = pi / 180
    day = Limits(37000, 1 / 86400)
    t = Limits(1.01, 1 / (86400 * 36525))
    L = rad * (280.46646 + t * (36000.76983 + 0.0003032 * t))
    M = rad * (357.52911 + t * (35999.05029 + 0.0001537 * t))
    ecc = 0.016708634 + t * (0.000042037 + 0.0000001267 * t)
    C = rad * (
        (1.914602 + t * (0.004817 + 0.000014 * t)) * M.rotation()
        + (0.019993 + 0.000101 * t) * (2 * M).rotation()
        + 0.000289 * (3 * M).rotation()
    )
    omega = rad * (125.04 + 1934.136 * t)
    nut = rad * 0.00478 * omega.rotation()
    ecliptic = L + C + rad * 0.00569 + nut
    obliquity = (
        rad * (23 + 26 / 60 + 1 / 3600 * (21.448 + t * (46.815 + t * (0.00059 + 0.001813 * t))))
        + rad * 0.00256 * omega.rotation()
    )
    theta = (
        rad
        * (280.46061837 + 360.98564736629 * day + 0.000387933 * t * t + (1 / 38710000) * t * t * t)
        + nut * obliquity.rotation()
    )
    # Rotate a unit equatorial vector instead of differentiating angle wraps.
    ray = theta.rotation() * obliquity.rotation() * ecliptic.rotation()
    inv_r = (
        (1 / 1.000001018)
        * (1 + ecc * (M + C).rotation())
        * (ecc * ecc).reciprocal(1 - ecc.value**2)
    )
    return ray, inv_r, ecliptic, obliquity, theta, nut, t


def unrefracted():
    ray, inv_r, *_ = terms()
    parallax = sin(radians(8.794 / 3600)) * inv_r
    return (ray + parallax).unit_vector(1 - parallax.value), radians(0.266563) * inv_r


def refracted(base, site, gmin, gmax):
    if not (0 < gmin < gmax < 89):
        raise ValueError("This bound requires a daylight arc away from the zenith")
    if not site.pressure:
        return base
    # s = cos(e) h + sin(e) z, h a unit horizontal vector. ds/de
    # is a unit tangent v. Bound vertical refraction without azimuth wraps.
    c = cos(radians(gmax))
    horizontal = base.unit_vector(c)
    elev = Limits(radians(gmax), base.first, (base.second + base.first**2) / c)
    tangent = Limits(
        1,
        elev.first + horizontal.first,
        elev.second + elev.first**2 + 2 * elev.first * horizontal.first + horizontal.second,
    )
    # Argument x=e + 10.3 deg²/(e+5.11 deg). If x>=90°, the
    # implementation's clamping would require a piecewise argument.
    x = elev + (10.3 * (pi / 180) ** 2) * elev.reciprocal(radians(gmin + 5.11))
    if x.value >= pi / 2:
        raise ValueError("Cannot exclude a refraction branch change")
    scale = radians(1.02 / 60) * (site.pressure / 1010) * 283 / (273 + site.temperature)
    co = 1 / tan(radians(gmin))
    sec = 1 / sin(radians(gmin)) ** 2
    ref = scale * Limits(co, sec * x.first, sec * (x.second + 2 * co * x.first**2))
    # u cos(ref) + v sin(ref), with u,v orthonormal at every time.
    return Limits(
        1,
        base.first + ref.value * tangent.first + ref.first,
        base.second
        + ref.value * tangent.second
        + 2 * ref.first * (ref.value * base.first + tangent.first)
        + ref.second
        + ref.first**2,
    )


def study(d, step=6):
    if type(step) is not int or step < 1:
        raise ValueError("Use a positive integral interval in seconds")
    job, p = d.job, d.plate
    base, radius = unrefracted()
    results = []
    for i, a in enumerate(job.events[:-1], 1):
        b = job.events[i]
        if a.track != b.track:
            continue
        start, end = instant(a.utc), instant(b.utc)
        seconds = (end - start).total_seconds()
        if a.site != b.site or seconds % step or seconds < 2 * step:
            raise ValueError("Need evenly divided adjacent times at one location")
        sample = [
            solar(a.site, start + timedelta(seconds=t)) for t in range(0, int(seconds) + 1, step)
        ]
        q, mu = p.mount.project([s.vector for s in sample])
        se = np.radians([s.radius for s in sample])
        # Nearest sample is at most step/2 seconds away. Geometric elevation
        # is 1-Lipschitz in spherical angle. mu is a dot with a fixed unit vector.
        gmin = min(s.geometric_el for s in sample) - degrees(base.first * step / 2) - 1e-6
        gmax = max(s.geometric_el for s in sample) + degrees(base.first * step / 2) + 1e-6
        beam = refracted(base, a.site, gmin, gmax)
        m = float(min(mu)) - beam.first * step / 2 - 1e-8
        if m <= 0:
            raise ValueError("Path may leave the plate hemisphere")
        qspeed = beam.first / m**2
        qaccel = beam.second / m**2 + 2 * beam.first**2 / m**3
        empirical_speed = np.linalg.norm(np.diff(q, axis=0), axis=1).max() / step
        empirical_accel = np.linalg.norm(np.diff(q, n=2, axis=0), axis=1).max() / step**2
        empirical_radius = abs(np.diff(se)).max() / step
        if not (
            empirical_speed <= qspeed
            and empirical_accel <= qaccel <= ACCEL
            and empirical_radius <= radius.first <= RADIUS_RATE
        ):
            raise ValueError("The path-rate test failed")
        results.append(
            dict(
                event=i,
                min_geometric_deg=gmin,
                max_geometric_deg=gmax,
                min_cosine=m,
                apparent=asdict(beam),
                speed=qspeed,
                acceleration=qaccel,
                sampled_speed=empirical_speed,
                sampled_acceleration=empirical_accel,
                sampled_radius_rate=empirical_radius,
            )
        )
    if not results:
        raise ValueError("No daylight arcs")
    return dict(
        step_s=step,
        planar_acceleration_allowance=ACCEL,
        maximum_acceleration_bound=max(i["acceleration"] for i in results),
        maximum_sampled_acceleration=max(i["sampled_acceleration"] for i in results),
        radius_rate_allowance=RADIUS_RATE,
        radius=asdict(radius),
        pre_refraction=asdict(base),
        arcs=results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("--step", type=int, default=6)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    hashes = check_manifest(args.edition)
    result = study(read(args.edition), args.step)
    result["plan_sha256"] = hashes["plan.json"]
    with args.out.open("x") as out:
        out.write(json_text(result))
    print(
        result["maximum_acceleration_bound"],
        result["maximum_sampled_acceleration"],
        result["radius"]["first"],
    )
