"""Independent ray, convergence and geometry checks of the optional screen insert."""

import argparse
import json
import struct
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.stats import qmc

from sunpost.bundle import fingerprints, read, verify
from sunpost.mixer import Mixer, analyze, center, contact, exit_map, transport, verdict
from sunpost.project import json_text


def ray_check(plate, mixer, subscript, *, power=20, seed=2081):
    """Independent cosine-law directions and specular reflection by unfolding.

    Draw a uniform point on the emitting tile, then a uniform direction cosine
    on the projected unit disk. Follow the straight ray until it crosses the
    exit. Grid crossings are bounces. Return actual surviving power by tile.
    """
    n = mixer.clear(plate)
    u = qmc.Sobol(d=4, scramble=True, seed=seed).random_base2(power)
    source = u[:, :2] + np.array([subscript % n, subscript // n])
    heading = 2 * np.pi * u[:, 2]
    slopes = np.sqrt(u[:, 3] / (1 - u[:, 3]))[:, None] * np.column_stack(
        [np.cos(heading), np.sin(heading)]
    )
    pos = source + slopes * mixer.height / plate.feature
    cell = np.floor(pos / n).astype(int)
    hit = np.floor(pos).astype(int) % (2 * n)
    landed = np.minimum(hit, 2 * n - 1 - hit)
    score = mixer.reflectance ** np.abs(cell).sum(axis=1)
    result = np.bincount(landed[:, 1] * n + landed[:, 0], weights=score, minlength=n * n)
    return result / len(u)


def geometry(path, d, mixer):
    p = d.plate
    w, h = d.job.size
    n = w * h
    wall = 2 * mixer.rim * p.feature
    opening = p.pitch - wall
    ext = [w * p.pitch + wall, h * p.pitch + wall, mixer.height]
    area = ext[0] * ext[1] - n * opening**2
    # Parse the closed contours in DXF and check the walls and openings.
    lines = (path / "wells.dxf").read_text().splitlines()
    tags = list(zip(lines[::2], lines[1::2]))
    assert tags.count(("0", "LWPOLYLINE")) == n + 1
    assert tags.count(("70", "1")) == n + 1 and ("70", "4") in tags
    V = np.array([float(val) for tag, val in tags if tag in ("10", "20")]).reshape(-1, 4, 2)
    assert np.allclose(V[-1].max(0), ext[:2])
    assert np.allclose(np.ptp(V[:-1], axis=1), opening)
    centers = V[:-1].mean(1).reshape(h, w, 2)
    Y, X = np.indices((h, w))
    assert np.allclose(centers, (np.stack((X, Y), axis=2) + 0.5) * p.pitch + wall / 2)
    # Independent oriented edge and volume tests on the solid.
    raw = (path / "wells.stl").read_bytes()
    m = struct.unpack_from("<I", raw, 80)[0]
    assert len(raw) == 84 + 50 * m
    tris = np.frombuffer(raw[84:], dtype=[("vec", "<f4", (4, 3)), ("attr", "<u2")])["vec"].astype(
        float
    )
    normal, a, b, c = tris.transpose(1, 0, 2)
    det = np.einsum("ij,ij->i", normal, np.cross(b - a, c - a))
    assert (det > 0).all() and np.allclose(np.linalg.norm(normal, axis=1), 1.0)
    volume = float(np.einsum("ij,ij->", a, np.cross(b, c)) / 6)
    assert np.isclose(area * ext[2], volume, rtol=1e-5)
    vertices, index = np.unique(tris[:, 1:].reshape(-1, 3), axis=0, return_inverse=True)
    assert np.allclose(np.ptp(vertices, axis=0), ext)
    index = index.reshape(-1, 3)
    edges = Counter(zip(index.ravel(), np.roll(index, -1, axis=1).ravel()))
    assert all(count == 1 and edges[y, x] == 1 for (x, y), count in edges.items())
    chi = len(vertices) - len(edges) // 2 + m
    assert chi == 2 - 2 * n
    return dict(
        size_mm=ext,
        bores=n,
        triangles=m,
        vertices=len(vertices),
        euler_characteristic=chi,
        volume_mm3=volume,
        analytical_mm3=area * ext[2],
    )


def check(path, d, *, power=20):
    report = json.loads((path / "mixer.json").read_text())
    assert fingerprints(path) == json.loads((path / "sha256.json").read_text())
    import hashlib

    assert (
        report["source"]["rear_bitmap_sha256"]
        == hashlib.sha256(d.mask.raster().tobytes()).hexdigest()
    )
    geom = report["selected"]["model"]
    m = Mixer(**{k: geom[k] for k in ["rim", "reflectance", "height", "exit_transmit"]})
    p = d.plate
    built = geometry(path, d, m)
    print("solid", built, flush=True)
    n = m.clear(p)
    base, tail = transport(p, m)
    refine, fine_tail = transport(p, m, images=56, order=10)
    assert np.allclose(base, base.T, rtol=1e-10, atol=1e-12)
    assert np.min(base) >= 0 and base.sum(0).max() < 1
    rows = []
    for sub in (0, n * (n // 2) + n // 2, (n - 1) * n + n // 4):
        rays = ray_check(p, m, sub, power=power)
        comparison = refine[:, sub]
        rows.append(
            dict(
                source=sub,
                power_from_rays=rays.sum(),
                power_from_transfer=comparison.sum(),
                absolute_power_difference=abs(rays.sum() - comparison.sum()),
                normalized_tv=abs(rays / rays.sum() - comparison / comparison.sum()).sum() / 2,
            )
        )
        print(rows[-1], flush=True)
    assert max(r["absolute_power_difference"] for r in rows) < 0.001
    assert max(r["normalized_tv"] for r in rows) < 0.025
    selected = analyze(d, m, images=56, order=10)
    sweeps = []
    for mirror in [0.6, 0.75, 0.85, 0.90, 0.92, 0.96, 0.99]:
        obj = replace(m, reflectance=mirror)
        sweeps.append(analyze(d, obj, images=36, order=8))
    shift = []
    for dx in [-0.5, 0, 0.5]:
        for dy in [-0.5, 0, 0.5]:
            xy = np.array([dx, dy]) * p.feature
            shift.append(
                dict(shift_mm=xy, result=verdict(d, m, refine.sum(0), expected=True, shift=xy))
            )
    checks = []
    for idx in range(len(d.job.events)):
        on = np.argwhere(d.job.targets[idx] == 1)
        if not len(on):
            continue
        y, x = on[len(on) // 2]
        entry = contact(d, idx, (x, y))
        out = exit_map(p, m, refine, entry)
        interior = center(p, m, out)
        checks.append(
            dict(
                event=idx + 1,
                x=x + 1,
                y=y + 1,
                before_peak_to_mean=entry.max() / entry.mean(),
                after_peak_to_mean=out.max() / out.mean(),
                interior_min_to_max=interior.min() / interior.max(),
                efficiency=out.mean() / entry.mean(),
            )
        )
    return dict(
        geometry=built,
        model=m.dimensions(p),
        rays_per_case=2**power,
        sobol_seed=2081,
        ray_comparisons=rows,
        image_tail=tail,
        fine_image_tail=fine_tail,
        max_column_l1_change=float(abs(refine - base).sum(0).max()),
        fine=selected,
        wall_sweep=sweeps,
        grid_registration=shift,
        lit_examples=checks,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("insert", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    verify(a.edition, deep=False)
    with a.out.open("x") as f:
        f.write(json_text(check(a.insert, read(a.edition))))
