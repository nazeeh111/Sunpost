"""Transport a whole track to another longitude at matched mid-show solar time.

A proposed clock offset is just a starting point. When location or solar date
changes the other angles generally change too. Test the fixed print at each stop.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from math import asin, atan2, cos, pi, radians, sin
from zoneinfo import ZoneInfo

import numpy as np
from scipy.optimize import brentq

from .atlas import _geocentric
from .encode import metrics, quality, simulate
from .solar import Site, instant, separation, solar

ORIGIN = Site("Greenwich meridian at equator", 0, 0, pressure=0)


def equatorial(when):
    """Greenwich solar hour angle, declination and disk radius, all in radians."""
    sun = solar(ORIGIN, when)
    parallax = sin(radians(8.794 / 3600)) / sun.distance_au
    east, north, up = _geocentric(sun.vector, parallax)
    return atan2(-east, up), asin(float(north)), radians(sun.radius)


def wrap(angle):
    return atan2(sin(angle), cos(angle))


def transport(midpoint, source_lon, dest_lon, days=0):
    """Shift by the nearest longitude difference plus integer apparent days.

    Resolve a 180-degree tie westward. A positive day follows the chosen
    occurrence. brentq is bracketed within three hours of mean solar time.
    """
    if type(days) is not int or not (-180 <= source_lon <= 180 and -180 <= dest_lon <= 180):
        raise ValueError("Supply longitudes from -180 to 180 and an integer solar day offset")
    dt = instant(midpoint)
    target = equatorial(dt)[0] + radians(source_lon - dest_lon)
    center = (source_lon - dest_lon + 180) % 360 - 180
    # Adding a half-turn and wrapping the result can introduce several
    # ulps. Keep the two representations of the antipode on the same day.
    if abs(abs(center) - 180) <= 2.0e-12:
        center = 180.0
    rough = days * 86400 + center * 240

    def residual(seconds):
        current = equatorial(dt + timedelta(seconds=seconds))[0]
        return wrap(current - target)

    lo, hi = rough - 10800, rough + 10800
    start, stop = residual(lo), residual(hi)
    if not -pi / 2 < start <= 0 <= stop < pi / 2:
        raise ValueError("The shifted solar day could not be bracketed")
    shift = round(brentq(residual, lo, hi, xtol=2e-7), 6)
    if abs(residual(shift)) > 5e-9:
        raise ArithmeticError("Unresolved apparent-time match")
    return shift


def itinerary(d, track, lon, *, lat=None, days=0, zone="UTC", offset=0.0, oversample=None):
    """Return one moved timetable with the original frame spacing and film."""
    j, p = d.job, d.plate
    pairs = [(i, e) for i, e in enumerate(j.events) if e.track + 1 == track]
    if not pairs:
        raise ValueError("Select an existing one-based track")
    s = pairs[0][1].site
    if any(e.site != s for _, e in pairs):
        raise ValueError("Each track needs a single site")
    site = replace(s, name="Tour stop", lat=s.lat if lat is None else lat, lon=lon, zone=zone)
    times = [instant(e.utc) for _, e in pairs]
    middle = times[0] + (times[-1] - times[0]) / 2
    shift = transport(middle, s.lon, lon, days)
    if not np.isfinite(offset):
        raise ValueError("Supply a finite time error in seconds")
    change = timedelta(seconds=shift + offset)
    moved = [tm + change for tm in times]
    cutoff = d.stats["refinement"] if oversample is None else oversample
    suns, states, signal, light = simulate(j, p, d.mask, site, moved, oversample=cutoff)
    rows = []
    zoneinfo = ZoneInfo(zone)
    for k, (i, e) in enumerate(pairs):
        dt = moved[k]
        sun = suns[k]
        detail = dict(
            event=i + 1,
            utc=dt.isoformat(),
            local=dt.astimezone(zoneinfo).isoformat(),
            status=states[k],
            azimuth_deg=sun.az,
            elevation_deg=sun.el,
            direction_change_deg=separation(e.sun.vector, sun.vector),
        )
        if states[k] == "modeled":
            detail.update(metrics(j.targets[i], signal[k], light[k]))
            if j.binary:
                detail["wrong_pixels"] = int(np.sum((signal[k] > 0.5) != (j.targets[i] > 0.5)))
        rows.append(detail)
    full = all(st == "modeled" for st in states)
    score = quality(j, rows) if full else dict(meets=False)
    if full and j.binary:
        score["wrong_pixels"] = sum(row["wrong_pixels"] for row in rows)
    return dict(
        source=s.name,
        track=track,
        lat=site.lat,
        lon=site.lon,
        zone=zone,
        day_offset=days,
        matched_shift_s=shift,
        additional_seconds=offset,
        cutoff=cutoff,
        centers=score,
        schedule=rows,
    )
