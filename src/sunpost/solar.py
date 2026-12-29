"""UTC ephemeris, ENU frames and perspective projection.

Approximate apparent Sun following the low-order Meeus equations. The clock
input is UTC (UT1 approximated by UTC). No web service, longitude lookup,
or dependence on the computer's time zone.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from math import asin, atan2, cos, degrees, isfinite, radians, sin, tan
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np


@dataclass(frozen=True)
class Site:
    name: str
    lat: float
    lon: float
    zone: str = "UTC"
    pressure: float = 1010.0  # hPa, zero disables atmospheric bending
    temperature: float = 15.0  # degrees Celsius

    def __post_init__(self):
        if (
            not isinstance(self.name, str)
            or not self.name.strip()
            or len(self.name) > 80
            or any(ord(c) < 32 for c in self.name)
        ):
            raise ValueError("Give each site a short, nonempty name")
        if not -90 <= self.lat <= 90 or not -180 <= self.lon <= 180:
            raise ValueError(f"Latitude or longitude out of range at {self.name}")
        if not 0 <= self.pressure <= 1100 or not -90 <= self.temperature <= 70:
            raise ValueError(f"Invalid weather at {self.name}")
        try:
            ZoneInfo(self.zone)
        except ZoneInfoNotFoundError as e:
            raise ValueError(
                f"Unknown IANA zone {self.zone}. Check the name or install tzdata"
            ) from e


def instant(stamp, zone=None):
    """Explicit offsets identify instants, otherwise require an unambiguous wall clock."""
    value = datetime.fromisoformat(stamp) if isinstance(stamp, str) else stamp
    if not isinstance(value, datetime):
        raise ValueError("Use an ISO date and time or datetime")
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc)
    if not zone:
        raise ValueError("Supply a UTC offset, Z, or an IANA zone")
    tz = ZoneInfo(zone)
    choices = set()
    for fold in [0, 1]:
        utc = value.replace(tzinfo=tz, fold=fold).astimezone(timezone.utc)
        if utc.astimezone(tz).replace(tzinfo=None) == value:
            choices.add(utc)
    if len(choices) != 1:
        raise ValueError(f"Nonexistent or ambiguous time {stamp} in {zone}. Use an explicit offset")
    return choices.pop()


def direction(az, el):
    a, e = radians(az), radians(el)
    return np.array([sin(a) * cos(e), cos(a) * cos(e), sin(e)])


def angles(v):
    x, y, z = v
    return degrees(atan2(x, y)) % 360, degrees(atan2(z, np.hypot(x, y)))


@dataclass(frozen=True)
class Sun:
    az: float
    el: float
    radius: float  # degrees
    geometric_el: float
    distance_au: float

    @property
    def vector(self):
        return direction(self.az, self.el)


def solar(site, when, delta_t=69.0):
    """Return true-north clockwise azimuth and apparent elevation in degrees."""
    dt = instant(when, site.zone)
    if not 1901 <= dt.year <= 2099 or not isfinite(delta_t):
        raise ValueError("Use UTC years 1901–2099 and a finite TT−UT1 estimate")
    d = (dt - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
    t = (d + delta_t / 86400) / 36525
    L = (280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360
    M = radians(357.52911 + t * (35999.05029 - 0.0001537 * t))
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    C = (1.914602 - t * (0.004817 + 0.000014 * t)) * sin(M)
    C += (0.019993 - 0.000101 * t) * sin(2 * M) + 0.000289 * sin(3 * M)
    r = 1.000001018 * (1 - e * e) / (1 + e * cos(M + radians(C)))
    omega = radians(125.04 - 1934.136 * t)
    nutation = -0.00478 * sin(omega)
    lam = radians(L + C - 0.00569 + nutation)
    eps = radians(
        23
        + (26 + (21.448 - t * (46.815 + t * (0.00059 - 0.001813 * t))) / 60) / 60
        + 0.00256 * cos(omega)
    )
    ra = degrees(atan2(cos(eps) * sin(lam), cos(lam)))
    dec = asin(sin(eps) * sin(lam))
    gst = (
        280.46061837
        + 360.98564736629 * d
        + 0.000387933 * t * t
        - t**3 / 38710000
        + nutation * cos(eps)
    ) % 360
    h = radians((gst + site.lon - ra) % 360)
    phi = radians(site.lat)
    east = -cos(dec) * sin(h)
    north = cos(phi) * sin(dec) - sin(phi) * cos(dec) * cos(h)
    up = sin(phi) * sin(dec) + cos(phi) * cos(dec) * cos(h)
    # Spherical observer parallax.
    up -= sin(radians(8.794 / 3600)) / r
    az, geometric = angles((east, north, up))
    ref = 0.0
    if geometric > -0.83 and site.pressure:
        ref = (
            (site.pressure / 1010)
            * (283 / (273 + site.temperature))
            * 1.02
            / (60 * tan(radians(geometric + 10.3 / (geometric + 5.11))))
        )
    return Sun(az, geometric + max(0, ref), 0.266563 / r, geometric, r)


@dataclass(frozen=True)
class Mount:
    az: float
    el: float
    roll: float = 0

    def __post_init__(self):
        if not (isfinite(self.az) and -90 <= self.el <= 90 and isfinite(self.roll)):
            raise ValueError("Invalid mounting angles")

    def basis(self):
        """Rows are screen right, down, toward source as seen from the diffuser side."""
        a, e, b = map(radians, (self.az, self.el, self.roll))
        right = np.array([cos(a), -sin(a), 0])
        down = np.array([sin(a) * sin(e), cos(a) * sin(e), -cos(e)])
        return np.stack(
            [
                cos(b) * right + sin(b) * down,
                -sin(b) * right + cos(b) * down,
                direction(self.az, self.el),
            ]
        )

    def project(self, vectors):
        """Return travel slopes and incidence cosines. Reject the back side."""
        xyw = np.asarray(vectors) @ self.basis().T
        mu = xyw[..., 2]
        if np.any(mu <= 0):
            raise ValueError("The Sun is behind the aperture plate for this mount")
        return -xyw[..., :2] / mu[..., None], mu


def separation(u, v):
    return degrees(atan2(np.linalg.norm(np.cross(u, v)), np.dot(u, v)))


def mean_mount(vectors):
    v = np.mean(vectors, axis=0)
    if np.linalg.norm(v) < 1e-8:
        raise ValueError("No stable common facing. Supply a mount or revise the schedule")
    return Mount(*angles(v))


def slope_cov(q, z):
    """Map of tangent-plane isotropic angular variance into screen mm² per rad²."""
    return z * z * (1 + np.dot(q, q)) * (np.eye(2) + np.outer(q, q))
