"""Matched ink-face positives, an air spacer and a surveyed mounting template.

All numerical geometry in mm. Source coordinates are viewed from the diffuser.
The rear artwork is reflected horizontally exactly once for face-to-face assembly.
"""

import csv
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from .optics import pad_counts


def rectangles(bitmap, step=1.0, x0=0.0, y0=0.0):
    """Disjoint cover by rectangles. Join equal runs across consecutive rows."""
    active = {}
    for y, row in enumerate(bitmap):
        edges = np.flatnonzero(np.diff(row.astype(np.int8), prepend=0, append=0)).reshape(-1, 2)
        new = {}
        for a, b in edges:
            new[(a, b)] = active.pop((a, b), y)
        for (a, b), start in active.items():
            yield (x0 + a * step, y0 + start * step, (b - a) * step, (y - start) * step)
        active = new
    for (a, b), start in active.items():
        yield (x0 + a * step, y0 + start * step, (b - a) * step, (len(bitmap) - start) * step)


@dataclass
class Layout:
    width: float
    height: float
    nx: int
    ny: int
    pad: tuple
    active: tuple
    front: np.ndarray
    rear: np.ndarray
    wall: float = 3.25
    border: float = 4.0


def layout(d):
    p = d.plate
    w, h = d.job.size
    q, _ = p.mount.project(d.job.vectors)
    px, py = map(int, pad_counts(p, q))
    nx, ny = w + 2 * px, h + 2 * py
    width, height = nx * p.pitch + 8, ny * p.pitch + 8
    x0, y0 = 4 + px * p.pitch, 4 + py * p.pitch
    a = p.aperture
    holes = [
        (
            4 + (x + 0.5) * p.pitch + p.offset[0] - a / 2,
            4 + (y + 0.5) * p.pitch + p.offset[1] - a / 2,
            a,
            a,
        )
        for y in range(ny)
        for x in range(nx)
    ]
    # The outer spare row may touch the inner edge of the ring in extreme designs.
    holes = np.array(holes)
    if np.min(holes[:, :2]) < 0 or (holes[:, :2] + a > [width, height]).any():
        raise ValueError("A spare aperture lies beyond the print. Reduce pupil width or offset")
    data = np.array(list(rectangles(d.mask.raster(), p.feature, x0, y0)), dtype=float).reshape(
        -1, 4
    )
    return Layout(width, height, nx, ny, (px, py), (x0, y0, w * p.pitch, h * p.pitch), holes, data)


def ink_rectangles(L, front):
    r = (L.front if front else L.rear).copy()
    if not front:
        r[:, 0] = L.width - r[:, 0] - r[:, 2]
    return r


def _fiducials(L, front):
    """Asymmetric knockouts on the part of the border covered by the black ring."""
    marks = []
    for i, (x, y) in enumerate(
        [(1.6, 1.6), (L.width - 1.6, 1.6), (L.width - 1.6, L.height - 1.6), (1.6, L.height - 1.6)]
    ):
        marks.extend([(x - 1, y - 0.09, 2, 0.18), (x - 0.09, y - 1, 0.18, 2)])
        if i == 0:
            marks.append((x + 1.5, y - 0.3, 0.6, 0.6))
    r = np.asarray(marks)
    if not front:
        r[:, 0] = L.width - r[:, 0] - r[:, 2]
    return r


