"""Synthetic pencil-and-paper survey. Use independent SPA apparent directions."""

import argparse
from dataclasses import asdict
from pathlib import Path

import numpy as np
from meridian_study import SITES, _spa
from solar_reference import PVLIB_BLOB, reference

from sunpost.daylight import exposure, transit
from sunpost.project import json_text
from sunpost.shadows import aim, survey


def stats(sample):
    result = np.quantile(abs(np.asarray(sample)), [0.5, 0.95, 1])
    return dict(zip(("median", "p95", "largest"), result))


def campaign(spa, samples):
    seed = 13975
    rng = np.random.default_rng(seed)
    data = []
    example = None
    for height, span in [(40, 60), (40, 360), (100, 360)]:
        height_err = 0.15
        tip_err = 0.4
        lat, yaw, clock, box, known = [], [], [], [], []
        yaw_limits = []
        unresolved, failed = 0, 0
        fit_observations, fit_paper = 0, 0
        for s in SITES:
            for day in ("2027-03-20", "2027-06-21", "2027-09-23", "2027-12-21"):
                noon = transit(s, day)
                minutes = np.linspace(-span / 2, span / 2, 7)
                times = [exposure(s, noon, float(k)) for k in minutes]
                towards, r, alt = _spa(spa, s, times, s.pressure)
                assert alt.min() > 10.0
                for trial in range(samples):
                    heading = rng.uniform(-180, 180)
                    h = height + rng.uniform(-height_err, height_err)
                    mark_radius = tip_err * np.sqrt(rng.random(7))
                    mark_angle = rng.uniform(-np.pi, np.pi, size=7)
                    top, right = np.cos(np.radians(heading)), np.sin(np.radians(heading))
                    rot = np.array([[top, -right], [right, top]])
                    # Independent projection into the two board axes.
                    xy = -h * (towards[:, :2] @ rot) / towards[:, 2, None]
                    xy += np.column_stack(
                        [mark_radius * np.cos(mark_angle), mark_radius * np.sin(mark_angle)]
                    )
                    fit_observations += 1
                    fits = np.all(abs(xy) < [100, 80])
                    fit_paper += int(fits)
                    if not trial:
                        ix = int(np.argmax(np.linalg.norm(xy, axis=1)))
                        settings = aim(s, times[ix], *xy[ix], height_mm=height, mark_mm=tip_err)
                        err = abs(
                            (settings["north_clockwise_from_top_deg"] - heading + 180) % 360 - 180
                        )
                        known.append(err)
                        assert err <= settings["uncertainty_deg"]
                    payload = dict(
                        points=xy.tolist(),
                        height_mm=height,
                        height_error_mm=height_err,
                        mark_mm=tip_err,
                        ray_error_deg=0.10,
                        declination_span_deg=0.20,
                    )
                    try:
                        result = survey(**payload)
                    except ValueError:
                        failed += 1
                        continue
                    if not result["valid_orientation"] or result["north_error_limit_deg"] is None:
                        unresolved += 1
                        continue
                    err = (result["north_clockwise_from_top_deg"] - heading + 180) % 360 - 180
                    lat.append(result["latitude_deg"] - s.lat)
                    yaw.append(err)
                    clock.extend(np.asarray(result["solar_minutes"]) - 720 - minutes)
                    box.append(result["pole_angle_limit_deg"])
                    yaw_limits.append(result["north_error_limit_deg"])
                    a, b = result["latitude_interval_deg"]
                    assert a <= s.lat <= b
                    assert (
                        abs(lat[-1]) <= box[-1] + 1e-6
                        and abs(yaw[-1]) <= result["north_error_limit_deg"] + 1e-6
                    )
                    if (
                        example is None
                        and height == 40
                        and span == 360
                        and s.name == "Cape Town"
                        and day == "2027-03-20"
                        and fits
                    ):
                        payload["points"] = np.round(xy, 3).tolist()
                        payload["mark_mm"] = 0.401
                        example = dict(
                            simulated=True,
                            site=asdict(s),
                            day=day,
                            actual_top_heading_deg=heading % 360,
                            actual_height_mm=h,
                            solar_minutes=minutes + 720,
                            observations=payload,
                            inferred=survey(**payload),
                        )
        data.append(
            dict(
                height_mm=height,
                span_min=span,
                total=fit_observations,
                fit_on_sheet=fit_paper,
                unresolved=unresolved,
                rejected=failed,
                resolved=len(lat),
                latitude_error_deg=stats(lat) if lat else None,
                north_error_deg=stats(yaw) if lat else None,
                time_error_min=stats(clock) if lat else None,
                pole_cap_deg=stats(box) if lat else None,
                bearing_limit_deg=stats(yaw_limits) if lat else None,
                known_site_single_mark=dict(tests=len(known), north_error_deg=stats(known)),
            )
        )
    assert example
    return dict(
        simulated=True,
        reference=PVLIB_BLOB,
        samples_per_site_date=samples,
        seed=seed,
        trial_error=dict(height_mm=0.15, tip_radius_mm=0.4),
        groups=data,
        example=example,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spa", type=Path)
    p.add_argument("--samples", type=int, default=40)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    study = campaign(reference(a.spa), a.samples)
    with a.out.open("x", encoding="utf8") as out:
        out.write(json_text(study))
    print(json_text(study["groups"]))
