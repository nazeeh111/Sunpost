"""Read the contents of delivered files independently of their drawing loops."""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import re
import struct
import subprocess
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from pypdf import PdfReader

from editions import LABELS
from sunpost.bundle import fingerprints, read, verify
from sunpost.encode import readback
from sunpost.optics import kernels, pad_counts
from sunpost.project import json_text

ROOT = Path(__file__).resolve().parents[1]


def mesh(path, width, height, gap):
    raw = path.read_bytes()
    n = struct.unpack_from("<I", raw, 80)[0]
    if 84 + 50 * n != len(raw):
        raise ValueError("Truncated STL")
    volume = 0.0
    edges = Counter()
    pts = []
    for i in range(n):
        normal, a, b, c = np.array(struct.unpack_from("<12fH", raw, 84 + i * 50)[:12]).reshape(4, 3)
        assert np.dot(np.cross(b - a, c - a), normal) > 0
        volume += np.dot(a, np.cross(b, c)) / 6
        pts.extend([a, b, c])
        for x, y in [(a, b), (b, c), (c, a)]:
            edges[tuple(x), tuple(y)] += 1
    assert all(v == 1 and edges[b, a] == 1 for (a, b), v in edges.items())
    assert np.allclose(np.ptp(pts, axis=0), [width, height, gap])
    expected = gap * (width * height - (width - 6.5) * (height - 6.5))
    assert np.isclose(volume, expected, rtol=1e-5)
    return dict(triangles=n, volume_mm3=volume, expected_mm3=expected)


def print_run(folder, d):
    p = d.plate
    w, h = d.job.size
    px, py = pad_counts(p, p.mount.project(d.job.vectors)[0])
    nx, ny = w + 2 * px, h + 2 * py
    W, H = nx * p.pitch + 8, ny * p.pitch + 8
    ink = folder / "fabrication"
    pdf = PdfReader(ink / "film-pair.pdf")
    assert len(pdf.pages) == 2
    metadata = dict(spacer=mesh(ink / "spacer.stl", W, H, p.gap), width_mm=W, height_mm=H)
    for i, page in enumerate(pdf.pages):
        a = (
            np.asarray(
                [
                    [float(n) for n in args]
                    for args, op in page.get_contents().operations
                    if op == b"re"
                ]
            )
            * 25.4
            / 72
        )
        dx, dy = float(page.mediabox.width) * 25.4 / 72, float(page.mediabox.height) * 25.4 / 72
        x0, y0, X, Y = a[0]
        assert np.allclose(
            [X, Y, dx / 2, dy / 2], [W, H, x0 + W / 2, y0 + H / 2], atol=0.0002, rtol=0
        )
        # Detect corner key reversal independently of naming or labels.
        assert (a[-1, 0] < dx / 2) == (i == 0)
        r = a[1:-9]
        r[:, 0] -= x0
        r[:, 1] = y0 + H - r[:, 1] - r[:, 3]
        if i == 0:
            assert len(r) == nx * ny
            expected = np.indices((ny, nx)).reshape(2, -1)[::-1].T
            centres = r[:, :2] + r[:, 2:] / 2
            err = np.max(abs(centres - ((0.5 + expected) * p.pitch + 4 + p.offset)))
            assert err < 0.0002 and np.max(abs(r[:, 2:] - p.aperture)) < 0.0002
            metadata["pupil_centres"] = len(r)
            metadata["max_front_pdf_error_mm"] = err
        else:
            r[:, 0] = W - r[:, 0] - r[:, 2]
            r[:, :2] -= np.array([px, py]) * p.pitch + 4
            q = np.rint(r / p.feature).astype(int)
            err = np.max(abs(q * p.feature - r), initial=0.0)
            assert err < 0.0002
            bitmap = np.zeros((h * p.cells, w * p.cells), np.int16)
            for x, y, width, height in q:
                assert x >= 0 and y >= 0 and width > 0 and height > 0
                assert x + width <= bitmap.shape[1] and y + height <= bitmap.shape[0]
                bitmap[y : y + height, x : x + width] += 1
            assert np.array_equal(bitmap, d.mask.raster())
            metadata["rear_tiles"] = bitmap.size
            metadata["max_rear_pdf_error_mm"] = err
    with (ink / "seats.csv").open() as f:
        seats = np.array([list(map(float, row[1:])) for row in list(csv.reader(f))[1:]])
    normal = np.cross(seats[1] - seats[0], seats[-1] - seats[0])
    n = normal / np.linalg.norm(normal)
    assert abs(seats @ n - (seats @ n).mean()).max() < 0.00001
    assert np.allclose(n, p.mount.basis()[2], atol=1e-6)
    text = (ink / "spacer.dxf").read_text().splitlines()
    pairs = [(int(k), float(v)) for k, v in zip(text[::2], text[1::2]) if k in ("10", "20")]
    corners = np.array([v for _, v in pairs]).reshape(2, 4, 2)
    assert np.allclose(np.ptp(corners, axis=1), np.array([[W - 6.5, H - 6.5], [W, H]]))
    return metadata


