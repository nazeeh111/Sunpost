"""Decode two cut formats. Independently solve a diffuse enclosure by surface patches.

The reference solver evaluates exact polygon-to-point projected solid angles
and a separate quadrature for the circular port. Interior reflected exitance
is held constant over each patch. The simulation resolves spatial variation
at the screen and checks the conservative allowance from tools/hood.py.
"""

from __future__ import annotations

import argparse
import csv
import json
from hashlib import sha256
from math import pi
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

from sunpost.bundle import fingerprints
from sunpost.project import json_text


def dxf(raw):
    lines = raw.splitlines()
    if len(lines) % 2:
        raise ValueError("Expected pairs")
    vals = [(int(code), v) for code, v in zip(lines[::2], lines[1::2])]
    if vals[vals.index((9, "$INSUNITS")) + 1] != (70, "4"):
        raise ValueError("Expected millimetres")
    end = vals.index((0, "ENDSEC"), vals.index((2, "ENTITIES")))
    chunks = []
    for code, value in vals[vals.index((2, "ENTITIES")) + 1 : end]:
        if code == 0:
            chunks.append([value, {}])
        else:
            chunks[-1][1].setdefault(code, []).append(value)
    rect = []
    disk = []
    for kind, fields in chunks:
        if kind == "CIRCLE" and fields[8] == ["INNER"]:
            disk.append([float(fields[n][0]) for n in (10, 20, 40)])
            continue
        if kind != "LWPOLYLINE" or fields[90] != ["4"] or fields[70] != ["1"]:
            raise ValueError("Unexpected geometry")
        P = np.array([fields[10], fields[20]], float).T
        X, Y = P.min(0)
        W, H = np.ptp(P, axis=0)
        steps = np.diff(P, axis=0, append=P[:1])
        assert len(set(map(tuple, P))) == 4 and min(W, H) > 0
        assert np.all(np.count_nonzero(steps, axis=1) == 1)
        rect.append((fields[8][0], (X, Y, W, H)))
    if len(disk) != 1 or len(rect) != 7:
        raise ValueError("Incorrect feature count")
    return rect, disk[0]


