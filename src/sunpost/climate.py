"""Estimate conditional plate readability from local-standard-time EPW lighting.

An EPW typical year is a set of hourly scenarios. It cannot say which minutes
were sunny or predict a future showing. No radiation-to-lux conversion is made.
"""

import csv
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .bundle import digest
from .daylight import exposure, track_at
from .slab import SUNNY, areas, direct, sky
from .solar import Site, solar


def load_epw(path):
    """Use N17 and N18 in lux. Refuse bad or ambiguous hourly records."""
    path = Path(path)
    with path.open(encoding="latin-1", newline="") as stream:
        rows = csv.reader(stream)
        header = [next(rows, []) for _ in range(8)]
        loc, period = header[0], header[7]
        if (
            len(loc) < 10
            or loc[0].strip().upper() != "LOCATION"
            or len(period) < 3
            or period[0].strip().upper() != "DATA PERIODS"
            or period[1].strip() != "1"
            or period[2].strip() != "1"
        ):
            raise ValueError("Use a single full year of hourly EnergyPlus EPW data")
        site = Site(loc[1].strip(), float(loc[6]), float(loc[7]))
        offset = float(loc[8])
        if not -12 <= offset <= 14:
            raise ValueError("Invalid local standard offset")
        data = np.full((8760, 2), np.nan)
        seen = set()
        for num, row in enumerate(rows, 9):
            if len(row) < 19:
                raise ValueError(f"Short weather record at line {num}")
            month, day, hour, minute = map(int, row[1:5])
            if not (1 <= hour <= 24 and minute in (0, 60)) or (month, day) == (2, 29):
                raise ValueError("Choose 8760 hourly rows in a non-leap year")
            ix = (date(2027, month, day) - date(2027, 1, 1)).days * 24 + hour - 1
            if ix in seen:
                raise ValueError(f"Repeated weather hour at line {num}")
            seen.add(ix)
            for i, value in enumerate(row[17:19]):
                lux = float(value)
                if not math.isfinite(lux) or lux < 0:
                    raise ValueError(
                        "Missing values need EPW sentinel 999999. Negative lux is invalid"
                    )
                if lux < 999900:
                    data[ix, i] = lux
    if len(seen) != 8760 or not np.all(np.any(np.isfinite(data), axis=0)):
        raise ValueError("Need all 8760 hours and usable direct and diffuse illuminance fields")
    return site, offset, data


def appointments(d, site, offset):
    """Pair clock slots with weather hours on a synthetic non-leap solar year."""
    track = track_at(d.cfg, site.lat)
    if track is None:
        raise ValueError("The weather station lies outside the design bands")
    # Use the fixed standard time in the header even when summer time is in effect.
    start = datetime(2027, 1, 1, tzinfo=timezone(timedelta(hours=offset)))
    N = len(d.cfg.minutes)
    ids = np.tile(np.arange(N), 365) + (0 if track == "north" else N)
    stamps = []
    month = []
    for i in range(365):
        local = start + timedelta(days=i, hours=12)
        utc = local.astimezone(timezone.utc)
        approx = utc + timedelta(minutes=60 * offset - 4 * site.lon)
        transit = exposure(site, approx, 0)
        if abs((transit - utc).total_seconds()) > 6 * 3600:
            raise ValueError("Longitude and EPW standard clock disagree by more than six hours")
        stamps.extend(exposure(site, transit, t) for t in d.cfg.minutes)
        month.extend([local.month] * N)
    clocks = np.array([(dt - start).total_seconds() / 3600 for dt in stamps])
    if np.any((clocks < 0) | (clocks >= 8760)):
        raise ValueError("A requested appointment falls outside this file")
    suns = [solar(site, t) for t in stamps]
    incidence = np.empty(len(stamps))
    slot = np.empty((len(stamps), len(d.frames)))
    for i in range(0, len(stamps), 512):
        g = suns[i : i + 512]
        hit, mu, _ = direct(d.cfg, d.cell, [v.vector for v in g], [v.radius for v in g])
        incidence[i : i + len(g)], slot[i : i + len(g)] = mu, hit
    own = slot[np.arange(len(stamps)), ids]
    if own.min() < 1 - 1e-7:
        raise ValueError(
            "Nominal rays leave their assignment, so the climate shortcut is unavailable"
        )
    return clocks, np.asarray(month), ids, incidence


