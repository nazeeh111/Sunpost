"""Prospective transfer test on ten named latitudes and fixed Daylight films.

The calendar search sees only the plate and the destination. Recheck each
claimed window and the full guard with independent PDF and reference SPA.
An unreported date is not a claim that no image could be visible.
"""

import argparse
from pathlib import Path

import numpy as np
from route_study import cap_support, decode, positions
from solar_reference import PVLIB_BLOB, reference
from stop_study import parse

from sunpost.appointments import parse_time
from sunpost.project import json_text
from sunpost.route_scan import read
from sunpost.season_scan import find
from sunpost.solar import Site, instant

CITIES = [
    ("Amman", 31.95, 35.93, "Asia/Amman"),
    ("Blacksburg", 37.23, -80.41, "America/New_York"),
    ("Austin", 30.2672, -97.7431, "America/Chicago"),
    ("Kathmandu", 27.7172, 85.324, "Asia/Kathmandu"),
    ("Casablanca", 33.57, -7.59, "Africa/Casablanca"),
    ("Osaka", 34.69, 135.5, "Asia/Tokyo"),
    ("Tucson", 32.2226, -110.9747, "America/Phoenix"),
    ("Singapore", 1.35, 103.85, "Asia/Singapore"),
    ("Cairo", 30.044, 31.236, "Africa/Cairo"),
    ("Mexico City", 19.4326, -99.1332, "America/Mexico_City"),
]


def available_light(mu, aperture, pitch, viewer):
    """Direct lower bound and conservative dark maximum at the declared booth light.

    Reuse only the contract of at most 10 percent missed power. The production
    calculation uses the computed profile bound and a separate algebraic form.
    """
    width, height = aperture
    fill = (width - 24) * (height - 24) / pitch**2
    ink = 10**-4.2
    gain = 0.88 - ink
    k = np.sqrt(1.505**2 - 1 + mu * mu)
    entry = 4 * mu * k / (mu + k) ** 2
    beam = 85000 * mu * entry
    white = 0.48 * beam * fill * gain**2 * 0.9
    black = (
        0.48
        * (
            beam * (ink * 0.88 + fill * gain * (ink + 0.1 * gain))
            + 6000 * (ink * 0.88 + fill * gain * 0.88)
        )
        + 0.30 * viewer
    )
    return white / black


def wall_and_light(spa, site, days, targets, job, layout, depth):
    """Test fixed-height screen transfer independently of the clock solver."""
    utc, rays, radii = positions(
        spa, dict(lat=site.lat, lon=site.lon, zone=site.zone), days, np.arange(1440)
    )
    e = np.radians(radii + 0.35)
    u, v, m = rays.T
    high = m + e
    low = m - e
    t = np.tile(np.arange(1440), len(days))
    g = parse_time(job["guard"][1]) - 720
    outside = (np.abs(t - 720) > g) & (high > 0)
    inside = np.abs(t - 720) <= g
    slot = np.min(abs(t[:, None] - np.array(sorted(targets))[None, :]), axis=1) <= job["hold"]
    if np.min(low[inside]) < 0.90:
        raise ValueError("Insufficient directional reserve at the selected incidence floor")
    hx, hy = np.array(layout["aperture_um"]) / 2
    pitch = layout["pitch_um"]
    x = (np.abs(u[slot]) + e[slot]) / low[slot]
    y = (np.abs(v[slot]) + e[slot]) / low[slot]
    h = pitch / 2 - hx - 412
    end = 10000 + pitch / 2 - hy - abs(layout["north_offset_um"]) - 412
    clear = min(np.min(h - (depth + 100) * x), np.min(end - (depth + 100) * y))
    speed = np.maximum(0, np.abs(u[outside]) - e[outside]) / high[outside]
    deny = (depth - 100) * speed - (pitch / 2 + hx + 412)
    ratio = available_light(low[slot], layout["aperture_um"], pitch, 5)
    if clear < 200 or deny.min() <= 0 or ratio.min() < 3:
        raise ValueError("Transfer violates wall or light assumptions")
    # The tile labels are unchanged under all three adverse interventions.
    # Confirm that the auxiliary tests do detect the loss.
    tall = np.count_nonzero(h - (2 * depth + 100) * x < 200)
    bright = np.count_nonzero(available_light(low[slot], layout["aperture_um"], pitch, 200) < 3)
    short = np.count_nonzero((depth / 4 - 100) * speed - (pitch / 2 + hx + 412) < 0)
    if min(tall, bright, short) < 1:
        raise ValueError("An adverse wall or illumination control was ineffective")
    return dict(
        minutes=len(utc),
        outside_guard_daylight=int(outside.sum()),
        scheduled=int(slot.sum()),
        min_clear_um=clear,
        min_cutoff_um=deny.min(),
        ratio_lower=ratio.min(),
        controls=dict(
            twice_height_clips=int(tall),
            quarter_height_leaks=int(short),
            bright_viewer_fails=int(bright),
        ),
    )


