"""Independent geometric integration of the two SVG drawings from Sunpost.html.

Usage: python tools/check_original.py /path/to/Sunpost.html [--out studies/original.json]
Requires Node 18+. The file is matched by digest before evaluating its inline script.
"""

import argparse
import hashlib
import json
import subprocess
from datetime import timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from scipy.spatial import cKDTree

from sunpost.project import json_text
from sunpost.solar import Site, instant, solar

LOCATIONS = (
    Site("Amman", 31.95, 35.93, "Asia/Amman"),
    Site("Blacksburg", 37.23, -80.41, "America/New_York"),
)
CENTRES = list(range(-56, 64, 16))


def extract(path):
    script = Path(__file__).with_name("original.cjs")
    return json.loads(subprocess.check_output(["node", str(script), str(path)]))


def shapes(svg):
    root = ET.fromstring(svg)
    assert root.get("viewBox") == "0 0 297 210"
    base = root.find("{*}rect")
    background = np.array([float(base.attrib[k]) for k in ["x", "y", "width", "height"]])
    shapes = np.array(
        [
            [float(r.get(t)) for t in ("x", "y", "width", "height")]
            for r in root.findall(".//{*}g[@fill='white']/{*}rect")
        ]
    )
    assert np.all(shapes[:, :2] >= background[:2])
    assert np.all(shapes[:, :2] + shapes[:, 2:] <= background[:2] + background[2:])
    return shapes


def local_from_equatorial(phi, minutes, declination=0):
    """Rotate from equatorial axes to east, south, up. Positive H after transit."""
    p, h, d = np.deg2rad([phi, minutes / 4, declination])
    basis = np.array([[0, -1, 0], [np.sin(p), 0, -np.cos(p)], [np.cos(p), 0, np.sin(p)]])
    v = np.array([np.cos(d) * np.cos(h), np.cos(d) * np.sin(h), np.sin(d)])
    return basis @ v


