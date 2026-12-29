"""Audit gauge film rectangles and recover a synthetic displacement using its public CSV."""

import argparse
import csv
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from gauge_trials import independent
from pypdf import PdfReader

from sunpost.bundle import digest, fingerprints, read
from sunpost.gauge import readout
from sunpost.project import json_text


def check(folder, edition, sample):
    d = read(edition)
    assert fingerprints(folder) == json.loads((folder / "sha256.json").read_text())
    nominal = edition / "fabrication"
    assert digest(nominal / "front.svg") == digest(folder / "front.svg")
    spec = json.loads((folder / "gauge.json").read_text())
    assert digest(nominal / "rear.svg") == spec["image_rear_sha256"]
    m = spec["marks"]
    assert len(m) == 16
    w, h = spec["pixel_count"]
    pitch = spec["measurement_square_side_mm"]
    # Compare the entire old opening layer byte-for-byte. Only the last 16
    # rectangular openings may be new. Check the mirror by printed coordinates.
    template = (nominal / "rear.svg").read_bytes()
    edited = (folder / "rear.svg").read_bytes()
    cut = template.index(b"</g>")
    assert template[:cut] == edited[:cut]
    extra = edited[cut : edited.index(b"</g>")]
    assert edited[cut + len(extra) :] == template[cut:]
    rectangles = ET.fromstring(b"<g>" + extra + b"</g>")
    rects = np.array(
        [[float(r.attrib[k]) for k in ("x", "y", "width", "height")] for r in rectangles]
    )
    assert len(rectangles) == 16
    pdf = PdfReader(folder / "film-pair.pdf")
    assert len(pdf.pages) == 2
    pg = pdf.pages[1]
    boxes = (
        np.array(
            [[float(v) for v in args] for args, op in pg.get_contents().operations if op == b"re"]
        )
        * 25.4
        / 72.0
    )
    x0, y0, X, Y = boxes[0]
    boxes = boxes[1:-9].copy()
    boxes[:, 0] -= x0
    boxes[:, 1] = y0 + Y - boxes[:, 1] - boxes[:, 3]
    pdf_delta = np.max(abs(boxes[-16:] - rects))
    assert pdf_delta < 0.0002
    boxes[:, 0] = X - boxes[:, 0] - boxes[:, 2]
    # Undo the two mirror operations in their respective drawing coordinates.
    # PDF point rounding must never change the SVG reference width.
    svg_root = ET.fromstring(edited[:cut] + b"</g></svg>")
    svg_size = np.array([float(svg_root.attrib[k].removesuffix("mm")) for k in ("width", "height")])
    assert np.allclose(svg_size, [X, Y], rtol=0, atol=0.0002)
    rects[:, 0] = svg_size[0] - rects[:, 0] - rects[:, 2]
    svg_delta = abs(rects - np.array([k["window"] for k in m])).max()
    assert svg_delta < 1.6e-6
    # Independent reconstruction of the entire active area from the PDF.
    width, height = w * pitch, h * pitch
    u, v = ((X - width) / 2, (Y - height) / 2)
    active = boxes[:-16].copy()
    active[:, :2] -= [u, v]
    grid = np.rint(active / d.plate.feature).astype(int)
    assert abs(active - grid * d.plate.feature).max() < 0.0002
    deployed = d.mask.raster()
    counts = np.zeros(deployed.shape, dtype=np.int16)
    for x, y, a, b in grid:
        assert 0 <= x < x + a <= counts.shape[1] and 0 <= y < y + b <= counts.shape[0]
        counts[y : y + b, x : x + a] += 1
    assert np.array_equal(counts, deployed)
    for (x, y, a, b), mark in zip(rects, m):
        assert x + a < u or x > u + width or y + b < v or y > v + height
        cx, cy = mark["center"]
        knife = (
            (x if mark["sign"] == 1 else x + a)
            if mark["axis"] == 0
            else (y if mark["sign"] == 1 else y + b)
        )
        assert abs(knife - [cx, cy][mark["axis"]]) < 1.6e-6
    with (folder / "readings.csv").open() as f:
        blank = list(csv.DictReader(f))
    assert [r["mark"] for r in blank] == [g["name"] for g in m]
    assert all(not r["illuminated"] and not r["background"] for r in blank)
    # Known displacement and twist of the front ink, no fitting information
    # passed to the reducer, simulated separately with Fresnel integrals.
    desired = [0.043, -0.034, 0.013, 85.0]
    angle = np.radians(desired[2])
    rot = np.array([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])
    matrix = (1 + desired[3] * 1.0e-6) * rot - np.eye(2)
    shift = (np.array([r["center"] for r in m]) - 0.5 * svg_size) @ matrix + desired[:2]
    offsets = np.array([r["sign"] * s[r["axis"]] for r, s in zip(m, shift)])
    val = independent(d.plate, d.job.light, offsets, 0.25, 0.0, copies=6, dx=0.00006, nodes=64)
    with sample.open("x", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["mark", "illuminated", "background"])
        for item, level in zip(m, val):
            writer.writerow([item["name"], float(level * 5000 + 1.5), 1.5])
    recovered = readout(d, sample)
    assert np.max(abs(np.array(recovered["center_mm"]) - desired[:2])) < 0.0002
    assert (
        abs(recovered["twist_deg"] - desired[2]) < 0.0002
        and abs(recovered["scale_ppm"] - desired[3]) < 1.0
    )
    return dict(
        origin="Simulated only, unrelated to a physical gauge",
        new_windows=len(m),
        active_tiles_unchanged=deployed.size,
        max_svg_delta_mm=svg_delta,
        max_pdf_delta_mm=pdf_delta,
        pdf_sha256=digest(folder / "film-pair.pdf"),
        center_mm=desired[:2],
        twist_deg=desired[2],
        scale_ppm=desired[3],
        fit=recovered,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("alignment", type=Path)
    p.add_argument("--sample", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    result = check(a.alignment, a.edition, a.sample)
    with a.out.open("x") as stream:
        stream.write(json_text(result))
    print(result)
