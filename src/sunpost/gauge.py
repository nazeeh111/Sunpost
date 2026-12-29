"""A printable differential alignment target in the opaque border of a plate.

Measure transmitted light in paired windows at nominal normal incidence. Every
window spans one pitch across the knife edge, so the other Fourier dimension
drops out. The model assumes a noncoherent circular source and full pixel
averages behind the fixed screen. Only for commissioning before assembly locks.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from .optics import SPECTRUM, _jinc, pad_counts
from .project import json_text


@dataclass(frozen=True)
class Mark:
    name: str
    axis: int
    sign: int
    center: tuple
    window: tuple


def positions(d):
    p = d.plate
    w, h = d.job.size
    px, py = map(int, pad_counts(p, p.mount.project(d.job.vectors)[0]))
    if min(px, py) < 3 or min(w, h) < 7:
        raise ValueError(
            "Need three spare pupil rows and columns, and at least seven active pixels per side"
        )
    pitch = p.pitch
    nx, ny = w + 2 * px, h + 2 * py
    extent = np.array([nx, ny]) * pitch + 8
    margin = 0.035 * pitch
    if margin < d.job.tol.edge_mm:
        raise ValueError("Rear bias exceeds the available measurement guard")

    def inside(a, b):
        return np.all(a[:2] >= b[:2]) and np.all(a[:2] + a[2:] <= b[:2] + b[2:])

    def overlap(a, b):
        return np.all(np.minimum(a[:2] + a[2:], b[:2] + b[2:]) > np.maximum(a[:2], b[:2]) + 1e-8)

    image = np.r_[np.array([px, py]) * pitch + 4, np.array([w, h]) * pitch]
    room = np.r_[3.25, 3.25, extent - 6.5]
    marks = []
    areas = []
    for axis, (m, offset, total) in enumerate([(w, px, ny), (h, py, nx)]):
        for along, begin in enumerate([offset + 1, offset + m - 3]):
            for across, s in enumerate([1, total - 2]):
                ix = 1 + along + 2 * across
                for sign in [-1, 1]:
                    i = begin + int(sign > 0)
                    cell = [i, s] if axis == 0 else [s, i]
                    center = 4 + (np.array(cell) + 0.5) * pitch + np.array(p.offset)
                    a = center - pitch / 2 - margin
                    b = center + pitch / 2 + margin
                    if sign > 0:
                        a[axis] = center[axis]
                    else:
                        b[axis] = center[axis]
                    rect = np.r_[a, b - a]
                    roi = np.r_[center - pitch / 2, pitch, pitch]
                    if (
                        not inside(rect, room)
                        or not inside(roi, room)
                        or overlap(rect, image)
                        or overlap(roi, image)
                    ):
                        raise ValueError("The gauge would intersect an active pixel or the support")
                    if any(
                        overlap(r, roi) or overlap(rect, t) or overlap(rect, r) for r, t in areas
                    ):
                        raise ValueError("Gauge windows overlap")
                    name = ("X" if not axis else "Y") + str(ix) + ("+" if sign > 0 else "-")
                    marks.append(Mark(name, axis, sign, tuple(center), tuple(rect)))
                    areas.append((rect, roi))
    return marks, extent


def response(p, light, signed_shift, radius=0.25, bias=0.0):
    """Integrated modulated light in a square ROI, divided by incident level.

    The film's opening overshoots the outer three sides of the ROI. A positive
    rear edge offset widens the opening at the central knife only. Signs are
    absorbed into signed_shift before this function. Intensity scales cancel
    in a pair. The direct channel includes both sheets' finite black levels.
    """
    x = np.asarray(signed_shift)
    if not np.isfinite(radius) or not 0 <= radius < 1.0 or not np.isfinite(x).all():
        raise ValueError("Expected finite shifts and a source radius in [0,1) degrees")
    if not abs(bias) < 0.035 * p.pitch:
        raise ValueError("Edge bias exceeds the guard band")
    nmax = int(np.ceil(p.pitch * p.aperture / (min(w for w, v in SPECTRUM if v) * p.gap)))
    if nmax > 30000:
        raise ValueError("Reduce the test aperture or increase the gap")
    k = np.arange(1, nmax + 1)
    f = k / p.pitch
    tr = np.zeros_like(f)
    for wave, fraction in SPECTRUM:
        width = np.maximum(0, p.aperture - wave * p.gap * f)
        tr += fraction * width / p.aperture * np.sinc(width * f)
    tr *= _jinc(2 * np.pi * p.gap * np.radians(radius) * f)
    area = 0.5 + bias / p.pitch
    center = 0.25 * p.pitch - 0.5 * bias
    angles = (2 * np.pi * (center - x))[..., None] * f
    transmitted = area + np.cos(angles) @ (2 * tr * area * np.sinc(k * area))
    b = light.black
    c = light.clear - b
    return b * b + b * c * (area + p.fill) + p.fill * c * c * transmitted


@lru_cache(maxsize=6)
def lookup(p, light, radius):
    x = np.linspace(-0.42, 0.42, 1025) * p.aperture
    forward = response(p, light, x, radius)
    reverse = forward[::-1]
    v = (forward - reverse) / (forward + reverse)
    if not np.all(np.diff(v) > 0):
        raise ValueError("The split signal is not monotone on this plate")
    return x, v


def fit(d, values, *, radius=0.25):
    marks, size = positions(d)
    p = d.plate
    x, y = lookup(p, d.job.light, radius)
    values = np.asarray(values, float)
    if values.shape != (16,) or not np.isfinite(values).all() or min(values) < 0:
        raise ValueError("Provide 16 finite nonnegative background-subtracted signal readings")
    a, b = values[::2], values[1::2]
    if np.any(a + b <= 0):
        raise ValueError("A gauge pair is dark")
    v = (b - a) / (b + a)
    if np.any(v < y[0]) or np.any(v > y[-1]):
        raise ValueError(
            "A split lies outside the modeled capture range. Realign and measure again"
        )
    readings = np.interp(v, y, x)
    design = []
    for m, n in zip(marks[::2], marks[1::2]):
        u, t = (np.array(m.center) + np.array(n.center) - size) / 2
        design.append([1, 0, u, -t] if m.axis == 0 else [0, 1, t, u])
    A = np.array(design)
    theta, _, rank, _ = np.linalg.lstsq(A, readings, rcond=None)
    if rank != 4:
        raise ValueError("Gauge axes do not constrain the alignment")
    residual = readings - A @ theta
    dx, dy, scale, twist = theta
    return dict(
        response=v,
        split_displacements_mm=readings,
        radius_deg=radius,
        center_mm=[float(dx), float(dy)],
        twist_deg=float(np.degrees(twist)),
        scale_ppm=float(1e6 * scale),
        rms_mm=float(np.sqrt(np.mean(residual**2))),
        front_translation_mm=[float(-dx), float(-dy)],
        front_rotation_deg=float(-np.degrees(twist)),
    )


def readout(d, path, *, radius=0.25):
    import hashlib

    marks, _ = positions(d)
    readings = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != ["mark", "illuminated", "background"]:
            raise ValueError("Unexpected gauge header")
        for row in rows:
            name = row["mark"]
            if name in readings or None in row:
                raise ValueError("Repeated mark or extra readings")
            on, off = float(row["illuminated"]), float(row["background"])
            if min(on, off) < 0 or not np.isfinite([on, off]).all():
                raise ValueError("Invalid photometry")
            readings[name] = on - off
    if set(readings) != {m.name for m in marks}:
        raise ValueError("Provide every named gauge once")
    result = fit(d, [readings[m.name] for m in marks], radius=radius)
    result.update(
        data_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        origin="supplied readings, acquisition unverified",
        axes="screen right, down, clockwise about plate center",
    )
    return result


def diagram(d, marks, extent):
    p = d.plate.pitch
    w, h = extent
    cols, rows = d.job.size
    x0, y0 = (w - cols * p) / 2, (h - rows * p) / 2
    art = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-14 -14 {w + 28} {h + 28}" width="1180" height="{round(1180 * (h + 28) / (w + 28))}">',
        "<title>Sunpost alignment regions as seen at the diffuser</title>",
        f'<rect x="-14" y="-14" width="{w + 28}" height="{h + 28}" fill="#f7f6ef"/>',
        f'<rect width="{w}" height="{h}" fill="#171d21"/>',
        f'<rect x="{x0}" y="{y0}" width="{w - 2 * x0}" height="{h - 2 * y0}" fill="#35424a"/>',
    ]

    def label(x, y, value, size=3.6, fg="#18232b"):
        art.append(
            f'<text x="{x}" y="{y}" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" font-size="{size}" fill="{fg}">{value}</text>'
        )

    label(w / 2, h / 2 - 5, "Sunpost   /   Gauge map", 5.2, "white")
    label(w / 2, h / 2 + 3, f"Each gold square is one {p:g} mm reading region.", 3.4, "#ffe7be")
    label(
        w / 2,
        h / 2 + 10,
        "Seen from the diffuser. Use this diagram for locating marks only.",
        3.1,
        "white",
    )
    for m in marks:
        x, y = m.center
        a, b, r, s = m.window
        art.append(f'<rect x="{a}" y="{b}" width="{r}" height="{s}" fill="#ffffff"/>')
        art.append(
            f'<rect x="{x - p / 2}" y="{y - p / 2}" width="{p}" height="{p}" stroke="#f9c351" stroke-width=".4" fill="none"/>'
        )
        if m.axis == 0:
            u, v = x + m.sign * 3, (-5 if y < h / 2 else h + 6)
            end = v + (1.5 if y < h / 2 else -4)
            art.append(
                f'<line x1="{x}" y1="{y}" x2="{u}" y2="{end}" stroke="#bd6416" stroke-width=".33"/>'
            )
        else:
            u, v = (-6 if x < w / 2 else w + 6), y + 1
            end = u + (4 if x < w / 2 else -4)
            art.append(
                f'<line x1="{x}" y1="{y}" x2="{end}" y2="{v - 1}" stroke="#bd6416" stroke-width=".33"/>'
            )
        label(u, v, m.name, 3.2)
    return "\n".join(art + ["</svg>"]) + "\n"


def write(d, path):
    from dataclasses import replace
    from hashlib import sha256

    from .bundle import fingerprints, new_directory
    from .fabricate import art_svg, layout, print_pair

    marks, extent = positions(d)
    p = d.plate
    x, _ = lookup(p, d.job.light, 0.25)
    original = layout(d)
    part = replace(original, rear=np.vstack([original.rear, np.array([m.window for m in marks])]))
    if not np.allclose([part.width, part.height], extent):
        raise ArithmeticError("Frame mismatch")
    params = dict(
        plate=asdict(p),
        light=asdict(d.job.light),
        pixel_count=d.job.size,
        image_rear_sha256=sha256(art_svg(original, False).encode("utf-8")).hexdigest(),
        coordinate_system="Diffuser side. Millimetres from film top left, x right, y down.",
        measurement_square_side_mm=p.pitch,
        default_source_radius_deg=0.25,
        marks=[asdict(m) for m in marks],
    )
    text = f"""# Alignment trial for a two-film plate