def evaluate(folder, spa, year):
    d = read(folder)
    job, layout, labels, printcheck = decode(folder)
    depth, _ = parse(folder, layout, job)
    if job["light"] != "booth":
        raise ValueError("This check is for the specified booth lighting")
    n = len(labels)
    pitch = layout["pitch_um"]
    tile = layout["tile_um"]
    active = [v["track"] for v in layout["appointments"]]
    ids = np.array([0] + active)
    a, b = [parse_time(t) for t in job["guard"]]
    ms = np.arange(a, b + 1)
    report = dict(
        simulated=True,
        reference=PVLIB_BLOB,
        year=year,
        pdf=printcheck["pdf_sha256"],
        assumed_aim_deg=0.35,
        sites=[],
        declared_days=0,
        minutes=0,
        exposures=0,
    )
    for row in CITIES:
        site = Site(*row)
        data, entries = find(d, site, year)
        wall_checks = []
        err = 0.0
        tested = exposures = 0
        for group in data["tracks"]:
            events = [e for e in entries if e["track"] == group["track"]]
            if not events:
                continue
            days = sorted({e["date"] for e in events})
            report["declared_days"] += len(days)
            targets = {
                e["solar_minute"]: next(
                    j + 1
                    for j, slot in enumerate(layout["appointments"])
                    if slot["frame"] == e["frame"] and slot["track"] == e["track"]
                )
                for e in events
            }
            utc, vectors, radii = positions(
                spa, dict(lat=site.lat, lon=site.lon, zone=site.zone), days, ms
            )
            low, high = cap_support(vectors, radii, layout)
            wall_checks.append(wall_and_light(spa, site, days, targets, job, layout, depth))
            for k, (u, v) in enumerate(zip(low, high)):
                x0, y0 = np.ceil((u + pitch / 2) / tile).astype(int) - 1
                x1, y1 = np.floor((v + pitch / 2) / tile).astype(int)
                hit = labels[np.ix_(np.arange(y0, y1 + 1) % n, np.arange(x0, x1 + 1) % n)]
                assert not np.any((hit > 0) & (ids[hit] != group["track"]))
                for t, label in targets.items():
                    if abs(ms[k % len(ms)] - t) <= job["hold"]:
                        exposures += 1
                        assert x0 // n == x1 // n and y0 // n == y1 // n
                        assert np.all(hit == label)
                tested += 1
            for e in events:
                epoch = utc[days.index(e["date"]) * len(ms) + e["solar_minute"] - a]
                err = max(err, abs(epoch - instant(e["center_utc"]).timestamp()))
        report["minutes"] += tested
        report["exposures"] += exposures
        report["sites"].append(
            dict(
                name=site.name,
                wall_checks=wall_checks,
                minutes=tested,
                exposures=exposures,
                max_time_difference_s=err if tested else None,
                **data,
            )
        )
        print(site.name, [t["dates"] for t in data["tracks"]], tested, exposures, flush=True)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plate", type=Path)
    p.add_argument("--spa", type=Path)
    p.add_argument("--year", type=int, default=2027)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = evaluate(args.plate, reference(args.spa), args.year)
    with args.out.open("x", encoding="utf8") as output:
        output.write(json_text(result))
    print({k: v for k, v in result.items() if k != "sites"})