def art_svg(L, front):
    what = "Front pupils" if front else "Rear code, mirrored for printing"

    def group(name, rects):
        values = "".join(
            f'<rect x="{x:.6f}" y="{y:.6f}" width="{w:.6f}" height="{h:.6f}"/>\n'
            for x, y, w, h in rects
        )
        return f'<g id="{name}" fill="white">\n{values}</g>'

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{L.width:.6f}mm" height="{L.height:.6f}mm" viewBox="0 0 {L.width:.6f} {L.height:.6f}">
<title>Sunpost / {what} / ink side / black opaque, white clear</title>
<rect id="field" width="{L.width:.6f}" height="{L.height:.6f}" fill="black"/>
{group("openings", ink_rectangles(L, front))}
{group("registration", _fiducials(L, front))}
</svg>
"""


def from_svg(folder, d):
    """Reconstruct printed geometry from serialized rectangles. No source mask access."""
    from xml.etree import ElementTree as ET

    from .encode import Mask

    p = d.plate
    w, h = d.job.size
    px, py = map(int, pad_counts(p, p.mount.project(d.job.vectors)[0]))
    width = (w + 2 * px) * p.pitch + 8
    height = (h + 2 * py) * p.pitch + 8
    result = np.zeros((h * p.cells, w * p.cells), dtype=bool)
    for file in ["front.svg", "rear.svg"]:
        raw = (Path(folder) / file).read_text(encoding="utf-8")
        if "<!" in raw or "<?" in raw:
            raise ValueError("Unsupported film markup")
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as exc:
            raise ValueError("Malformed film SVG") from exc
        tag = "{http://www.w3.org/2000/svg}"
        if (
            root.tag != tag + "svg"
            or set(root.attrib) != {"width", "height", "viewBox"}
            or [e.tag for e in root] != [tag + "title", tag + "rect", tag + "g", tag + "g"]
            or root[0].attrib
            or len(root[0])
            or len(root[1])
        ):
            raise ValueError("Unexpected film structure or style")
        for layer, label in zip(root[2:], ("openings", "registration")):
            if layer.attrib != {"id": label, "fill": "white"}:
                raise ValueError("Unsupported film transform, style or polarity")
            if any(
                item.tag != tag + "rect"
                or len(item)
                or set(item.attrib) != {"x", "y", "width", "height"}
                for item in layer
            ):
                raise ValueError("Unsupported film shape, style or transform")
        if any(root.get(k) != f"{v:.6f}mm" for k, v in [("width", width), ("height", height)]):
            raise ValueError("Print scale changed")
        if root.get("viewBox") != f"0 0 {width:.6f} {height:.6f}":
            raise ValueError("View box changed")
        field = root.find("{*}rect[@id='field']")
        if field is None or field.attrib != {
            "id": "field",
            "width": f"{width:.6f}",
            "height": f"{height:.6f}",
            "fill": "black",
        }:
            raise ValueError("Opaque film background missing or changed")
        marks = np.array(
            [[float(r.get(k)) for k in ("x", "y", "width", "height")] for r in root[3]]
        )
        expected = _fiducials(Layout(width, height, 0, 0, (), (), None, None), file == "front.svg")
        if marks.shape != expected.shape or not np.allclose(marks, expected, rtol=0, atol=1.0e-6):
            raise ValueError("Film registration marks changed")
        group = root.find("{*}g[@id='openings']")
        if group is None or group.get("fill") != "white":
            raise ValueError("Mask polarity changed")
        a = np.array(
            [[float(item.get(k)) for k in ["x", "y", "width", "height"]] for item in group],
            dtype=float,
        ).reshape(-1, 4)
        if not np.isfinite(a).all():
            raise ValueError("Non-finite mask coordinates")
        if file == "front.svg":
            centre = a[:, :2] + a[:, 2:] / 2
            X, Y = np.meshgrid(np.arange(-px, w + px), np.arange(-py, h + py))
            ref = np.stack([X.ravel(), Y.ravel()], axis=1)
            ref = (ref + np.array([px, py]) + 0.5) * p.pitch + np.array(p.offset) + 4
            if (
                centre.shape != ref.shape
                or not np.allclose(centre, ref, atol=1.1e-6, rtol=0)
                or not np.allclose(a[:, 2:], p.aperture, atol=1.0e-6, rtol=0)
            ):
                raise ValueError("Unexpected pupil grid")
        else:
            a[:, 0] = width - a[:, 0] - a[:, 2]
            a[:, :2] -= np.array([px, py]) * p.pitch + 4
            pixel = np.rint(a / p.feature).astype(int)
            if not np.allclose(pixel * p.feature, a, atol=1.6e-6, rtol=0):
                raise ValueError("Off-grid rear opening")
            for x, y, dx, dy in pixel:
                if (
                    x < 0
                    or y < 0
                    or dx < 1
                    or dy < 1
                    or x + dx > w * p.cells
                    or y + dy > h * p.cells
                ):
                    raise ValueError("Out-of-field rear opening")
                if result[y : y + dy, x : x + dx].any():
                    raise ValueError("Overprinted rear opening")
                result[y : y + dy, x : x + dx] = True
    return Mask.from_raster(result, p.cells)


def print_pair(path, L, plate):
    W = max(210, L.width + 22)
    H = max(297, L.height + 76)
    pdf = canvas.Canvas(str(path), pagesize=(W * mm, H * mm), invariant=1, pageCompression=1)
    pdf.setTitle("Sunpost | Matched film positives")
    pdf.setAuthor("Sunpost")
    for front in [True, False]:
        x0, y0 = (W - L.width) / 2, (H - L.height) / 2

        def text(x, y, s, size=9, face="Helvetica"):
            pdf.setFont(face, size)
            pdf.drawString(x * mm, y * mm, s)

        text(12, H - 15, "Sunpost", 17, "Helvetica-Bold")
        text(
            12,
            H - 23,
            "01    Aperture sheet" if front else "02    Image sheet",
            13,
            "Helvetica-Bold",
        )
        text(
            12,
            H - 30,
            "Ink faces the air gap. Keep this orientation."
            if front
            else "Already mirrored. Turn the sheet over left to right after printing.",
            10,
        )
        text(W - 57, H - 15, "FILM   /   100%", 9, "Courier-Bold")
        rects = ink_rectangles(L, front)
        pdf.setFillGray(0)
        pdf.rect(x0 * mm, y0 * mm, L.width * mm, L.height * mm, fill=1, stroke=0)
        pdf.setFillGray(1)
        for block in [rects, _fiducials(L, front)]:
            for start in range(0, len(block), 1024):
                pathobj = pdf.beginPath()
                for x, y, w, h in block[start : start + 1024]:
                    pathobj.rect((x0 + x) * mm, (y0 + L.height - y - h) * mm, w * mm, h * mm)
                pdf.drawPath(pathobj, stroke=0, fill=1, fillMode=1)
        pdf.setFillGray(0)
        pdf.setLineWidth(0.16 * mm)
        for x in [x0, x0 + L.width]:
            for y in [y0, y0 + L.height]:
                a = -1 if x == x0 else 1
                b = -1 if y == y0 else 1
                pdf.line((x + a) * mm, y * mm, (x + a * 4) * mm, y * mm)
                pdf.line(x * mm, (y + b) * mm, x * mm, (y + b * 4) * mm)
        for k in range(11):
            length = 3 if k % 5 == 0 else 1.5
            pdf.line((12 + 5 * k) * mm, 25 * mm, (12 + 5 * k) * mm, (25 + length) * mm)
            pdf.line((W - 10) * mm, (45 + k * 5) * mm, (W - 10 + length) * mm, (45 + k * 5) * mm)
        pdf.line(12 * mm, 25 * mm, 62 * mm, 25 * mm)
        pdf.line((W - 10) * mm, 45 * mm, (W - 10) * mm, 95 * mm)
        text(12, 19, "50 mm on both axes    /    No fit, no extra mirroring, no white ink")
        text(
            12,
            13,
            f"Cut {L.width:.3f} x {L.height:.3f} mm   /   Ink spacing {plate.gap:.3f} mm   /   Cover the registration marks",
        )
        text(
            12,
            7,
            "Use a fixed diffusing screen. Never view the Sun through these sheets.",
            8,
            "Helvetica-Bold",
        )
        pdf.showPage()
    pdf.save()


def _loop(w, h, inset):
    return [(inset, inset), (w - inset, inset), (w - inset, h - inset), (inset, h - inset)]


def ring_dxf(L):
    pairs = [
        (0, "SECTION"),
        (2, "HEADER"),
        (9, "$ACADVER"),
        (1, "AC1015"),
        (9, "$INSUNITS"),
        (70, 4),
        (0, "ENDSEC"),
        (0, "SECTION"),
        (2, "ENTITIES"),
    ]
    for layer, r in [("INSIDE", L.wall), ("OUTSIDE", 0)]:
        pairs += [
            (0, "LWPOLYLINE"),
            (100, "AcDbEntity"),
            (8, layer),
            (100, "AcDbPolyline"),
            (90, 4),
            (70, 1),
        ]
        for x, y in _loop(L.width, L.height, r):
            pairs.extend([(10, f"{x:.6f}"), (20, f"{y:.6f}")])
    return "".join(f"{k}\n{v}\n" for k, v in pairs + [(0, "ENDSEC"), (0, "EOF")])


def ring_stl(L, gap):
    """Closed, oriented solid with mitred corners. STL unit is mm by convention."""
    pts = np.array(
        [(x, y, z) for z in [0, gap] for r in [0, L.wall] for x, y in _loop(L.width, L.height, r)],
        dtype=float,
    )
    faces = []
    for i in range(4):
        j = (i + 1) % 4
        for a, b, c, d in [
            (i, j, j + 8, i + 8),
            (i + 4, i + 12, j + 12, j + 4),
            (i + 8, j + 8, j + 12, i + 12),
            (i, i + 4, j + 4, j),
        ]:
            faces.extend([(a, b, c), (a, c, d)])
    out = bytearray(b"Sunpost / mm / air spacer".ljust(80, b" ") + struct.pack("<I", len(faces)))
    for f in faces:
        tri = pts[list(f)]
        u = np.cross(tri[1] - tri[0], tri[2] - tri[0])
        out.extend(struct.pack("<12fH", *(u / np.linalg.norm(u)), *tri.ravel(), 0))
    return bytes(out)


def supports(L, plate):
    """Coordinates of four corner seats in local east, north, up."""
    xy = np.array(_loop(L.width, L.height, L.wall / 2)) - [L.width / 2, L.height / 2]
    xyz = xy @ plate.mount.basis()[:2]
    xyz[:, 2] += 150 - xyz[:, 2].min()
    return xyz


def base_svg(L, plate):
    xyz = supports(L, plate)
    xy = xyz[:, :2] * [1, -1]
    xy = xy - xy.min(0) + [24, 38]
    w, h = np.maximum([135, 128], xy.max(0) + [24, 36])
    route = " ".join(f"{x:.4f},{y:.4f}" for x, y in xy)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.4f}mm" height="{h:.4f}mm" viewBox="0 0 {w:.4f} {h:.4f}">',
        "<title>Base, viewed from above. Support centers. True north is up.</title>",
        '<g fill="none" stroke="black" stroke-width=".2">',
        f'<polygon points="{route}"/>',
        '<path d="M10 24V9 M7 13L10 9L13 13"/>',
        f'<path d="M10 {h - 13}h50m-50 -1.5v3m50 -3v3"/>',
    ]
    for x, y in xy:
        parts.append(f'<path d="M{x - 2.5} {y}h5 M{x} {y - 2.5}v5"/>')
    parts += [
        '</g><g font-family="sans-serif" font-size="3.6">',
        '<text x="19" y="13" font-size="5">Sunpost / true north</text>',
        '<text x="19" y="20">Base seen from above. Heights in mm.</text>',
        f'<text x="64" y="{h - 12}">50 mm</text>',
    ]
    for i, (x, y) in enumerate(xy):
        s = 1 if x > xy[:, 0].mean() else -1
        anchor = "start" if s == 1 else "end"
        parts.append(
            f'<text x="{x + 3 * s}" y="{y - 3}" text-anchor="{anchor}">{chr(65 + i)}</text>'
        )
    for i, z in enumerate(xyz[:, 2]):
        parts.append(f'<text x="{10 + i * 29}" y="{h - 22}">{chr(65 + i)} {z:.2f}</text>')
    return "".join(parts) + """</g></svg>"""


def build_guide(d, L):
    p = d.plate

    def format_vector(v):
        return ", ".join(f"{x:+.6f}" for x in v)

    b = p.mount.basis()
    q = d.job.tol
    return f"""# {d.job.title} · prototype drawing