These are optional alternatives to the original positives. They include
the complete picture. The front film is unchanged. The rear has 16 additional
openings in the spare border. No physical measurements have been made.

Print both pages of `film-pair.pdf` or the two SVG positives at full scale.
`guide.svg` is a location diagram only. Keep the same spacer, seat coordinates
and mounting orientation as the base design. The image-side pattern is
already mirrored. Flip the printed rear from side to side once at assembly.
Bring both inks toward the {p.gap:g} mm air space. Set the film crosses
approximately before making any optical measurement.

1. Keep the front covered while fitting an opaque-backed viewing hood and a
   non-see-through contact diffuser over the entire field including the border.
   Use a diffuse artificial test source with controlled angular extent, centered
   on the normal of the frame, in a dark enclosure. The numerical trial assumes
   a uniform circular source of **0.25° angular radius** and an approximately
   white spectrum. No direct solar observation is required. Never look or aim
   a camera through these masks at the Sun.
2. Register the camera to the rear film. From the **diffuser side**, locate
   the 16 square reading regions in `guide.svg`. The coordinates in `gauge.json`
   are the centers. Each region is {p.pitch:g} × {p.pitch:g} mm. Collect total
   linear screen light over each full square. Apply dark, gain and flat-field
   corrections, avoid clipping and record the same area with the source off.