def decode(folder):
    manifest = json.loads((folder / "sha256.json").read_text())
    if fingerprints(folder) != manifest:
        raise ValueError("A drawing has changed")
    X = ElementTree.fromstring((folder / "panels.svg").read_bytes())
    assert X.attrib == dict(width="1220mm", height="915mm", viewBox="0 0 1220 915")
    rest = list(X)
    assert len(rest) == 9 and rest[0].tag.endswith("}title")
    port = []
    rectangles = {}
    for el in rest[1:]:
        a = el.attrib
        assert a["fill"] == "none" and a["stroke"] == "black" and a["stroke-width"] == ".1"
        if el.tag.endswith("}circle"):
            assert set(a) == {"cx", "cy", "r", "id", "fill", "stroke", "stroke-width"}
            port.append([float(a[k]) for k in ("cx", "cy", "r")])
        else:
            assert el.tag.endswith("}rect") and set(a) == {
                "id",
                "x",
                "y",
                "width",
                "height",
                "fill",
                "stroke",
                "stroke-width",
            }
            rectangles[a["id"]] = [float(a[k]) for k in ("x", "y", "width", "height")]
    assert set(rectangles) == set("ABCDEF") | {"Window"} and len(port) == 1
    contours, hole = dxf((folder / "panels.dxf").read_text())
    for key, (x, y, w, h) in rectangles.items():
        layer = "INNER" if key == "Window" else "OUTER"
        candidates = [
            v
            for name, v in contours
            if layer == name and np.allclose(v, [x, 915 - y - h, w, h], rtol=0, atol=1e-9)
        ]
        if len(candidates) != 1:
            raise ValueError("Cut mismatch")
    x, y, r = port[0]
    assert np.allclose(hole, [x, 915 - y, r], rtol=0, atol=1e-9)
    with (folder / "parts.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 6 and {row["panel"] for row in rows} == set("ABCDEF")
    gaps = []
    for i, row in enumerate(rows):
        left, top, w, h = rectangles[row["panel"]]
        assert [w, h, 3] == [float(row[name]) for name in ("width_mm", "height_mm", "thickness_mm")]
        gaps.extend([left, top, 1220 - left - w, 915 - top - h])
        for other in rows[:i]:
            u, v, a, b = rectangles[other["panel"]]
            gaps.append(max(u - left - w, left - u - a, v - top - h, top - v - b))
    assert min(gaps) >= 7

    def size(key):
        return rectangles[key][2:]

    assert size("A") == size("B") and size("C") == size("D") and size("E") == size("F")
    assert size("A")[0] == size("C")[0]
    depth, width = size("A")
    height = size("C")[1]
    assert size("E") == [width, height + 6]
    aperture = np.asarray(rectangles["Window"])
    collar = np.asarray(rectangles["E"])
    assert np.allclose(aperture[:2] + aperture[2:] / 2, collar[:2] + collar[2:] / 2)
    assert np.allclose(aperture[2:] - 2, [272.6, 184.4])
    left, top, a, b = rectangles["F"]
    assert x == left + a / 2 and r == 5
    return dict(
        width=width - 6,
        height=height,
        depth=depth,
        port_y=y - top - b / 2,
        radius=r,
        min_stock_gap=min(gaps),
        dxf=manifest["panels.dxf"],
        svg=manifest["panels.svg"],
    )


def patches(box, nx, ny, step):
    half = np.array([box["width"] / 2, box["height"] / 2, box["depth"] / 2])
    y = box["port_y"]
    corners = []
    normals = []
    faces = []

    def add(axis, side, i, j, xs, ys):
        for a, b in zip(xs, xs[1:]):
            for c, d in zip(ys, ys[1:]):
                q = np.zeros((4, 3))
                q[:, axis] = side * half[axis]
                q[:, i] = [a, b, b, a]
                q[:, j] = [c, c, d, d]
                n = np.zeros(3)
                n[axis] = -side
                corners.append(q)
                normals.append(n)
                faces.append((axis, side))

    # The screen is centered on the z-minus plane. Surround it by
    # a flush opaque frame with four patches. No screen is on a side.
    w, h = 117.6, 73.5
    add(2, -1, 0, 1, np.linspace(-w, w, nx + 1), np.linspace(-h, h, ny + 1))
    for sign in (1, -1):
        add(2, -1, 0, 1, sorted([sign * w, sign * half[0]]), [-half[1], half[1]])
        add(2, -1, 0, 1, [-w, w], sorted([sign * h, sign * half[1]]))

    def line(i):
        return np.linspace(-half[i], half[i], int(np.ceil(2 * half[i] / step)) + 1)

    for sign in (1, -1):
        add(0, sign, 1, 2, line(1), line(2))
        add(1, sign, 2, 0, line(2), line(0))
    # Keep a single square of the cap around the port, wholly enclosing it.
    a = box["radius"] + 1.0

    def split(i, center):
        return np.r_[
            np.linspace(-half[i], center - a, int(np.ceil((half[i] + center - a) / step)) + 1),
            np.linspace(center + a, half[i], int(np.ceil((half[i] - center - a) / step)) + 1),
        ]

    add(2, 1, 0, 1, split(0, 0.0), split(1, y))
    Q = np.array(corners)
    ids = np.array([2 * i + int(sign > 0) for i, sign in faces])
    port = np.where((ids == 5) & (abs(Q.mean(1)[:, 0]) < 1e-8) & (abs(Q.mean(1)[:, 1] - y) < 1e-8))[
        0
    ]
    assert len(port) == 1
    return Q, np.array(normals), ids, int(port[0])


def polygon(receivers, normal, corners):
    """Projected solid angle / pi, oriented rectangles wholly in front."""
    area = np.zeros((len(receivers), len(corners)))
    a = corners[None, 0 : len(corners), 0] - receivers[:, None, :]
    for j in (1, 2, 3, 0):
        b = corners[None, :, j] - receivers[:, None, :]
        u = np.cross(a, b)
        norm = np.sqrt(np.einsum("ijk,ijk->ij", u, u))
        dot = np.einsum("ijk,ijk->ij", a, b)
        factor = np.arctan2(norm, dot) / norm
        area += factor * np.einsum("ijk,k->ij", u, normal)
        a = b
    return abs(area) / (2 * pi)


def port_view(receivers, normals, box, order):
    # Circular area integral with projection at both ends.
    t, u = np.polynomial.legendre.leggauss(order)
    a = box["radius"]
    rad = (t + 1) * a / 2
    angle = 2 * pi * (np.arange(4 * order) + 0.25) / (4 * order)
    X, Y = np.cos(angle), np.sin(angle)
    points = np.column_stack(
        [
            (rad[:, None] * X).ravel(),
            box["port_y"] + (rad[:, None] * Y).ravel(),
            np.full(len(t) * len(angle), box["depth"] / 2),
        ]
    )
    weights = np.repeat(u * rad * a / len(angle), len(angle))
    out = np.zeros(len(receivers))
    for first in range(0, len(receivers), 64):
        k = slice(first, first + 64)
        ray = points[None, :, :] - receivers[k, None, :]
        v = np.einsum("ijk,ik->ij", ray, normals[k])
        power = ray[:, :, 2] * v / np.einsum("ijk,ijk->ij", ray, ray) ** 2
        out[k] = np.einsum("ij,j->i", power, weights)
    return out


def simulate(box, data, nx, ny, step):
    corners, normals, face, port = patches(box, nx, ny, step)
    n = len(corners)
    centers = corners.mean(1)
    width, height, depth = [box[k] for k in ("width", "height", "depth")]
    area = np.linalg.norm(
        np.cross(corners[:, 1] - corners[:, 0], corners[:, 3] - corners[:, 0]), axis=1
    )
    expected = 2 * (width * height + depth * (width + height))
    if abs(area.sum() - expected) > 1e-6:
        raise ValueError("The enclosure is incomplete")
    F = np.zeros((n, n))
    for k in range(6):
        src = np.flatnonzero(face != k)
        recv = np.flatnonzero(face == k)
        for i in range(0, len(recv), 64):
            ix = recv[i : i + 64]
            F[np.ix_(ix, src)] = polygon(centers[ix], normals[ix[0]], corners[src])
    residual = abs(F.sum(1) - 1).max()
    if residual > 2e-11:
        raise ArithmeticError("Form factors fail enclosure closure")
    direct = port_view(centers, normals, box, 5)
    fine = port_view(centers, normals, box, 9)
    F[:, port] -= fine
    if min(fine.min(), F.min()) < -1e-11:
        raise ArithmeticError("Negative view factor")
    screen = slice(0, nx * ny)
    rho = np.full(n, data["assumed"]["wall_reflectance"])
    rho[screen] = data["screen"]["reflect"]
    # Solve simultaneous limiting experiments, including the light source
    # in the shade and the reflection of that light from the display itself.
    M = np.zeros((n, 3))
    M[screen, 0] = data["screen"]["exitance"]["sun"]
    M[screen, 1] = data["screen"]["exitance"]["sky"]
    E0 = fine[:, None] * data["assumed"]["exterior_pi_L"] + F @ M
    E = E0.copy()
    for j in range(32):
        previous = E
        E = E0 + F @ (rho[:, None] * E)
        diff = np.max(abs(previous - E))
        if diff <= 1.0e-10:
            break
    if diff > 1.0e-10:
        raise ArithmeticError("Iteration has not converged")
    limits = {}
    for col, name in enumerate(["sun", "sky", "dark_screen"]):
        U = E[screen, col]
        i = int(U.argmax())
        limits[name] = dict(
            minimum=U.min(), mean=U.mean(), maximum=U.max(), x_mm=centers[i, 0], y_mm=centers[i, 1]
        )
        if name != "dark_screen" and U.max() >= data["selected"]["lighting"][name]["ceiling"]:
            raise ArithmeticError("Numerical point maximum exceeds analytic bound")
    return dict(
        screen=[nx, ny],
        maximum_wall_step_mm=step,
        patches=n,
        closure=residual,
        aperture_refinement=max(abs(fine - direct)),
        port_factor_max=fine[screen].max(),
        steps=j + 1,
        iteration_residual=diff,
        scenarios=limits,
    )


def main(folder, file):
    dims = decode(folder)
    data = json.loads(file.read_bytes())
    for k in ("width", "height", "depth", "port_y"):
        assert data["selected"][k] == dims[k]
    assert data["assumed"]["port_diameter"] == dims["radius"] * 2
    rows = []
    for nx, ny, step in [(12, 6, 65), (24, 15, 45), (48, 30, 30)]:
        r = simulate(dims, data, nx, ny, step)
        rows.append(r)
        print(nx, ny, r["scenarios"]["sky"], flush=True)
    return dict(
        cut_validation=dims,
        search_sha256=sha256(file.read_bytes()).hexdigest(),
        method="Projected solid angles, constant patch exitance, receiver centers, Gauss quadrature on circular opening",
        rows=rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("hood", type=Path)
    p.add_argument("search", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Keep assertions enabled")
    if a.out.exists():
        raise FileExistsError(a.out)
    record = main(a.hood, a.search)
    with a.out.open("x") as out:
        out.write(json_text(record))