These files describe an unbuilt display. All dimensions are in millimetres.
Print an identical pair for each location. Use the same orientation relative
to local north and level everywhere.

## What to make

| Item | Quantity and specification |
|---|---|
| Front positive | One, {L.nx} × {L.ny} square pupils, side {p.aperture:.4f}, pitch {p.pitch:.4f} |
| Rear positive | One, {d.job.size[0]} × {d.job.size[1]} image pixels. Smallest grid step {p.feature:.5f} |
| Films | Two clear, flat sheets, cut {L.width:.4f} × {L.height:.4f} |
| Spacer | Opaque black ring, wall {L.wall:.2f}, height **{p.gap:.4f}** between patterned surfaces |
| Screen | One fixed, non-see-through diffuser. Place the scattering surface at the rear ink |
| Shade | Black viewing hood, opaque edge tape and a light-tight backing around the display |
| Mount | Four adjustable seats, locking frame and level. Use the template and survey coordinates |

The active image is {L.active[2]:.3f} × {L.active[3]:.3f}. Pixels are read in the
diffuser view. Front and rear clear transmission are assumed to be {d.job.light.clear:.1%}
each, black optical density {d.job.light.optical_density:g}. Request a calibrated
photoplot, chrome mask or comparable positive process. Measure a sample first.
The grid sets line width. Diagonal contacts require a separate process check.
The drawings require supported film. Loose stencils cannot hold the isolated islands.

