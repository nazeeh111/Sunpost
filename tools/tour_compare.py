"""Run the portable tour numerical engine and compare time, direction and luminance."""

import argparse
import csv
import io
import json
import subprocess
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from sunpost.bundle import check_manifest, digest, read
from sunpost.encode import simulate
from sunpost.project import json_text
from sunpost.solar import instant
from sunpost.tour import transport


def compare(d, source):
    export = list(csv.DictReader(io.StringIO(source["csv"])))
    assert len(export) == len(d.job.events) == 21
    for i, (row, e) in enumerate(zip(export, d.job.events, strict=True)):
        assert int(row["event"]) == i + 1 and instant(row["utc"]) == instant(e.utc)
        assert (float(row["latitude_north_deg"]), float(row["longitude_east_deg"])) == (
            e.site.lat,
            e.site.lon,
        )
        assert row["status"] == "modeled"
    results = []
    tags = {
        "grazing": "low",
        "outside": "edge",
        "night": "night",
        "behind": "behind",
        "modeled": None,
    }
    assert len(source["samples"]) == 12
    for sample in source["samples"]:
        p = sample["config"]
        pivot = instant(d.job.events[3].utc)
        ts = datetime.fromtimestamp(sample["ms"] * 0.001, timezone.utc)
        time_error = []
        angular_error = []
        light_error = []
        states = []
        for i, (site, ob) in enumerate(zip(sample["sites"], sample["rows"], strict=True)):
            base = d.job.events[7 * i].site
            lon = (base.lon + p["turn"] + 180) % 360 - 180
            assert abs(site["lon"] - lon) < 1e-10 and abs(site["lat"] - base.lat) < 1e-10
            shift = transport(pivot, base.lon, lon, p["day"]) if p["track"] else 86400 * p["day"]
            target = pivot + timedelta(seconds=shift + (p["minute"] - 36) * 60)
            time_error.append(abs((target - ts).total_seconds()))
            suns, labels, _, L = simulate(d.job, d.plate, d.mask, replace(base, lon=lon), [ts])
            assert tags[labels[0]] == ob["state"]
            angular_error.append(max(abs(suns[0].az - ob["az"]), abs(suns[0].el - ob["el"])))
            states.append(labels[0])
            if labels[0] == "modeled":
                light_error.append(float(abs(np.array(ob["Y"]) - L.ravel()).max()))
            else:
                assert ob["Y"] == []
        assert (
            max(time_error) < 0.0006
            and max(angular_error) < 1e-5
            and max(light_error, default=0) < 1e-4
        )
        results.append(
            dict(
                config=p,
                worst_time_s=max(time_error),
                worst_angle_deg=max(angular_error),
                worst_luminance_cd=max(light_error, default=None),
                states=states,
            )
        )
    return dict(
        scope=source["scope"], handlers=source["checks"], csv_rows=len(export), cases=results
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plate", type=Path)
    p.add_argument("page", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    if a.out.exists():
        raise FileExistsError(a.out)
    hashes = check_manifest(a.plate)
    run = subprocess.check_output(
        ["node", str(Path(__file__).with_name("tour_check.cjs")), str(a.page)]
    )
    result = compare(read(a.plate), json.loads(run))
    result.update(html_hash=digest(a.page), plate=hashes["plate.npz"])
    with a.out.open("x") as f:
        f.write(json_text(result))
    print(len(result["cases"]), max(row["worst_luminance_cd"] or 0 for row in result["cases"]))
