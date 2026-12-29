"""Compare Sunpost with pvlib v0.13.1 SPA. Pass its spa.py or install that version."""

import argparse
import hashlib
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from sunpost.project import json_text, load
from sunpost.solar import Site, direction, instant, separation, solar

PVLIB_BLOB = "d4181aaa490f90bd6da2df6c435fefd849008ae7"


def reference(path):
    if path is None:
        from pvlib import spa

        path = Path(spa.__file__)
    raw = path.read_bytes()
    if hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != PVLIB_BLOB:
        raise ValueError("Reference must be the specified pvlib v0.13.1 file")
    loader = importlib.util.spec_from_file_location("reference", path)
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    return module


def compare(spa, site, dates):
    unix = np.array([d.timestamp() for d in dates])
    result = spa.solar_position(
        unix, site.lat, site.lon, 0, site.pressure, site.temperature, 69, 0.5667, numthreads=1
    )
    distances = spa.earthsun_distance(unix, 69, 1)
    rows = []
    for date, el, az, dist in zip(dates, result[2], result[4], distances):
        our = solar(site, date)
        if el < 10:
            continue
        rows.append(
            dict(
                site=site.name,
                lat=site.lat,
                lon=site.lon,
                utc=date.isoformat(),
                ref_el=el,
                ref_az=az,
                sep_deg=separation(our.vector, direction(az, el)),
                distance_error_au=abs(our.distance_au - dist),
            )
        )
    return rows


def summary(rows):
    x = np.array([row["sep_deg"] for row in rows])
    return dict(
        samples=len(rows),
        median_deg=np.median(x),
        p95_deg=np.quantile(x, 0.95),
        max_deg=x.max(),
        worst=rows[int(np.argmax(x))],
        max_distance_error_au=max(row["distance_error_au"] for row in rows),
    )


def main(spa):
    sample = []
    for lat, lon in [
        (-66, -70),
        (-34, 151),
        (-6, 106),
        (0, 0),
        (15, -17),
        (32, 36),
        (37, -80),
        (39, -9),
        (64, -22),
        (69, 19),
        (89, 118),
        (-89, -150),
    ]:
        dates = [
            datetime(y, m, day, h, 37, tzinfo=timezone.utc)
            for y in [1901, 1950, 2000, 2027, 2050, 2099]
            for m in range(1, 13)
            for day in [6, 21]
            for h in range(0, 24, 2)
        ]
        sample += compare(spa, Site(str(lat), lat, lon), dates)
    demo = []
    for name in ["atlantic", "postcard", "calendar", "tonal", "relay", "postmarks"]:
        job = load(Path(__file__).parents[1] / "examples" / (name + ".json"))
        for ev in job.events:
            demo += compare(spa, ev.site, [instant(ev.utc)])
    site = Site("Colorado", 39.742476, -105.1786, pressure=820, temperature=11)
    actual = solar(site, "2003-10-17T12:30:30-07:00", 67)
    return dict(
        reference="pvlib-python v0.13.1 / pvlib/spa.py",
        blob=PVLIB_BLOB,
        delta_t_s=69,
        selection="SPA apparent altitude at least 10 degrees",
        grid=summary(sample),
        examples=summary(demo),
        demo_reference=demo,
        colorado=dict(
            expected=[194.340241, 39.888378],
            calculated=[actual.az, actual.el],
            sep_deg=separation(direction(194.340241, 39.888378), actual.vector),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spa", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    report = main(reference(args.spa))
    if args.out:
        args.out.write_text(json_text(report))
    for group in ["grid", "examples", "colorado"]:
        print(group, report[group])
    assert report["grid"]["max_deg"] < 0.03 and report["examples"]["max_deg"] < 0.015