**Receiver plane.** Prefer an opaque pattern on the sunward surface of the
diffuser itself. Specify the clear transmission and screen transmission together
when measuring this stack. The model measures flux at the rear ink. If a film
backs that ink, keep the total separation to the scattering surface as small as
possible. The sample drawings target at most 0.025 mm of clear support with
index near 1.5, including adhesive. Verify actual scattering depth, blur and
registration on a coupon. This target is a design assumption, not a tolerance
guarantee for every job. Thick transparent cover plates between the code and
the diffuser can move light into a different pixel.

## Assembly

1. Use either the two SVG positives or both pages of the PDF. Print black opaque,
   white unprinted, at 100% without auto-rotation or extra mirroring. Measure both
   scale bars and check local pitch and opacity before cutting. A line is measured
   between tick centres. Leave the exterior margin intact for alignment.
2. Looking at the printed face of the front, the extra square is at upper left.
   With the same top edge up, flip the rear once, side to side. Its printed face
   now touches the inside of the gap, facing the front ink. The square is also at
   upper left. Align all four crosses on the bench using diffuse indoor light.
3. The DXF gives the two closed contours of the spacer in mm. Stack precision
   shims to the stated height or use the STL (import as mm) and finish both
   contact planes. Account for adhesives. Blacken internal walls. Cut to the
   printed field and cover the marks. Any front carrier goes on the sky
   side. Keep rear support behind the scattering surface. Film sag, wedge and
   differential scale matter across the whole field.