def browser_math(folder, d):
    # Read only a trusted, locally generated viewer. Does not launch a browser.
    payload = subprocess.check_output(
        ["node", str(ROOT / "tools/engine_check.cjs"), str(folder / "viewer.html")]
    )
    rows = json.loads(payload)
    j, p = d.job, d.plate
    q, mu = p.mount.project(j.vectors)
    H = kernels(p, q, j.radii, oversample=3)
    _, L = readback(H, d.mask, p, j.light, mu)
    assert all(a["state"] is None for a in rows)
    samples = np.asarray([a["Y"] for a in rows])
    max_lux = np.max(abs(samples - L.reshape(len(rows), -1)))
    max_tile = np.max(abs(np.array([a["K"] for a in rows]) - H))
    max_change = np.max(abs(L - readback(d.H, d.mask, p, j.light, mu)[1]))
    assert max_lux < 1e-4 and max_tile < 1e-7
    close = max(abs(z["L"] - r["Y"][z["index"]]) for r in rows for z in r["zoom"])
    assert close < 1e-6
    diff = None
    sky = None
    if "cloud" in d.stats:
        from sunpost.cloud import sky_screen

        c = d.stats["cloud"]
        cloudy = sky_screen(d, c["diffuse_lux"], c["viewer_lux"])
        sky = float(np.max(abs(np.array([r["cloud"] for r in rows]) - cloudy.ravel())))
        assert sky < 1.0e-7
    if rows[0]["mixed"] is not None:
        from dataclasses import replace

        from sunpost.mixer import Mixer, center, entry, transport

        m = Mixer((p.cells - 2) * p.feature * 1.75)
        weights = np.zeros((p.cells, p.cells))
        part = center(p, m, weights)
        part[:] = transport(p, m, matrix=False)[0].reshape(part.shape)
        light = j.light
        first = entry(replace(d, H=H)) * m.exit_transmit * weights.ravel() / p.cells**2
        signal = first @ (light.black + (light.clear - light.black) * d.mask.patterns.T)
        predicted = d.mask.pixels(signal) + light.reflect * light.viewer_lux / np.pi
        diff = float(
            np.max(abs(np.array([r["mixed"] for r in rows]) - predicted.reshape(len(rows), -1)))
        )
        assert diff < 1.0e-4
        close = max(abs(z["pipe"] - r["mixed"][z["index"]]) for r in rows for z in r["zoom"])
        assert close < 1.0e-4
    return dict(
        exposures=len(rows),
        max_luminance_delta_cd_m2=max_lux,
        zoom_delta_cd_m2=close,
        insert_delta_cd_m2=diff,
        sky_delta_cd_m2=sky,
        max_tile_probability_delta=max_tile,
        max_luminance_change_at_report_cutoff_cd_m2=max_change,
    )


def embedded(path):
    page = path.read_text(encoding="utf-8")
    assert not re.findall(r"<(?:script|link|img)\b[^>]*\b(?:src|href)=", page, re.IGNORECASE)
    assert len(re.findall(r'(?<!\w)id="[^"]+"', page)) > 35
    match = re.search(r'<script id="edition" type="application/json">(.*?)</script>', page, re.S)
    return json.loads(match[1])["editions"]


def certify(root, viewer, command=None, *, labels=LABELS):
    contents = embedded(viewer)
    assert len(contents) == len(labels)
    results = {}
    for i, (key, label) in enumerate(labels):
        path = root / key
        model = read(path)
        check = verify(path, command=command if model.job.binary else None)
        sheet = print_run(path, model)
        browser = browser_math(path, model)
        if command and model.job.binary:
            assert check["rattle"] == json.loads((path / "rattle.json").read_text())
        record = contents[i]
        assert record["name"] == label
        individual = embedded(path / "viewer.html")[0]
        assert record["film"] == individual["film"] and record["download"] == individual["download"]
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(record["download"]))) as kit:
            expected = 14 if key == "gallery" else 9
            assert len(set(kit.namelist())) == len(kit.namelist()) == expected
            for name in kit.namelist():
                item = root / "screen" / name[7:] if name.startswith("insert/") else path / name
                assert kit.read(name) == item.read_bytes()
        results[key] = dict(verified=check, print=sheet, engine=browser, embedded_files=expected)
        print(key, sheet["rear_tiles"], browser["max_luminance_delta_cd_m2"], flush=True)
    return results


def filter_check(folder, baseline):
    assert fingerprints(folder) == json.loads((folder / "sha256.json").read_text())
    settings = json.loads((folder / "gate.json").read_text())
    data = np.asarray(settings["open_pattern"], int)
    q, mu = baseline.plate.mount.project(baseline.job.vectors)
    pad = pad_counts(baseline.plate, q)
    nx, ny = np.array(baseline.job.size) + 2 * pad
    expected = np.tile(data, (ny, nx))
    readback = np.zeros_like(expected)
    root = ET.parse(folder / "gate.svg").getroot()
    group = root.find("{*}g[@id='openings']")
    for r in group:
        x, y, w, h = np.rint(
            (np.array([float(r.get(k)) for k in ["x", "y", "width", "height"]]) - [4, 4, 0, 0])
            / baseline.plate.feature
        ).astype(int)
        readback[y : y + h, x : x + w] += 1
    assert np.array_equal(readback, expected)
    names = [
        ("front", settings["distance_mm"]),
        ("rear", baseline.plate.gap - settings["distance_mm"]),
    ]
    solids = {
        part: mesh(
            folder / ("spacer-" + part + ".stl"),
            nx * baseline.plate.pitch + 8,
            ny * baseline.plate.pitch + 8,
            gap,
        )
        for part, gap in names
    }
    return dict(tiles=expected.size, clear_tiles=expected.sum(), spacers=solids)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT / "editions")
    p.add_argument("--viewer", type=Path, default=ROOT / "Sunpost.html")
    p.add_argument("--rattle", type=Path)
    p.add_argument("--runner", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    cmd = None
    if a.rattle:
        cmd = ([str(a.runner.resolve())] if a.runner else []) + [str(a.rattle.resolve())]
    results = certify(a.root, a.viewer, cmd)
    if (a.root / "filter").exists():
        results["filter"] = filter_check(a.root / "filter", read(a.root / "atlantic"))
    a.out.write_text(json_text(results))
