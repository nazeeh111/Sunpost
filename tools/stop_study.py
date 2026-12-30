"""Check an assembled solar stop from its templates, labels and independent SPA.

The test uses a spherical cap for every minute of every day in the selected
season. It deliberately ignores any benefit from the end caps on rejected
rays, except that they close the ends of finite bays. No diffraction model
appears here. See tools/route_wave.py for separate scalar field checks.
"""

import argparse
import csv
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from route_study import decode, positions
from solar_reference import PVLIB_BLOB, reference

from sunpost.project import json_text


def parse(folder, layout, job):
    def drawing(name):
        tree = ET.fromstring((folder / name).read_bytes())
        dims = [int(x) for x in tree.get("viewBox").split()]
        physical = [float(tree.get(k)[:-2]) * 1000 for k in ("width", "height")]
        assert dims[:2] == [0, 0] and np.allclose(dims[2:], physical, rtol=0, atol=0.01)
        rects = [tuple(int(s.get(k, 0)) for k in ["x", "y", "width", "height"]) for s in tree]
        return dims[2:], rects

    size, guide = drawing("wall-guide.svg")
    assert size == layout["plate_um"]
    w, h = size
    cols = job["size"][0] + 2 * layout["apron_cells"]
    assert len(guide) == cols + 3
    thin = guide[0][2]
    ribs = guide[:-2]
    for j, (x, y, width, length) in enumerate(ribs):
        assert (x + width / 2, y, width, length) == (
            10000 + j * layout["pitch_um"],
            thin,
            thin,
            h - 2 * thin,
        )
    assert guide[-2:] == [(0, 0, w, thin), (0, h - thin, w, thin)]
    rib, outline = drawing("rib.svg")
    assert outline == [(0, 0, *rib)] and rib[0] == ribs[0][3]
    cap, outline = drawing("cap.svg")
    assert outline == [(0, 0, *cap)] and cap == [w, rib[1]]
    return rib[1], thin


def check(folder, spa):
    job, layout, labels, receipt = decode(folder)
    depth, wall = parse(folder, layout, job)
    a, b = np.array(layout["aperture_um"]) / 2
    pitch = layout["pitch_um"]
    y = abs(layout["north_offset_um"])
    rows = list(csv.DictReader((folder / "schedule.csv").read_text().splitlines()))
    guard = int(job["guard"][1][:2]) * 60 + int(job["guard"][1][-2:]) - 720
    result = []
    for i, station in enumerate(job["tracks"], 1):
        events = [r for r in rows if int(r["track"]) == i]
        days = sorted({e["date"] for e in events})
        times = np.arange(1440)
        _, vector, radii = positions(spa, station, days, times)
        radius = np.radians(radii + 0.35)
        # Axis-aligned outward cone approximation. Drop downward paths only
        # if even the largest allowed vertical component is negative.
        ux, uy, mu = vector.T
        light = mu + radius > 0
        slope = np.maximum(0, abs(ux) - radius) / np.maximum(1e-12, mu + radius)
        min_miss = slope * (depth - 100) - pitch / 2 - a - 412
        mask = (np.tile(abs(times - 720), len(days)) > guard) & light
        static = np.unique([int(r["solar_minute"]) for r in events])
        in_slot = np.tile(
            np.min(abs(times[:, None] - static[None, :]), axis=1) <= job["hold"], len(days)
        )
        horizontal = (
            pitch / 2
            - a
            - 412
            - (abs(ux) + radius) * (depth + 100) / np.maximum(1e-12, mu - radius)
        )
        vertical = (
            10000
            + pitch / 2
            - b
            - y
            - 412
            - (abs(uy) + radius) * (depth + 100) / np.maximum(1e-12, mu - radius)
        )
        if (
            min_miss[mask].min() <= 0
            or min(horizontal[in_slot].min(), vertical[in_slot].min()) < 200
        ):
            raise ValueError("Insufficient wall shadows or full-pupil clearance")
        result.append(
            dict(
                name=station["name"],
                days=len(days),
                minutes=len(light),
                above_horizon_or_grazing=int(light.sum()),
                outside_guard=int(mask.sum()),
                at_appointments=int(in_slot.sum()),
                outside_reach_excess_um=min_miss[mask].min(),
                appointment_side_clear_um=horizontal[in_slot].min(),
                appointment_end_clear_um=vertical[in_slot].min(),
            )
        )
    return dict(
        simulated=True,
        model="geometric",
        spa=PVLIB_BLOB,
        height_um=depth,
        wall_um=wall,
        pdf=receipt["pdf_sha256"],
        sites=result,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--spa", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = check(args.folder, reference(args.spa))
    with args.out.open("x", encoding="utf8") as dest:
        dest.write(json_text(result))
    print(json_text(result))