def disk(v, radius, order):
    """Product Gauss quadrature, using uniform solid angle over a spherical cap."""
    x, w = np.polynomial.legendre.leggauss(order)
    angles = (np.arange(4 * order) + 0.37) * np.pi / (2 * order)
    mu = 1 - (1 + x[:, None]) * np.sin(np.deg2rad(radius) / 2) ** 2
    rm = np.sqrt(1 - mu**2)
    e1 = np.cross(v, [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(v, e1)
    ring = np.cos(angles)[:, None] * e1 + np.sin(angles)[:, None] * e2
    samples = mu[:, :, None] * v + rm[:, :, None] * ring
    proj = 10 * samples[:, :, :2] / samples[:, :, 2, None]
    return proj.reshape(-1, 2), np.repeat(w / 2 / len(angles), len(angles))


class Direct:
    def __init__(self, data):
        a = shapes(data["back"])
        # Discover the screen order from the drawing, ignoring the JS aperture indices.
        self.a = a[np.lexsort((a[:, 1], -a[:, 0]))]
        self.f = shapes(data["front"])
        self.fc = self.f[:, :2] + self.f[:, 2:] / 2
        self.ac = self.a[:, :2] + self.a[:, 2:] / 2
        self.tree = cKDTree(self.fc)
        assert len(a) == 1728 and np.allclose(self.a[:, 2:], [0.30, 0.40])
        assert np.allclose(np.diff(np.unique(self.ac[:, 0])), 8.0)
        assert np.allclose(np.diff(self.ac[:54, 1]), 8 / 3, atol=0.00002)
        i, j = self.tree.query_pairs(r=1.6, output_type="ndarray").T
        overlaps = (self.f[i, 2:] + self.f[j, 2:]) / 2 - abs(self.fc[i] - self.fc[j])
        # Serialized SVG dimensions can differ by 10 nm at nominal shared edges.
        self.max_overlap_mm = float(np.maximum(0, overlaps.min(axis=1)).max())
        assert self.max_overlap_mm < 1.1e-5
        # Combine touching or overlapping spans in a scanline. Otherwise serialization
        # can count a 10 nm strip twice. Keep true gaps, including microscopic ones.
        self.original_count = len(self.f)
        union = []
        for x, y, w, h in sorted(self.f.tolist(), key=lambda rec: (rec[1], rec[0])):
            if (
                union
                and union[-1][1] == y
                and union[-1][3] == h
                and x <= union[-1][0] + union[-1][2] + 1e-12
            ):
                union[-1][2] = max(union[-1][2], x + w - union[-1][0])
            else:
                union.append([x, y, w, h])
        self.f = np.array(union)
        self.fc = self.f[:, :2] + self.f[:, 2:] / 2
        self.tree = cKDTree(self.fc)

    def read(self, direction, dx=0.0, dy=0.0, radius=0.2665, order=12):
        offsets, weights = disk(direction, radius, order)
        offsets -= [dx, dy]
        # Broad phase by spatial tree with conservative radius. No latitude,
        # source-row or aperture-family binning from the original renderer.
        mean = offsets.mean(axis=0)
        margin = np.linalg.norm(offsets - mean, axis=1).max()
        reach = np.linalg.norm((self.f[:, 2:].max(axis=0) + self.a[:, 2:].max(axis=0)) / 2)
        pairs = cKDTree(self.ac + mean).sparse_distance_matrix(
            self.tree, reach + margin, output_type="coo_matrix"
        )
        i, j = pairs.row, pairs.col
        # Group only identical translations after SVG rounding. Each rectangle
        # overlap is the integral of its indicator function over the shifted hole.
        pair = np.column_stack([self.f[j, :2] - self.a[i, :2], self.f[j, 2:]])
        close = (
            np.abs(pair[:, :2] + pair[:, 2:] / 2 - self.a[i, 2:] / 2 - mean)
            <= (pair[:, 2:] + self.a[i, 2:]) / 2 + margin
        ).all(axis=1)
        pair = pair[close]
        i = i[close]
        relative, inv = np.unique(np.round(pair, 7), axis=0, return_inverse=True)
        lo = relative[:, None, :2]
        hi = lo + relative[:, None, 2:]
        span = np.maximum(0, np.minimum(hi, offsets + [0.3, 0.4]) - np.maximum(lo, offsets))
        areas = np.prod(span, axis=2) @ weights
        v = np.bincount(i, areas[inv.reshape(-1)], minlength=len(self.a)) / 0.12
        return v.reshape(32, 18, 3).mean(axis=2).T.ravel()

    def sweep(self, params, order=12):
        dx, dy, d = params
        return np.array(
            [
                self.read(local_from_equatorial(site.lat, t, d), dx, dy, order=order)
                for site in LOCATIONS
                for t in CENTRES
            ]
        )


def time_at_hour_angle(site, date, minutes):
    """Find actual UTC for the requested geometric hour angle by bracketing transit."""
    start = instant(date + "T12:00Z") - timedelta(hours=site.lon / 15)
    lo, hi = -4.0, 4.0
    for _ in range(32):
        mid = (lo + hi) / 2
        when = start + timedelta(hours=mid)
        s = solar(site, when)
        p = np.deg2rad(site.lat)
        a, e = np.deg2rad([s.az, s.geometric_el])
        h = np.arctan2(
            -np.sin(a) * np.cos(e), np.sin(e) * np.cos(p) - np.cos(a) * np.cos(e) * np.sin(p)
        )
        if np.rad2deg(h) * 4 < minutes:
            lo = mid
        else:
            hi = mid
    return when.replace(microsecond=0)


def scores(a, y):
    diff = (a > 0.5) != y
    return dict(
        exact_frames=int((~diff.any(axis=1)).sum()),
        wrong_pixels=int(diff.sum()),
        min_on=float(a[y].min()),
        max_off=float(a[~y].max()),
        mae=float(abs(a - y).mean()),
    )


def check(path):
    raw = extract(path)
    engine = Direct(raw)
    y = np.array(raw["targets"], bool)
    report = dict(
        input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        source_readout=raw["ui"],
        apertures=len(engine.a),
        windows=engine.original_count,
        union_rectangles=len(engine.f),
        max_svg_shared_edge_overlap_mm=engine.max_overlap_mm,
        geometric_fill=float(engine.a[:, 2:].prod(axis=1).sum() / (32 * 18 * 8 * 8)),
        row_separation_mm=float(np.diff(10 * np.tan(np.deg2rad([s.lat for s in LOCATIONS])))[0]),
        cases=[],
        dated=[],
        assumed_sites=[vars(s) for s in LOCATIONS],
    )
    for case in raw["tests"]:
        pred = engine.sweep(case["params"])
        js = np.asarray(case["frames"])
        entry = dict(
            shift_x_y_mm_and_dec_deg=case["params"],
            js=scores(js, y),
            independent=scores(pred, y),
            max_delta=float(abs(pred - js).max()),
        )
        report["cases"].append(entry)
    t = np.array(
        [
            [
                engine.read(local_from_equatorial(s.lat, m))
                for m in [-64, -51, -48, -16, 0, 3, 16, 48, 61, 64]
            ]
            for s in LOCATIONS
        ]
    )
    report["transition_max_delta"] = float(np.max(abs(t - raw["transitions"])))
    report["transition_refinement_max_delta"] = max(
        float(np.max(abs(engine.read(local_from_equatorial(s.lat, m), order=24) - t[i, j])))
        for i, s in enumerate(LOCATIONS)
        for j, m in enumerate([-64, -51, -48, -16, 0, 3, 16, 48, 61, 64])
    )
    for date in ("2027-03-20", "2027-03-23", "2027-03-26", "2027-04-01", "2027-06-21"):
        times = []
        lv = []
        for site in LOCATIONS:
            for m in CENTRES:
                dt = time_at_hour_angle(site, date, m)
                times.append(dt.isoformat())
                s = solar(site, dt)
                lv.append(engine.read(s.vector * [1, -1, 1], radius=s.radius))
        report["dated"].append(dict(date=date, utc=times, **scores(np.array(lv), y)))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    data = check(args.input)
    text = json_text(data)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
