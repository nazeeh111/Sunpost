import json
import struct
from collections import Counter
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from pypdf import PdfReader

from sunpost.bundle import fingerprints, read, save, verify
from sunpost.fabricate import from_svg, layout, rectangles, ring_dxf, ring_stl, supports


def test_exact_cover():
    rng = np.random.default_rng(0)
    for density in [0, 0.01, 0.5, 0.9, 1]:
        for size in [(1, 1), (4, 9), (10, 7), (13, 15)]:
            plane = rng.random(size) < density
            check = np.zeros(size, dtype=int)
            for x, y, w, h in rectangles(plane, 1, 0, 0):
                check[y : y + h, x : x + w] += 1
            assert np.array_equal(check, plane)


def test_solid(small):
    L = layout(small)
    p = small.plate
    file = ring_stl(L, p.gap)
    n = struct.unpack_from("<I", file, 80)[0]
    assert len(file) == 84 + n * 50
    volume = 0.0
    directed = Counter()
    for i in range(n):
        points = np.array(struct.unpack_from("<12fH", file, 84 + 50 * i)[:-1]).reshape(4, 3)
        normal, a, b, c = points
        assert np.dot(np.cross(b - a, c - a), normal) > 0
        volume += np.dot(a, np.cross(b, c)) / 6
        for x, y in [(a, b), (b, c), (c, a)]:
            directed[tuple(x), tuple(y)] += 1
    assert all(count == 1 and directed[y, x] == 1 for (x, y), count in directed.items())
    target = (L.width * L.height - (L.width - 2 * L.wall) * (L.height - 2 * L.wall)) * p.gap
    assert volume == pytest.approx(target, rel=1e-6)
    dxf = ring_dxf(L)
    assert dxf.count("LWPOLYLINE") == 2 and dxf.count("70\n1\n") == 2
    assert "$INSUNITS\n70\n4" in dxf
    support = supports(L, p)
    assert np.allclose((support - support.mean(0)) @ p.mount.basis()[2], 0)
    assert np.isclose(support[:, 2].min(), 150.0)


def pdf_rects(page):
    return (
        np.asarray(
            [[float(n) for n in args] for args, op in page.get_contents().operations if op == b"re"]
        )
        * 25.4
        / 72
    )


def test_pdf_svg_and_reflection(tmp_path, small):
    path = save(small, tmp_path / "kit")
    doc = PdfReader(path / "fabrication/film-pair.pdf")
    assert len(doc.pages) == 2
    L = layout(small)
    for i, page in enumerate(doc.pages):
        a = pdf_rects(page)
        # Opposed inks. Invert PDF bottom-left coordinates, then reflect rear exactly once.
        w, h = float(page.mediabox.width) * 25.4 / 72, float(page.mediabox.height) * 25.4 / 72
        assert (w, h) == pytest.approx((210, 297), abs=0.0001)
        x0, y0, dx, dy = a[0]
        assert np.allclose([x0 + dx / 2, y0 + dy / 2], [w / 2, h / 2], atol=0.0002)
        openings = a[1:-9].copy()
        openings[:, 0] -= x0
        openings[:, 1] = y0 + dy - openings[:, 1] - openings[:, 3]
        if i:
            openings[:, 0] = dx - openings[:, 0] - openings[:, 2]
        assert np.allclose(openings, L.front if not i else L.rear, rtol=0, atol=0.0002)
    assert np.array_equal(from_svg(path / "fabrication", small).raster(), small.mask.raster())
    assert verify(path)["recomputed"]
    assert read(path).stats["meets"]
    before = fingerprints(path)
    with pytest.raises(FileExistsError):
        save(small, path)
    assert fingerprints(path) == before


def test_detect_changed_art_even_after_manifest_rewritten(tmp_path, small):
    path = save(small, tmp_path / "kit")
    f = path / "fabrication/rear.svg"
    root = ET.fromstring(f.read_bytes())
    group = root.find("{*}g[@id='openings']")
    group.remove(group[0])
    f.write_bytes(ET.tostring(root))
    with pytest.raises(ValueError, match="changed"):
        verify(path)
    (path / "sha256.json").write_text(json.dumps(fingerprints(path)))
    with pytest.raises(ValueError, match="printed|fil[m]|Artwork"):
        verify(path)


def test_no_incomplete(tmp_path):
    with pytest.raises(ValueError, match="completed"):
        verify(tmp_path)
    (tmp_path / "sha256.json").write_text("{}")
    with pytest.raises(ValueError, match="Incomplete"):
        verify(tmp_path)


@pytest.mark.parametrize(
    "element,attr,replacement",
    [
        ("{*}g[@id='openings']", "transform", "translate(0.2 0)"),
        ("{*}g[@id='openings']/{*}rect", "fill", "black"),
        ("{*}rect[@id='field']", "width", "1"),
        ("{*}g[@id='openings']/{*}rect", "style", "display:none"),
        ("{*}g[@id='registration']/{*}rect", "x", "5.2"),
    ],
)
def test_readback_rejects_svg_rendering_changes(small, element, attr, replacement, tmp_path):
    from sunpost.fabricate import art_svg

    L = layout(small)
    (tmp_path / "front.svg").write_text(art_svg(L, True))
    rear = ET.fromstring(art_svg(L, False))
    rear.find(element).set(attr, replacement)
    (tmp_path / "rear.svg").write_bytes(ET.tostring(rear))
    with pytest.raises(ValueError, match="[Ff]ilm"):
        from_svg(tmp_path, small)
