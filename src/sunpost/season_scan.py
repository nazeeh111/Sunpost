"""Find dates for a frozen physical plate, including at a new station.

The inverse query tests the actual clock windows against printed tile sets.
A hit requires full support containment for every frame and the same optical
and light allowances as the original design. No redesign or retiming occurs.
"""

from dataclasses import replace
from datetime import date, timedelta

from . import fins
from .appointments import (
    Option,
    _coordinate,
    clock,
    parse_time,
    season_box,
    when,
)
from .bundle import new_directory
from .daylight import NoTransit, calendar_text, csv_text, minute
from .envelope import rays, union
from .placement import illumination
from .project import json_text
from .route_scan import read
from .solar import Site


def _intervals(days):
    result = []
    for stamp in days:
        day = date.fromisoformat(stamp)
        if result and result[-1][1] + timedelta(days=1) == day:
            result[-1][1] = day
        else:
            result.append([day, day])
    return [dict(start=a.isoformat(), end=b.isoformat(), days=(b - a).days + 1) for a, b in result]


def labels(d):
    # Wall clock requests have no single annual solar label. Test the
    # nearest whole solar minute to each original center explicitly.
    return [
        o.at
        if d.job["tracks"][f.track]["clock"] == "solar"
        else round(720 + minute(o.utc, d.job["tracks"][f.track]["lon"]))
        for f, o in zip(d.frames, d.choices)
    ]


def addresses(d, lat, dec, times, order, hold, stop):
    """List fully supported tracks inside a specific angular enclosure."""
    p = d.p
    valid = []
    support = None
    floor = p.threshold(illumination(d.job))
    if stop and (max(map(abs, lat)) > 900 or max(map(abs, dec)) > 480):
        return valid
    for i, ids in enumerate(order):
        ok = True
        for j in ids:
            t = times[j] - 720
            h = ((t - hold) * 5, (t + hold) * 5)
            # The date-independent label must remain inside the guard.
            beam = rays(lat, dec, h, True)
            if beam.cosine < floor or union(p, beam) & ~d.masks[j]:
                ok = False
                break
            if stop:
                opt = Option(0, t + 720, lat, dec, h, beam, None)
                if min(fins.margins(p, opt, stop["height_um"])) < 0:
                    ok = False
                    break
        if not ok:
            continue
        if d.job["guard"]:
            if support is None:
                a, b = [(parse_time(q) - 720) * 5 for q in d.job["guard"]]
                sweep = rays(lat, dec, (a, b), True)
                if sweep.cosine < p.floor:
                    return []
                support = union(p, sweep)
            if any(support & m for k, m in enumerate(d.masks) if k not in ids):
                continue
        valid.append(i)
    return valid


def find(d, site, year, *, hold=None, latitude_radius=0, entries=True):
    """Invert one year. Each date uses an independent transit and declination envelope."""
    if type(year) is not int or not 1902 <= year <= 2098:
        raise ValueError("Use a calendar year from 1902 to 2098")
    if not 0 <= latitude_radius <= 5 or abs(site.lat) + latitude_radius > 90:
        raise ValueError("Use a latitude radius from 0 to 5 degrees within the poles")
    hold = d.job["hold"] if hold is None else hold
    if type(hold) is not int or not 1 <= hold <= d.job["hold"]:
        raise ValueError("Use at least one minute and at most the original half-duration")
    stop = fins.certificate(d)
    lat = (_coordinate(site.lat - latitude_radius)[0], _coordinate(site.lat + latitude_radius)[1])
    if stop and max(map(abs, lat)) > 900:
        raise ValueError("The full-day wall model is limited to ±45°")
    times = labels(d)
    ids = [
        tuple(k for k, f in enumerate(d.frames) if f.track == i)
        for i in range(len(d.job["tracks"]))
    ]
    if any(
        any(times[k] + 2 * hold >= times[next_k] for k, next_k in zip(group, group[1:]))
        for group in ids
    ):
        raise ValueError("Rounded local times would overlap. Try a shorter hold")
    for group in ids:
        if min(times[k] - hold for k in group) < 0 or max(times[k] + hold for k in group) >= 1440:
            raise ValueError("Rounded program leaves the solar day")
    covers = [[] for _ in ids]
    cache = {}
    first = date(year, 1, 1)
    total = (date(year + 1, 1, 1) - first).days
    unavailable = []
    for j in range(total):
        stamp = (first + timedelta(days=j)).isoformat()
        try:
            dec = season_box(site, stamp, 0)
        except NoTransit:
            unavailable.append(stamp)
            continue
        if dec not in cache:
            cache[dec] = addresses(d, lat, dec, times, ids, hold, stop)
        for i in cache[dec]:
            covers[i].append(stamp)
    job = dict(
        d.job,
        hold=hold,
        tracks=[
            dict(
                t,
                name=site.name,
                lat=site.lat,
                lon=site.lon,
                zone=site.zone,
                date=first.isoformat(),
                clock="solar",
            )
            for t in d.job["tracks"]
        ],
    )
    readings = []
    if entries:
        for i, hits in enumerate(covers):
            for stamp in hits:
                for j in ids[i]:
                    f = d.frames[j]
                    at = times[j]
                    # Use the original frame index with the transferred solar label.
                    v = replace(d.choices[j], at=at, shift=0)
                    readings.append(when(job, replace(f, target=at), v, stamp))
        readings.sort(key=lambda r: (r["start_utc"], r["track"]))
    report = dict(
        year=year,
        site=dict(latitude=site.lat, longitude=site.lon, zone=site.zone),
        calendar_days=total,
        unavailable_dates=unavailable,
        latitude_radius_deg=latitude_radius,
        hold_minutes=hold,
        model="full-window containment on a fixed print",
        guard=d.job["guard"],
        stop=bool(stop),
        declination_tests=len(cache),
        tracks=[
            dict(
                track=i + 1,
                original=t["name"],
                solar=[clock(times[j]) for j in ids[i]],
                dates=len(covers[i]),
                windows=_intervals(covers[i]),
            )
            for i, t in enumerate(d.job["tracks"])
        ],
    )
    return report, readings


def run(a):
    plate = read(a.folder)
    site = Site("New site", *a.site, a.zone)
    report, rows = find(plate, site, a.year, hold=a.hold, latitude_radius=a.radius)
    with new_directory(a.out) as root:
        (root / "dates.json").write_text(json_text(report), encoding="utf8")
        if rows:
            (root / "schedule.csv").write_bytes(csv_text(rows).encode("utf8"))
            (root / "screenings.ics").write_bytes(
                calendar_text(rows, "2026-12-01T00:00:00Z").encode()
            )
    return report