3. Copy `readings.csv`, then enter those two readings in common linear units.
   Use `sunpost align EDITION your-copy.csv` with the matching original
   edition folder. The model fits shifts up to about {x[-1]:.4f} mm in either
   direction near each pair. A large offset can wrap or saturate. Always check
   the film crosses first and inspect the residuals before making adjustments.
4. The reported correction moves the **front** relative to the fixed rear.
   Positive x is right, positive y is down, positive twist clockwise about
   the plate center, all seen from the diffuser. Scale mismatch cannot be
   removed by this adjustment. Remeasure before securing the films. A tilted
   test beam mimics a lateral error and will bias the correction.
5. After the check, cover the entire rear border outside the active picture
   with an opaque surround. Leave the original image and front pupils clear.
   Use the original exposure schedule. Do not treat fitted values as a
   certificate of gap, mounting angle, plate flatness or field performance.
"""
    with new_directory(path) as out:
        for front, name in [(True, "front.svg"), (False, "rear.svg")]:
            (out / name).write_text(art_svg(part, front), encoding="utf-8")
        print_pair(out / "film-pair.pdf", part, p)
        (out / "guide.svg").write_text(diagram(d, marks, extent), encoding="utf-8")
        (out / "BUILD.md").write_text(text, encoding="utf-8")
        (out / "gauge.json").write_text(json_text(params), encoding="utf-8")
        with (out / "readings.csv").open("x", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["mark", "illuminated", "background"])
            for m in marks:
                w.writerow([m.name, None, None])
        (out / "sha256.json").write_text(json_text(fingerprints(out)), encoding="utf-8")
    return dict(marks=len(marks), status="unmeasured", plate_size_mm=extent)
