"""Independent, PDF-first readback of each annual positive.

Decode the filled quadrilaterals in physical millimetres, without importing
the print generator. Compare the SVG polygons and all image bits to the PDF.
"""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from pypdf import PdfReader

from sunpost.project import json_text


def pdf_page(page, dims):
    if page.rotation != 0 or page.user_unit != 1 or page.cropbox != page.mediabox:
        raise ValueError("Unexpected page rotation, user unit or crop")
    if page.get("/Annots") or page.get("/Group"):
        raise ValueError("Unexpected page overlay")
    size = np.array(page.mediabox, dtype=float) / 72 * 25.4
    offset = (size[2:] - dims) / 2
    if np.min(offset) < 5.99 or np.any(abs(size[:2]) > 0.0002):
        raise ValueError("Invalid print margins")
    color = None
    panels = 0
    matrix = 0
    poly = None
    vertices = []
    for args, op in page.get_contents().operations:
        if op == b"cm":
            if list(args) != [1, 0, 0, 1, 0, 0]:
                raise ValueError("Unexpected page transform")
            matrix += 1
        elif op == b"rg":
            color = tuple(args)
        elif op == b"re":
            if (
                color != (0, 0, 0)
                or panels
                or not np.allclose(
                    np.array(args, float) * 25.4 / 72, np.r_[offset, dims], rtol=0, atol=0.00025
                )
            ):
                raise ValueError("Black panel position or dimensions changed")
            panels += 1
            poly = "black"
        elif op == b"m":
            if color != (1, 1, 1) or panels != 1 or poly is not None:
                raise ValueError("Window path or colour changed")
            poly = [args]
        elif op == b"l":
            poly.append(args)
        elif op == b"h":
            if len(poly) != 4:
                raise ValueError("Expected exactly four vertices")
        elif op == b"f*":
            if isinstance(poly, list):
                if len(poly) != 4:
                    raise ValueError("Expected a quadrilateral")
                q = np.array(poly, float) * 25.4 / 72 - offset
                q[:, 1] = dims[1] - q[:, 1]
                vertices.append(q)
            elif poly != "black":
                raise ValueError("Unrecognized fill")
            poly = None
        elif op == b"Tm":
            y = float(args[-1]) * 25.4 / 72
            if offset[1] - 1 < y < offset[1] + dims[1] + 1:
                raise ValueError("Text overlaps the film")
        elif op not in (b"BT", b"Tf", b"TL", b"ET", b"n", b"Tj", b"T*"):
            raise ValueError(f"Unrecognized PDF operation {op!r}")
    if matrix != 1 or panels != 1 or poly is not None:
        raise ValueError("Incomplete display")
    return np.array(vertices), size[2:]


def masks(folder):
    folder = Path(folder)
    plan = json.loads((folder / "plan.json").read_bytes())
    source = folder / "film-pair.pdf"
    reader = PdfReader(source)
    assert len(reader.pages) == 2
    f = np.array([[list(row) for row in frame] for frame in plan["words"]], dtype=int)
    K, H, W = f.shape
    cut = plan["cell"]
    pitch = np.array(cut["pitch_um"]) / 1000
    dims = pitch * [W, H] + 20
    assert np.allclose(dims, np.asarray(plan["dimensions_nm"]) / 1e6)
    centres = np.array([[x + 0.5, y + 0.5] for y in range(H) for x in range(W)]) * pitch + 10
    result = dict(film_sha256=sha256(source.read_bytes()).hexdigest(), size_mm=dims)
    for i, role in enumerate(["entrance", "code"]):
        q, size = pdf_page(reader.pages[i], dims)
        xml = ET.fromstring((folder / (role + ".svg")).read_bytes())
        assert np.allclose(
            [float(xml.attrib[a][:-2]) for a in ["width", "height"]], dims, rtol=0, atol=1e-6
        )
        coords = (
            np.array(
                [
                    [[int(s) for s in pair.split(",")] for pair in x.get("points").split()]
                    for x in list(xml)[1:]
                ],
                float,
            )
            / 1e6
        )
        discrepancy = float(np.max(np.abs(coords - q)))
        assert discrepancy < 0.00025
        centers = q.mean(1)
        dots = q[np.all((centers >= 10) & (centers <= dims - 10), axis=1)]
        marks = q[~np.all((centers >= 10) & (centers <= dims - 10), axis=1)]
        assert len(marks) == 10
        if i == 0:
            dots[:, :, 0] = dims[0] - dots[:, :, 0]
            assert len(dots) == W * H
            assert np.allclose(dots.mean(1), centres, rtol=0, atol=0.00025)
            assert np.allclose(
                np.ptp(dots, axis=1), np.array(cut["half_um"]) * 0.002, rtol=0, atol=0.0005
            )
            marks[:, :, 0] = dims[0] - marks[:, :, 0]
            first = marks
        else:
            assert np.allclose(first, marks, atol=0.0005, rtol=0)
            # Intersect two horizontal lines inside the code with printed edges.
            # The witnesses are deliberately far from all sloping seams.
            recovered = np.zeros_like(f)
            X, Y = np.asarray(cut["extent_um"]) / 1000
            for j, (mx, my) in enumerate(centres):
                exposed = dots[np.all(abs(dots.mean(1) - [mx, my]) < pitch / 2, axis=1)]
                for band, sign in enumerate((1, -1)):
                    y = my + sign * 0.5 * Y
                    test_x = np.array([-X] + [c / 1e6 + s * Y / 2000 for c, s in cut["cuts"]] + [X])
                    addresses = mx + (test_x[1:] + test_x[:-1]) / 2
                    for p in exposed:
                        loc = []
                        for (a, b), (u, v) in zip(p, np.roll(p, -1, axis=0)):
                            if (b > y) != (v > y):
                                loc.append(a + (u - a) * (y - b) / (v - b))
                        if loc:
                            assert len(loc) == 2
                            recovered[band * (K // 2) : (band + 1) * (K // 2), j // W, j % W] += (
                                addresses > min(loc)
                            ) & (addresses < max(loc))
            if not np.array_equal(recovered, f):
                raise ValueError("The PDF fails binary readback")
            result["decoded_bits"] = int(recovered.size)
        result[role] = dict(
            page_mm=size,
            windows=len(dots),
            register_marks=len(marks),
            max_svg_delta_um=1000 * discrepancy,
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = masks(args.folder)
    with args.out.open("x", encoding="utf-8") as dest:
        dest.write(json_text(result))
    print(result)
