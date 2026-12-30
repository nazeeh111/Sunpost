"""Annual end-to-end check. Choose a compiled plate and pinned independent SPA.

Evaluate both edges and the centre of every appointment, plus the
counterfactual readings obtained by interpreting solar hours as wall hours.
"""

import argparse
import json
from dataclasses import asdict, replace
from datetime import date, datetime
from pathlib import Path

import numpy as np
from scipy.integrate import quad
from solar_reference import PVLIB_BLOB, reference

from sunpost.annual_print import audit, read
from sunpost.daylight import collision, latitude_limit, timetable
from sunpost.meridian import optimize, spill_bound
from sunpost.project import json_text
from sunpost.slab import SUNNY, contrast_budget, direct, screen, sky
from sunpost.solar import Site, instant

SITES = [
    Site("Amman", 31.95, 35.93, "Asia/Amman"),
    Site("Blacksburg", 37.23, -80.41, "America/New_York"),
    Site("Los Angeles", 34.0522, -118.2437, "America/Los_Angeles"),
    Site("Tokyo", 35.6762, 139.6503, "Asia/Tokyo"),
    Site("Cape Town", -33.9249, 18.4241, "Africa/Johannesburg"),
    Site("Sydney", -33.8688, 151.2093, "Australia/Sydney"),
    Site("Santiago", -33.4489, -70.6693, "America/Santiago"),
    Site("Buenos Aires", -34.6037, -58.3816, "America/Argentina/Buenos_Aires"),
]


def _spa(spa, site, dts, pressure):
    t = np.array([dt.timestamp() for dt in dts])
    data = spa.solar_position(
        t, site.lat, site.lon, 0.0, pressure, site.temperature, 69.0, 0.5667, numthreads=1
    )
    alt, az = np.radians(data[2]), np.radians(data[4])
    vectors = np.stack([np.cos(alt) * np.sin(az), np.cos(alt) * np.cos(az), np.sin(alt)], axis=1)
    rad = 0.266563 / spa.earthsun_distance(t, 69.0, 1)
    return vectors, rad, data[2]


def _ratings(image, ref):
    light = np.where(ref, image, np.inf).min(axis=(1, 2))
    dark = np.where(~ref, image, -np.inf).max(axis=(1, 2))
    return light, dark, light / dark


