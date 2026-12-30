"""Independent PDF-first readback, SPA timing check and full solar sweep.

Decode physical polygons before consulting the slot list. Snap only within
0.25 µm and verify every exposed tile. Use an independent spherical-cap
support calculation and signed division to visit translated copies.
"""

import argparse
import csv
import json
from datetime import date, datetime, time, timezone
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from meridian_print import pdf_page
from pypdf import PdfReader
from solar_reference import PVLIB_BLOB, reference

from sunpost.project import json_text


def decode(folder):
    layout = json.loads((folder / "layout.json").read_bytes())
    job = json.loads((folder / "request.json").read_bytes())
    pitch = layout["pitch_um"]
    tile = layout["tile_um"]
    n = pitch // tile
    width, height = job["size"]
    extra = layout["apron_cells"]
    margin = 10_000
    dims = (np.array([width, height]) + 2 * extra) * pitch + 2 * margin
    assert dims.tolist() == layout["plate_um"]
    source = folder / "film-pair.pdf"
    reader = PdfReader(source)
    assert len(reader.pages) == 2
    record = dict(pdf_sha256=sha256(source.read_bytes()).hexdigest(), plate_mm=dims / 1000)
    for j, name in enumerate(("entrance", "code")):
        page = reader.pages[j]
        vertices, page_size = pdf_page(page, dims / 1000)
        xml = ET.fromstring((folder / (name + ".svg")).read_bytes())
        actual = np.array([float(xml.attrib[k][:-2]) for k in ("width", "height")]) * 1000
        assert np.max(abs(actual - dims)) < 1e-6
        svg = (
            np.array(
                [
                    [[int(x) for x in a.split(",")] for a in p.attrib["points"].split()]
                    for p in list(xml)[1:]
                ]
            )
            / 1000
        )
        raw = vertices * 1000
        difference = np.max(abs(raw - svg))
        assert difference < 0.25 and np.max(abs(raw - np.rint(raw))) < 0.25
        points = np.rint(raw).astype(np.int64)
        centers = points.mean(1)
        inside = np.all((centers >= margin) & (centers <= dims - margin), axis=1)
        marks = points[~inside]
        assert len(marks) == 10
        clear = points[inside]
        record[name] = dict(
            page_mm=page_size,
            clear_rectangles=len(clear),
            marks=len(marks),
            worst_delta_um=difference,
        )
        if j == 0:
            marks[:, :, 0] = dims[0] - marks[:, :, 0]
            saved = marks
            clear[:, :, 0] = dims[0] - clear[:, :, 0]
            pos = clear.mean(1)
            cols, rows = width + 2 * extra, height + 2 * extra
            centers = (
                np.array([(i, k) for k in range(rows) for i in range(cols)]) + 0.5
            ) * pitch + margin
            centers[:, 1] += layout["north_offset_um"]
            assert np.array_equal(pos, centers)
            assert np.all(np.ptp(clear, axis=1) == layout["aperture_um"])
        else:
            assert np.array_equal(marks, saved)
            cells = np.zeros((height * width, n, n), np.uint8)
            for polygon in clear:
                q = polygon - margin - extra * pitch - layout["readout_offset_um"]
                assert np.all(q % tile == 0)
                (x0, y0), (b, c), (x1, y1), (d, e) = (q // tile).tolist()
                assert c == y0 and d == x0 and b == x1 and e == y1
                col, a = divmod(x0, n)
                row, r = divmod(y0, n)
                b, c = x1 - col * n, y1 - row * n
                assert 0 <= col < width and 0 <= row < height and 0 < a < b < n and 0 < r < c < n
                cells[row * width + col, r:c, a:b] += 1
            assert cells.max() <= 1
    labels = np.zeros((n, n), int)
    words = []
    for i, slot in enumerate(layout["appointments"], 1):
        word = job["tracks"][slot["track"] - 1]["frames"][slot["frame"] - 1]
        words.append(np.array(list(word), int))
        for y, a, b in slot["spans"]:
            assert not labels[y, a:b].any()
            labels[y, a:b] = i
    expected = np.vstack((np.zeros((1, len(cells)), int), words))[labels]
    if not np.array_equal(cells.transpose(1, 2, 0), expected):
        raise ValueError("The independent PDF decoder found a tile mismatch")
    assert np.unique(labels).size == len(words) + 1
    record.update(
        decoded_bits=len(cells) * len(words),
        tiles_read=cells.size,
        distinct_clear_states=len(np.unique(cells.reshape(len(cells), -1), axis=1).T),
    )
    return job, layout, labels, record


def positions(spa, station, days, ms):
    """Reference Unix timestamps from the SPA equation of time, independent of Sunpost."""
    mid = np.array(
        [
            datetime.combine(date.fromisoformat(day), time(12), timezone.utc).timestamp()
            for day in days
        ]
    )
    lon = station["lon"]
    stamps = mid[:, None] + 60 * (ms[None, :] - 720 - 4 * lon)
    from zoneinfo import ZoneInfo

    # Pick the UTC day corresponding to the local transit date, including UTC+14.
    for i, day in enumerate(days):
        zone = ZoneInfo(station["zone"])
        civil = datetime.fromtimestamp(mid[i] - 240 * lon, zone).date()
        stamps[i] += 86400 * (date.fromisoformat(day) - civil).days
    rough = stamps.ravel()
    utc = rough
    for _ in range(4):
        data = spa.solar_position(utc, station["lat"], lon, 0, 1010, 15, 69, 0.5667, numthreads=1)
        utc = rough - 60 * data[5]
    radius = 0.266563 / spa.earthsun_distance(utc, 69, 1)
    el, az = np.radians(data[2]), np.radians(data[4])
    direction = np.stack((-np.cos(el) * np.sin(az), -np.cos(el) * np.cos(az), np.sin(el)), 1)
    return utc, direction, radius


def cap_support(centers, radii, layout):
    """Exact component extrema on a spherical cap, followed by interval division."""
    angle = np.radians(radii[:, None] + 0.35)
    sine = np.sqrt(np.maximum(0, 1 - centers**2))
    low = centers * np.cos(angle) - sine * np.sin(angle)
    high = centers * np.cos(angle) + sine * np.sin(angle)
    lo = np.where(centers <= -np.cos(angle), -1, low)
    hi = np.where(centers >= np.cos(angle), 1, high)
    assert np.all(lo[:, 2] > 0)
    z = layout["thickness_um"]
    scale0 = (z - 80) / np.sqrt(1.505**2 - 1 + hi[:, 2:] ** 2)
    scale1 = (z + 80) / np.sqrt(1.480**2 - 1 + lo[:, 2:] ** 2)
    half = np.array(layout["aperture_um"]) / 2 + 79
    dy = np.array([0, layout["north_offset_um"]]) - layout["readout_offset_um"]
    return (
        np.minimum(lo[:, :2] * scale0, lo[:, :2] * scale1) - half + dy,
        np.maximum(hi[:, :2] * scale0, hi[:, :2] * scale1) + half + dy,
    )


def inspect(folder, spa):
    job, layout, labels, record = decode(folder)
    rows = list(csv.DictReader((folder / "schedule.csv").read_text().splitlines()))
    n = len(labels)
    p = layout["pitch_um"]
    tile = layout["tile_um"]
    results = []
    tracks = np.array([-1] + [s["track"] for s in layout["appointments"]])
    assert not job["share"]
    for i, station in enumerate(job["tracks"], 1):
        assert station["clock"] == "solar"
        events = [v for v in rows if int(v["track"]) == i]
        days = sorted({e["date"] for e in events})
        first = [v for v in events if v["date"] == days[0]]
        targets = {
            int(e["solar_minute"]): next(
                k
                for k, s in enumerate(layout["appointments"], 1)
                if s["track"] == i and s["frame"] == int(e["frame"])
            )
            for e in first
        }
        hold = job["hold"]
        minutes = sorted(t + b for t in targets for b in range(-hold, hold + 1))
        if job["guard"]:
            a, b = [int(v[:2]) * 60 + int(v[-2:]) for v in job["guard"]]
            minutes = list(range(a, b + 1))
        utc, direction, radii = positions(spa, station, days, np.array(minutes))
        low, high = cap_support(direction, radii, layout)
        missing = foreign = addresses = 0
        for k, (u, v) in enumerate(zip(low, high)):
            minute = minutes[k % len(minutes)]
            # Include both neighboring tiles at a face touching an exact seam.
            x0, y0 = np.ceil((u + p / 2) / tile).astype(int) - 1
            x1, y1 = np.floor((v + p / 2) / tile).astype(int)
            assert min(x0, y0) >= -layout["apron_cells"] * n
            assert max(x1, y1) < (layout["apron_cells"] + 1) * n
            visible = labels[np.ix_(np.arange(y0, y1 + 1) % n, np.arange(x0, x1 + 1) % n)]
            foreign += int(np.any((visible > 0) & (tracks[visible] != i)))
            for center, slot in targets.items():
                if abs(minute - center) <= hold:
                    assert x0 // n == x1 // n and y0 // n == y1 // n
                    addresses += 1
                    missing += int(np.any(visible != slot))
        diffs = []
        times = utc.reshape(len(days), len(minutes))
        for e in events:
            ref = times[days.index(e["date"]), minutes.index(int(e["solar_minute"]))]
            diffs.append(abs(ref - datetime.fromisoformat(e["center_utc"]).timestamp()))
        if missing or (foreign and job["guard"]):
            raise ValueError(
                f"SPA disagrees with the printed targets at station {i}, {missing} incomplete and {foreign} foreign"
            )
        results.append(
            dict(
                name=station["name"],
                days=len(days),
                samples=len(utc),
                peak_clock_error_seconds=max(diffs),
                aperture_support_failures=missing,
                scheduled_samples=addresses,
                foreign_support_samples=foreign,
                peak_solar_radius_deg=float(radii.max()),
            )
        )
    return dict(
        simulated=True,
        reference=PVLIB_BLOB,
        aim_deg=0.35,
        print_check=record,
        integer_solar_minutes=True,
        sites=results,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--spa", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    data = inspect(args.folder, reference(args.spa))
    with args.out.open("x", encoding="utf8") as stream:
        stream.write(json_text(data))
    print(json_text(data))
