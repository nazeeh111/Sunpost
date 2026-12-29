"""Fifteen paired-code trials. Select a geometry using time, sun and sky margins."""

import argparse
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from sunpost.bundle import read
from sunpost.design import _place, evaluate, preflight
from sunpost.duplex import bounds, groups, layout
from sunpost.motion import trajectory
from sunpost.project import json_text

CANDIDATES = [
    ("atlantic", 4.4, 48, 13.75, 0.32),
    ("gallery", 4.4, 48, 11.834, 0.31),
    ("atlantic", 4.4, 48, 13.75, 0.28),
    ("gallery", 4.9, 52, 13.185, 0.34),
    ("bright", 4.4, 48, 15.95, 0.34),
]
SETTINGS = [(0.095, None), (0.095, 0.12), (0.084, 0.099)]


def search(editions, record):
    for index, (key, p, m, z, a) in enumerate(CANDIDATES):
        base = read(editions / key)
        j = replace(
            base.job,
            light=replace(base.job.light, viewer_lux=15, diffuse_lux=8000),
            search=replace(base.job.search, hold_seconds=60, max_plate_mm=(298, 200)),
        )
        off = _place(base.plate.mount.project(j.vectors)[0], z, p)
        plate = replace(base.plate, pitch=p, cells=m, gap=z, aperture=a, offset=off)
        d = evaluate(j, plate, preflight(j), precision=2)
        t, _, H = trajectory(d, 4, oversample=2)
        for step, (lim, bridge) in enumerate(SETTINGS):
            label = layout(d, lim, bridge)
            b = bounds(d, label, 18000.0, 10.0)
            good = np.sum((label == t[:, 0:1] + 1) * H + (label == t[:, 1:2] + 1) * H, axis=1)
            a, r = groups(H, label, len(d.H))
            hit = np.minimum(a, r)
            for ids in t[:, :2].astype(int).T:
                hit[np.arange(len(t)), ids + 1] = a[np.arange(len(t)), ids + 1]
            actual = hit.sum(1)
            assert np.min(actual - good) > -1e-10
            record(
                index,
                step,
                dict(
                    plate=asdict(plate),
                    labels=label,
                    bounds=b,
                    adjacent_min=good.min(),
                    stable_min=actual.min(),
                ),
            )


def catalog(archive):
    rows = []
    for idx, candidate in enumerate(CANDIDATES):
        for step, (limit, bridge) in enumerate(SETTINGS):
            src = archive[idx, step]
            b = src["bounds"]
            p = src["plate"]
            assert len(src["labels"]) == p["cells"] ** 2
            assert (p["pitch"], p["cells"], p["gap"], p["aperture"]) == candidate[1:]
            row = dict(
                candidate=idx + 1,
                orientation=candidate[0],
                plate=p,
                limit=limit,
                bridge=bridge,
                core_size=b["area_counts"][0],
                adjacent_min=src["adjacent_min"],
                stable_min=src["stable_min"],
                nominal_ratio=b["nominal"]["min_ratio"],
                expected_ratio=b["expected"]["min_ratio"],
                sky_ratio=b["overcast"]["min_ratio"],
            )
            rows.append(row)
    eligible = [
        r
        for r in rows
        if min(r["nominal_ratio"], r["expected_ratio"]) >= 4 and r["adjacent_min"] >= 0.90
    ]
    winner = max(eligible, key=lambda r: r["sky_ratio"])
    return dict(
        geometry_cutoff=2,
        segments=4,
        lux=dict(direct=80000, front=8000, viewer=15, overcast=18000, room=10),
        trials=rows,
        selected=winner,
        final_layout=dict(segments=8, limit=0.084, bridge=0.092, geometry_cutoff=4),
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("editions", type=Path)
    a.add_argument("--out", type=Path, required=True)
    args = a.parse_args()
    archive = {}

    def record(i, s, value):
        print(i + 1, s, value["adjacent_min"], flush=True)
        archive[i, s] = value

    search(args.editions, record)
    with args.out.open("x") as file:
        file.write(json_text(catalog(archive)))