def annual(d, site, spa, year, atmosphere=1010.0):
    cfg = d.cfg
    first = date(year, 1, 1)
    dates = (date(year + 1, 1, 1) - first).days
    rows = timetable(cfg, site, first, dates)
    t = [instant(r[key]) for r in rows for key in ("start_utc", "center_utc", "end_utc")]
    j = np.array([r["frame"] - 1 for r in rows]) + (0 if site.lat > 0 else len(cfg.minutes))
    ids = np.repeat(j, 3)
    v, r, elev = _spa(spa, site, t, atmosphere)
    # Refraction, parallax and approximate ephemeris are distinct from the
    # cap in the design. Compare to the unrefracted geocentric appointment.
    from meridian_wave import cap

    from sunpost.tour import equatorial

    dec = [np.degrees(equatorial(dt)[1]) for dt in t]
    a = np.array(
        [
            (row["solar_minute"] - 720 + side * cfg.hold_minutes) / 4
            for row in rows
            for side in (-1, 0, 1)
        ]
    )
    ideal = cap(a, np.full_like(a, site.lat), dec).T
    ideal[:, :2] *= -1
    separation = np.degrees(np.arccos(np.clip((v * ideal).sum(1), -1, 1)))
    residual = cfg.cone_mdeg / 1000 - r - separation
    sky_data = sky(cfg, d.cell, order=28, pupil_order=4)
    direct_values = [
        direct(cfg, d.cell, v[q : q + 512], r[q : q + 512], order=2) for q in range(0, len(t), 512)
    ]
    hits, cosines, points = [np.concatenate(col) for col in zip(*direct_values)]
    requested = hits[np.arange(len(t)), ids]
    ref = d.frames[ids].astype(bool)
    actual = hits @ d.frames.reshape(len(d.frames), -1)
    light = screen(cfg, d.cell, d.frames, hits, cosines, sky_values=sky_data)
    on, off, ratio = _ratings(light, ref)
    stray = (200 - SUNNY.viewer_lux) * SUNNY.reflect / np.pi
    exposure = on / 3 - off
    dark_limit = exposure * np.pi / SUNNY.reflect + SUNNY.viewer_lux / 3
    # Millisecond sense for the point inside the actual zone. Offset transitions
    # are not equivalent to a constant longitude correction.
    local = [datetime.fromisoformat(row["center_local"]) for row in rows]
    label = [
        dt.replace(
            hour=int(row["solar_minute"] // 60),
            minute=int(row["solar_minute"] % 60),
            second=0,
            microsecond=0,
            tzinfo=None,
        )
        for dt, row in zip(local, rows)
    ]
    civil = [instant(dt, site.zone) for dt in label]
    deviation = np.array([(ts - now).total_seconds() / 60 for ts, now in zip(t[1::3], civil)])
    cv, cr, ce = _spa(spa, site, civil, atmosphere)
    valid = ce > cr + 0.02
    counter = np.zeros((len(rows), len(d.frames)))
    counter[valid] = direct(cfg, d.cell, cv[valid], cr[valid], order=2)[0]
    exact = counter[np.arange(len(j)), j]
    worst = int(np.argmin(ratio))
    noon = deviation[j % len(cfg.minutes) == cfg.minutes.index(0)]
    return dict(
        site=asdict(site),
        year=year,
        days=dates,
        appointments=len(rows),
        samples=len(t),
        lower_altitude_deg=float(elev.min()),
        max_reference_deviation_deg=float(separation.max()),
        residual_cone_deg=float(residual.min()),
        min_geometric_hit=float(requested.min()),
        pixel_decisions=actual.size,
        wrong=int(np.sum((actual > 0.5) != ref.reshape(len(t), -1))),
        weakest_white_cd_m2=float(on.min()),
        strongest_dark_cd_m2=float(off.max()),
        worst_paired_contrast=float(ratio.min()),
        worst_utc=t[worst].isoformat(),
        pointwise_limit_lux_for_3=float(dark_limit.min()),
        fails_at_200_lux=int(np.sum((on + stray) < 3 * (off + stray))),
        fails_at_design_light=int(np.sum(ratio < 3)),
        same_civil_label=dict(
            within_window=int(np.sum(abs(deviation) <= cfg.hold_minutes)),
            in_daylight=int(valid.sum()),
            correct_channel_90=int(np.sum(exact >= 0.9)),
            different_channel_90=int(np.sum((exact < 0.9) & (counter.max(1) >= 0.9))),
            total=len(rows),
            solar_noon_clock_minutes=[float(noon.min() + 720), float(noon.max() + 720)],
        ),
    )


def compare(d):
    cfg = d.cfg
    results = {}

    def trial(label, c, step=1000, parallel=False):
        try:
            cell, info = optimize(c, step=step, parallel=parallel)
            cert = spill_bound(c, cell, step=step)
            results[label] = dict(
                config=asdict(c),
                admitted=True,
                open_fraction=cell.fill,
                dimensions_um=cell.pitch_um,
                half_um=cell.half_um,
                minimum_cosine=info["min_cos_ppb"] / 1e9,
                isolated=info["isolated"],
                miss_bound=cert["miss_ppb"] / 1e9,
            )
        except ValueError as exc:
            results[label] = dict(admitted=False, config=asdict(c), reason=str(exc))

    trial("as_printed", cfg)
    trial("parallel", cfg, parallel=True)
    trial("smaller_partition", cfg, 500)
    trial("allow_repeats", replace(cfg, isolated=False))
    trial("air_allow_repeats", replace(cfg, isolated=False, index_ppm=(1000000, 1000000)))
    trial("more_minutes", replace(cfg, minutes=tuple(range(-120, 121, 40))))
    trial("wider_band", replace(cfg, latitude_mdeg=(30000, 40000)))
    trial("tropics", replace(cfg, latitude_mdeg=(22000, 36000)))
    for z in [4000, 6000, 8000, 12000, 15000]:
        trial(str(z) + "_um", replace(cfg, thickness_um=z))
    return results


def spectral_test():
    """Numerical check of the derived 1D bound, including deliberately poor designs."""

    def loss(D, S):
        def transform(t):
            return 2 * np.sinc(t) * (1 - D * t) * np.sinc((1 - D * t) * t) * max(0.0, 1 - S * t)

        value, error = quad(
            transform,
            0,
            1 / D,
            points=([1 / S] if S > D else None),
            epsabs=2e-10,
            epsrel=2e-10,
            limit=4000,
        )
        if error > 2e-8:
            raise ValueError("Unresolved marginal integral")
        bound = np.sqrt(D) / (np.pi * np.sqrt(2)) + D / np.pi**2 + 5 * D**2 / np.pi**3
        term = S * (1 + 2 * max(0, np.log(np.pi / D))) / np.pi**2
        return dict(D=D, S=S, miss=1 - value, limit=bound + term, slack=bound + term - 1 + value)

    data = [loss(D, S) for D in np.geomspace(0.002, 1, 21) for S in [0, 0.001, 0.005, 0.02]]
    assert min(x["slack"] for x in data) > 0
    return dict(sample_count=len(data), tightest=min(data, key=lambda x: x["slack"]), trials=data)


def summary(rows):
    k = [
        "days",
        "appointments",
        "samples",
        "pixel_decisions",
        "wrong",
        "fails_at_design_light",
        "fails_at_200_lux",
    ]
    lower = [
        "lower_altitude_deg",
        "residual_cone_deg",
        "min_geometric_hit",
        "worst_paired_contrast",
        "pointwise_limit_lux_for_3",
    ]
    keys = ["within_window", "correct_channel_90", "different_channel_90", "in_daylight", "total"]
    return dict(
        **{q: sum(row[q] for row in rows) for q in k},
        **{q: min(row[q] for row in rows) for q in lower},
        max_reference_deviation_deg=max(row["max_reference_deviation_deg"] for row in rows),
        same_civil_label={q: sum(row["same_civil_label"][q] for row in rows) for q in keys},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plate", type=Path)
    p.add_argument("--spa", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    spa = reference(args.spa)
    audit(args.plate)
    d = read(args.plate)
    data = dict(
        reference=PVLIB_BLOB, delta_t=69, sites=[], lighting=asdict(SUNNY), band=asdict(d.cfg)
    )
    for site in SITES:
        row = annual(d, site, spa, 2027)
        data["sites"].append(row)
        print(
            site.name,
            row["worst_paired_contrast"],
            row["wrong"],
            row["same_civil_label"],
            flush=True,
        )
    data["summary"] = summary(data["sites"])
    print(json_text(data["summary"]), flush=True)
    data["geometry"] = compare(d)
    data["collision"] = collision(31.95, 37.23)
    data["latitude_limits"] = {str(h): latitude_limit(h) for h in [0, 1, 2]}
    data["marginal_test"] = spectral_test()
    a = sky(d.cfg, d.cell)
    b = sky(d.cfg, d.cell, order=46, pupil_order=6)
    data["sky"] = {"nominal": a, "refined": b, "max_change": np.max(abs(a[0] - b[0]))}
    data["severe_light"] = contrast_budget(
        d.cfg,
        d.cell,
        json.loads((args.plate / "report.json").read_bytes())["geometric"],
        spill_bound(d.cfg, d.cell),
        light=replace(SUNNY, diffuse_lux=2000, viewer_lux=2),
    )
    with args.out.open("x", encoding="utf-8") as out:
        out.write(json_text(data))