def capabilities(d, ids, mu, lux, *, ratio=3.0, light=SUNNY):
    """Return maximum uniform illuminance on the viewer side at the given ratio.

    Take the lowest white and highest black for each target. The direct
    component is the geometrical hit, conditional on a fully addressed slot.
    """
    if not np.isfinite(ratio) or ratio <= 1 or light.reflect <= 0:
        raise ValueError("Need a ratio above one and a reflecting diffuser")
    flat = d.frames.reshape(len(d.frames), -1)
    if np.any(flat.min(1) == flat.max(1)):
        raise ValueError("Each frame needs at least one on and one off pixel to score contrast")
    sky_g, sky_t = sky(d.cfg, d.cell)
    b = light.black
    c = light.clear - b
    f = d.cell.fill
    veil = b * (b + c * (areas(d.cell) @ flat))
    sky_power = sky_t * veil + c * f * (b * sky_t + c * (sky_g @ flat))
    result = np.full(len(ids), np.nan)
    for j, frame in enumerate(flat):
        q = ids == j
        beam = veil + c * f * (b + c * frame.astype(float))
        power = (mu[q] * lux[q, 0])[:, None] * beam + lux[q, 1, None] * sky_power
        on = power[:, frame == 1].min(1)
        off = power[:, frame == 0].max(1)
        allowed = (on - ratio * off) * light.transmit / (light.reflect * (ratio - 1))
        result[q] = np.where((lux[q, 0] == 0) & np.isfinite(lux[q, 1]), -1.0, allowed)
    return result


def _summary(values, month, slots, room):
    ok = np.isfinite(values)
    passed = ok & (values >= room)
    matrix = passed.reshape(-1, slots)
    valid = ok.reshape(-1, slots)
    return dict(
        assessed=int(ok.sum()),
        missing=int((~ok).sum()),
        passed=int(passed.sum()),
        full_days=int(matrix.all(1).sum()),
        complete_days=int(valid.all(1).sum()),
        days_with_any=int(matrix.any(1).sum()),
        by_slot=matrix.sum(0).tolist(),
        valid_by_slot=valid.sum(0).tolist(),
        by_month=[int(passed[month == m].sum()) for m in range(1, 13)],
        valid_by_month=[int(ok[month == m].sum()) for m in range(1, 13)],
    )


def climate(d, path, *, viewer=10.0, ratio=3.0):
    if not np.isfinite(viewer) or viewer < 0:
        raise ValueError("Viewer illuminance must be finite and nonnegative")
    site, offset, raw = load_epw(path)
    ticks, month, index, mu = appointments(d, site, offset)
    values = raw[np.floor(ticks).astype(int)]
    clear = capabilities(d, index, mu, values, ratio=ratio)
    # An alternative interpolation quantifies one sensitivity to temporal bins.
    mid = ticks - 0.5
    k = mid.astype(int)
    tau = mid[:, None] - k[:, None]
    mix = (1 - tau) * raw[k] + tau * raw[k + 1]
    smoothed = capabilities(d, index, mu, mix, ratio=ratio)
    slots = len(d.cfg.minutes)
    ordinary = _summary(clear, month, slots, viewer)
    if not ordinary["assessed"]:
        raise ValueError("All appointment hours have missing illuminance")
    return dict(
        station=site.name,
        latitude_deg=site.lat,
        longitude_deg=site.lon,
        standard_utc_offset=offset,
        source_sha256=digest(Path(path)),
        year_for_sun=2027,
        viewer_lux=viewer,
        minimum_contrast=ratio,
        model="EPW hourly scenarios, geometric direct, uniform sky, uniform viewer",
        track=track_at(d.cfg, site.lat),
        appointments=len(ticks),
        hourly=ordinary,
        midpoint_interpolation=_summary(smoothed, month, slots, viewer),
        shade_curve=[
            dict(lux=r, passed=int(np.sum(clear >= r))) for r in [0, 2, 5, 10, 15, 25, 50, 100, 200]
        ],
    )