4. Fix the diffuser and hood before any exposure. Inspect screen light only.
   Never look or aim a camera at the Sun through the mask. Align in shade using
   a survey or shadow, with the sky-facing side covered. This is no solar filter.
5. With the screen facing you, mark corners A, B, C, D clockwise starting
   upper left. The base file is seen from above, so the order appears reversed.
   Seat centres lie {L.wall / 2:.3f} in from both edges. The height datum is arbitrary.
   If the viewer needs more space, raise all four posts equally. Adjust seats to
   touch the lower face without warping it. Translate all positions together as needed.

## Orientation

Point the front normal at azimuth **{p.mount.az:.4f}°** clockwise from true north,
elevation **{p.mount.el:.4f}°** above the horizon. Roll **{p.mount.roll:.4f}°**
clockwise as viewed from the diffuser. Start with screen right horizontal and
screen top toward the zenith. For vertical normals, use the vectors below.

| Axis | East, north, up |
|---|---|
| Right | {format_vector(b[0])} |
| Down | {format_vector(b[1])} |
| Toward sky | {format_vector(b[2])} |

Use the vectors or the seat coordinates as the authority. The illustrated support
heights are nominal. Manufacturing and mounting errors must be measured. For
reference the design distribution uses {q.register_mm:g} mm registration and
{q.gap_mm:g} mm gap standard deviations and {q.aim_deg:g}° pointing standard
deviation per axis. It allows a rear edge offset up to ±{q.edge_mm:g} mm.
These are assumptions for simulation, not guaranteed acceptance limits.

Read the dated civil-time schedule in the parent directory. Clear direct sunlight
is required. The simulator reports rear-plane area averages. Up close, a contact
screen can show small bright spots moving inside each pixel.
"""


def write_fabrication(d, folder):
    folder = Path(folder)
    folder.mkdir()
    L = layout(d)
    (folder / "front.svg").write_text(art_svg(L, True))
    (folder / "rear.svg").write_text(art_svg(L, False))
    print_pair(folder / "film-pair.pdf", L, d.plate)
    (folder / "spacer.dxf").write_text(ring_dxf(L))
    (folder / "spacer.stl").write_bytes(ring_stl(L, d.plate.gap))
    (folder / "base.svg").write_text(base_svg(L, d.plate))
    with (folder / "seats.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["seat", "east_mm", "north_mm", "up_mm"])
        for label, pt in zip("ABCD", supports(L, d.plate)):
            w.writerow([label] + [f"{v:.6f}" for v in pt])
    (folder / "BUILD.md").write_text(build_guide(d, L), encoding="utf-8")
    back = from_svg(folder, d)
    if not np.array_equal(back.raster(), d.mask.raster()):
        raise ValueError("Printed film verification failed")
