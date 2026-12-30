"""Two positives for a solid Meridian panel, plus integer verification.

Mask coordinates in this file are integer nanometres. Both files look
directly at the ink from outside the slab. The entrance is mirrored in X.
"""

import json
import subprocess
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageSequence
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from .bundle import digest, fingerprints, new_directory
from .meridian import Annual, Cell, boxes, certificate, optimize, spill_bound
from .project import json_text, known, read_image, required
from .slab import SUNNY, contrast_budget, sky

MARGIN = 10_000_000


@dataclass
class Dial:
    title: str
    cfg: Annual
    cell: Cell
    frames: np.ndarray
    step: int
    sources: dict
    instrumented: bool = False

    @property
    def dimensions_nm(self):
        h, w = self.frames.shape[1:]
        u, v = self.cell.pitch_um
        return w * u * 1000 + 2 * MARGIN, h * v * 1000 + 2 * MARGIN

    def plan(self):
        return dict(
            format=1,
            strip=self.instrumented,
            title=self.title,
            config=asdict(self.cfg),
            cell=asdict(self.cell),
            step=self.step,
            dimensions_nm=self.dimensions_nm,
            sources=self.sources,
            words=[["".join(map(str, row)) for row in frame] for frame in self.frames],
        )


def _titles(s):
    if not isinstance(s, str) or not s.strip() or len(s) > 80 or any(ord(c) < 32 for c in s):
        raise ValueError("Give this plate a short title")
    return s


def _images(base, files, size, how, sources, count):
    files = [files] if isinstance(files, str) else files
    if not isinstance(files, list) or not files:
        raise ValueError("Supply a movie or image list for each band")
    result = []
    for key in files:
        if not isinstance(key, str) or Path(key).is_absolute():
            raise ValueError("Supply a relative image path")
        path = (base / key).resolve()
        if not path.is_relative_to(base) or path.suffix.lower() not in (
            ".png",
            ".gif",
            ".jpg",
            ".jpeg",
            ".webp",
            ".tif",
            ".tiff",
            ".ppm",
            ".pgm",
            ".pbm",
            ".bmp",
        ):
            raise ValueError("Use images inside the job directory")
        sources[key] = digest(path)
        with Image.open(path) as raw:
            for frame in ImageSequence.Iterator(raw):
                if len(result) >= count:
                    raise ValueError("Movie has more frames than appointments")
                result.append(read_image(frame, size, how))
    if len(result) != count:
        raise ValueError("Give each band one image per appointment")
    return result


def design(path):
    path = Path(path)
    obj = json.loads(path.read_bytes())
    known(obj, ("title", "size", "north", "south", "config", "interval_mdeg", "mode", "strip"))
    title = _titles(required(obj, "title"))
    cfg = Annual(**obj.get("config", {}))
    if not cfg.isolated:
        raise ValueError("The shipped print process needs all-sky isolation")
    size = tuple(required(obj, "size"))
    if len(size) != 2 or any(type(q) is not int or not 1 <= q <= 256 for q in size):
        raise ValueError("Choose [width,height] from 1 to 256 pixels per side")
    how = obj.get("mode", "binary")
    if how not in ("binary", "dither"):
        raise ValueError("Annual frames support binary or dithered artwork")
    sources = {path.name: digest(path)}
    frames = []
    for key in ("north", "south"):
        frames.extend(
            _images(path.resolve().parent, required(obj, key), size, how, sources, len(cfg.minutes))
        )
    step = obj.get("interval_mdeg", 1000)
    cell, _ = optimize(cfg, step=step)
    d = Dial(title, cfg, cell, np.asarray(frames, dtype=np.uint8), step, sources)
    if type(obj.get("strip", False)) is not bool:
        raise ValueError("Set strip to true or false")
    if obj.get("strip"):
        from .witness import instrument

        d = instrument(d)
    if max(d.dimensions_nm) > 2500_000_000:
        raise ValueError("Use a print size no larger than 2.5 metres")
    return d


def _rectangle(x, y, a, b):
    return ((x - a, y - b), (x + a, y - b), (x + a, y + b), (x - a, y + b))


def _marks(width, height):
    # Proof targets in the waste border. Seal them after registration.
    out = []
    for x, y in (
        (4500000, 4500000),
        (width - 4500000, 4500000),
        (4500000, height - 4500000),
        (width - 4500000, height - 4500000),
    ):
        for dx, dy in ((0, 1), (1, 0)):
            out.append(_rectangle(x, y, 125000 + dx * 1600000, 125000 + dy * 1600000))
    # The double notch is on the east side of the north edge.
    for x in [width - 11000000, width - 13000000]:
        out.append(_rectangle(x, height - 4500000, 400000, 650000))
    return out


def centers(d):
    h, w = d.frames.shape[1:]
    u, v = [p * 1000 for p in d.cell.pitch_um]
    for y in range(h):
        for x in range(w):
            yield x, y, MARGIN + u * x + u // 2, MARGIN + v * y + v // 2


def paths(d, front):
    """Positive polygons in outside view. Merge touching bits on each row."""
    w, h = d.dimensions_nm
    a, b = [s * 1000 for s in d.cell.half_um]
    traps = d.cell.trapezoids()
    m = len(traps) // 2
    for x, y, x0, y0 in centers(d):
        if front:
            yield _rectangle(w - x0, y0, a, b)
            continue
        for start in (0, m):
            i = start
            while i < start + m:
                if not d.frames[i, y, x]:
                    i += 1
                    continue
                end = i
                while end + 1 < start + m and d.frames[end + 1, y, x]:
                    end += 1
                yield tuple(
                    (x0 + u, y0 + v)
                    for u, v in [traps[i][0], traps[end][1], traps[end][2], traps[i][3]]
                )
                i = end + 1
    for item in _marks(w, h):
        yield tuple((w - x, y) if front else (x, y) for x, y in item)


def svg(d, front, *, polygons=paths):
    w, h = d.dimensions_nm
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w / 1e6:.6f}mm" height="{h / 1e6:.6f}mm" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#000"/>',
    ]
    for points in polygons(d, front):
        out.append(
            '<polygon fill="#fff" points="' + " ".join(f"{x},{y}" for x, y in points) + '"/>'
        )
    return ("\n".join(out) + "\n</svg>\n").encode("ascii")


def pdf(d, *, polygons=paths, series="Meridian"):
    w, h = (v * mm / 1e6 for v in d.dimensions_nm)
    dims = landscape(A4) if w >= h else A4
    page = tuple(max(p, s + 12 * mm) for p, s in zip(dims, (w, h)))
    handle = BytesIO()
    doc = canvas.Canvas(handle, pagesize=page, pageCompression=1, invariant=1)
    doc.setTitle(f"Sunpost {series} / entrance above and code below / print at 100 percent")
    doc.setAuthor("Sunpost")
    for front in [True, False]:
        doc.setFillColorRGB(0, 0, 0)
        ox, oy = (page[0] - w) / 2, (page[1] - h) / 2
        doc.rect(ox, oy, w, h, fill=1, stroke=0)
        doc.setFillColorRGB(1, 1, 1)
        for polygon in polygons(d, front):
            p = doc.beginPath()
            for j, (x, y) in enumerate(polygon):
                (p.lineTo if j else p.moveTo)(ox + x * mm / 1e6, oy + h - y * mm / 1e6)
            p.close()
            doc.drawPath(p, fill=1, stroke=0)
        doc.setFillColorRGB(0, 0, 0)
        doc.setFont("Helvetica", 7)
        name = (
            "01 Entrance   /   outside view from above"
            if front
            else "02 Code   /   outside view from below"
        )
        doc.drawString(ox, oy + h + 2 * mm, name)
        doc.drawRightString(
            ox + w,
            oy + h + 2 * mm,
            f"{w / mm:.2f} x {h / mm:.2f} mm   /   100%   /   no page scaling",
        )
        doc.drawCentredString(
            page[0] / 2,
            oy - 3.2 * mm,
            "NORTH EDGE    /    double mark toward east    /    black is opaque",
        )
        doc.showPage()
    doc.save()
    return handle.getvalue()


def decode(d, raw):
    """Recover every slot bit from printed polygons using interior witnesses.

    This test is independent of merging. Full byte comparison is also mandatory
    because a small change far from the interior can move a critical edge.
    """
    node = ET.fromstring(raw)
    if raw != svg(d, False):
        raise ValueError("Printed receiver differs from the canonical film")
    h, w = d.frames.shape[1:]
    u, v = [p * 1000 for p in d.cell.pitch_um]
    groups = {}
    for path in list(node)[1:]:
        polygon = np.array(
            [[int(q) for q in xy.split(",")] for xy in path.attrib["points"].split()]
        )
        ix, iy = (polygon.mean(axis=0) - MARGIN) // [u, v]
        if 0 <= ix < w and 0 <= iy < h:
            groups.setdefault((int(ix), int(iy)), []).append(polygon)
    witnesses = np.array(d.cell.trapezoids(), dtype=float).mean(1)
    bits = np.zeros_like(d.frames)
    for ix, iy, cx, cy in centers(d):
        pts = witnesses + [cx, cy]
        for poly in groups.get((ix, iy), []):
            edge = np.roll(poly, -1, axis=0) - poly
            r = pts[:, None, :] - poly
            cross = r[:, :, 0] * edge[:, 1] - r[:, :, 1] * edge[:, 0]
            bits[:, iy, ix] |= (np.all(cross > 0, axis=1) | np.all(cross < 0, axis=1)).astype(
                np.uint8
            )
    if not np.array_equal(bits, d.frames):
        raise ValueError("Actual cut polygons do not recover the assigned animation")
    return bits


def replay(d, printed, command=None):
    """Independent, exact two-sided comparisons using the shipped Rattle program."""
    cfg, cell = d.cfg, d.cell
    ray = boxes(cfg, d.step)
    i, xl, xr, yb, yt, _ = ray.T
    lines = np.array(cell.boundaries(), np.int64)
    left, s = lines[i].T
    r, t = lines[i + 1].T
    a, b = (v + cfg.allowance for v in cell.half_um)
    # Compare the TWO endpoints against each sloped seam instead of evaluating
    # the support function in the optimizer. Same statements for the reflected half.
    lhs = np.column_stack(
        (
            (xl - a) * 1000,
            (xl - a) * 1000,
            r + t * (yb - b),
            r + t * (yt + b),
            yb * 1000,
            np.full(len(i), cell.extent_um[1] * 1000),
        )
    )
    rhs = np.column_stack(
        (
            left + s * (yb - b),
            left + s * (yt + b),
            (xr + a) * 1000,
            (xr + a) * 1000,
            np.full(len(i), b * 1000),
            (yt + b) * 1000,
        )
    )
    offset = 2**31
    if max(abs(lhs).max(), abs(rhs).max()) >= offset:
        raise ValueError("Out of range for the checker")
    table = np.zeros((lhs.size + printed.size + 1, 4), dtype="<u4")
    table[: lhs.size, 1] = (offset + lhs).ravel()
    table[: lhs.size, 2] = (offset + rhs).ravel()
    written = table[lhs.size : -1]
    written[:, 0] = 1
    written[:, 1] = d.frames.ravel()
    written[:, 2] = printed.ravel()
    # Mode 1 with zero budget tests equality, including 0 -> 1 changes.
    wave = spill_bound(cfg, cell, step=d.step)
    table[-1] = [1, wave["minimum_hit_ppb"], 10**9, 10**8]
    expected = np.ones(len(table), dtype="<u8")
    if not np.all(lhs > rhs) or not np.array_equal(d.frames, printed):
        raise ValueError("An integer containment or print decision failed")
    expected[-1] = wave["miss_ppb"] <= 10**8
    within = bool(expected[-1])
    return compare(
        table,
        expected,
        command,
        half_plane_tests=lhs.size,
        printed_bits=printed.size,
        meets_ten_percent=within,
    )


def compare(table, expected, command, **counts):
    """Replay integer tests and negative controls and retain a portable receipt."""
    # Append controls to every invocation. Even an entirely successful design
    # must distinguish equality, both wrong bits, ties and one unit of excess.
    controls = np.array(
        [
            (0, 5, 3, 1),
            (0, 5, 3, 2),
            (0, 4, 3, 2),
            (0, 0, 0, 0),
            (1, 0, 0, 0),
            (1, 1, 1, 0),
            (1, 1, 0, 0),
            (1, 0, 1, 0),
            (1, 900000000, 10**9, 10**8),
            (1, 899999999, 10**9, 10**8),
        ],
        dtype="<u4",
    )
    table = np.vstack([table, controls])
    expected = np.r_[expected, np.array([1, 0, 0, 0, 1, 1, 0, 0, 1, 0], dtype="<u8")]
    result = dict(
        executed=bool(command),
        controls=len(controls),
        negative_controls=6,
        **counts,
        input_sha256=sha256(table.tobytes()).hexdigest(),
        expected_sha256=sha256(expected.tobytes()).hexdigest(),
        records=len(table),
    )
    if command:
        proc = subprocess.run(
            command, input=table.tobytes(), timeout=900, capture_output=True, check=True
        )
        if proc.stdout != expected.tobytes():
            raise ValueError("Rattle output differs from the expected integer comparison stream")
        result.update(
            output_sha256=sha256(proc.stdout).hexdigest(), checker_sha256=digest(Path(command[-1]))
        )
    return result


def report(d):
    cp = certificate(d.cfg, d.cell, step=d.step)
    miss = spill_bound(d.cfg, d.cell, step=d.step)
    diffuse, total = sky(d.cfg, d.cell)
    return dict(
        geometric=cp,
        spill=miss,
        ten_percent=miss["miss_ppb"] <= 100000000,
        nominal_sky={"slot_weights": diffuse, "transmitted": total},
        lighting=asdict(SUNNY),
        sufficient=contrast_budget(d.cfg, d.cell, cp, miss),
    )


def instructions(d):
    w, h = [v / 1e6 for v in d.dimensions_nm]
    z = d.cfg.thickness_um / 1000
    note = (
        "The last row is the 18-cell reference strip. Leave it exposed on the diffuser. "
        "Measure it from the dark cell on the left to the full cell on the right."
        if d.instrumented
        else "This version uses the whole active field for artwork. It has no measurement strip."
    )
    return f"""# Meridian assembly

{note}

{w:.2f} × {h:.2f} mm outside. {z:.3f} mm nominal clear substrate. This
is an unbuilt research design. Print the PDF at 100% and measure both axes.
Page one is the upper entrance with rectangular pupils. Page two is the
lower receiver with sloping code boundaries. Black blocks light. White
means clear. Direct imaging on both faces is the target process.

The drawings show the ink from outside each face. The double mark belongs
at the east end of the north edge on both faces. Put the entrance on top,
flip the receiver left-to-right about the north axis to fit it underneath
and verify all four crosses coincide under a normal-incidence inspection.
Check alignment across the whole field. Cover all marks and the waste
border with opaque material. Seal the edges. Do not introduce an air gap
or an unmodeled layer of clear support between the patterns. Fit a fixed
non-see-through contact diffuser below the receiver with a light-tight
viewer shade. Never look or aim a camera through the masks at the Sun.
These films provide no eye protection.

Read the exact dimensions and process limits in plan.json and the optical
bounds in report.json. Measure thickness, refractive index over the band,
clear and blocked transmissions, tilt, wedge, scatter and relative shifts.
The error budgets include scale mismatch at the corners and the effects of
bonding. A printed overlay on a thicker carrier can move the pattern outside
the allowed range. Use a small test coupon first.

Level the plate with its marked edge toward true north in either hemisphere.
Read the diffuser from underneath. The time slots use local apparent solar
time. Only the stated windows and latitude bands are addressed. There can
be ghost images, transitions or blank gaps at other times. Use the field
guide and a blank/dark control before making claims about an installation.
"""


def save(d, out, command=None):
    check = report(d)
    receiver = svg(d, False)
    bits = decode(d, receiver)
    witness = replay(d, bits, command)
    with new_directory(out) as folder:
        for name, obj in [("plan", d.plan()), ("report", check), ("decisions", witness)]:
            (folder / (name + ".json")).write_text(json_text(obj), encoding="utf-8")
        (folder / "entrance.svg").write_bytes(svg(d, True))
        (folder / "code.svg").write_bytes(receiver)
        (folder / "film-pair.pdf").write_bytes(pdf(d))
        (folder / "BUILD.md").write_text(instructions(d), encoding="utf-8")
        (folder / "sha256.json").write_text(json_text(fingerprints(folder)), encoding="utf-8")
    return dict(
        size_mm=[v / 1e6 for v in d.dimensions_nm],
        frames=len(d.frames),
        decisions=witness,
        miss_upper=check["spill"]["miss_ppb"] / 1e9,
        status="within direct budget"
        if check["ten_percent"]
        else "exploratory, direct bound above 10%",
    )


def read(folder):
    root = Path(folder)
    listing = json.loads((root / "sha256.json").read_bytes())
    names = {
        "plan.json",
        "report.json",
        "decisions.json",
        "entrance.svg",
        "code.svg",
        "film-pair.pdf",
        "BUILD.md",
    }
    if (
        set(listing) != names
        or listing != fingerprints(root)
        or any((root / key).is_symlink() for key in [*names, "sha256.json"])
    ):
        raise ValueError("The annual design file list or checksums have changed")
    info = json.loads((root / "plan.json").read_bytes())
    if info["format"] != 1:
        raise ValueError("Unknown annual design")
    cfg = Annual(**info["config"])
    c = info["cell"]
    cell = Cell(
        tuple(c["half_um"]),
        tuple(c["extent_um"]),
        tuple(c["pitch_um"]),
        tuple(map(tuple, c["cuts"])),
    )
    f = info["words"]
    if any(set(r) - {"0", "1"} for frame in f for r in frame):
        raise ValueError("Expected binary images")
    frames = np.array([[list(r) for r in frame] for frame in f], dtype=np.uint8)
    if (
        frames.ndim != 3
        or len(frames) != 2 * len(cfg.minutes)
        or not 1 <= min(frames.shape[1:]) <= max(frames.shape[1:]) <= 256
    ):
        raise ValueError("Invalid frame count or shape")
    d = Dial(
        _titles(info["title"]), cfg, cell, frames, info["step"], info["sources"], info["strip"]
    )
    from .witness import has_strip

    if type(d.instrumented) is not bool or (d.instrumented and not has_strip(d)):
        raise ValueError("Invalid reference strip")
    if json.loads(json_text(d.plan())) != info or not cfg.isolated:
        raise ValueError("Invalid annual manifest")
    certificate(cfg, cell, step=d.step)
    return d


def audit(folder, command=None, job=None):
    root = Path(folder)
    d = read(root)
    if job is not None:
        rebuilt = design(job)
        if json_text(rebuilt.plan()) != json_text(d.plan()):
            raise ValueError("Input replay differs from the printed design")
    if (root / "entrance.svg").read_bytes() != svg(d, True):
        raise ValueError("Printed entrance differs from the canonical film")
    if (root / "film-pair.pdf").read_bytes() != pdf(d):
        raise ValueError(
            "The film PDF differs from the reproducible drawing. Verify ReportLab version and scale"
        )
    if (root / "BUILD.md").read_text(encoding="utf-8") != instructions(d):
        raise ValueError("Changed assembly instructions")
    bits = decode(d, (root / "code.svg").read_bytes())
    witness = replay(d, bits, command)
    saved = json.loads((root / "decisions.json").read_bytes())
    keys = ("checker_sha256", "output_sha256", "executed")
    if type(saved.get("executed")) is not bool or any(
        (k in saved) != saved["executed"] for k in keys[:2]
    ):
        raise ValueError("Inconsistent Rattle execution state")
    if saved["executed"]:
        if saved["output_sha256"] != saved["expected_sha256"]:
            raise ValueError("Invalid stored Rattle receipt")
    if {k: v for k, v in witness.items() if k not in keys} != {
        k: v for k, v in saved.items() if k not in keys
    }:
        raise ValueError("Changed integer record stream")
    if command and keys[0] in saved and witness[keys[0]] != saved[keys[0]]:
        raise ValueError("Rattle checker differs from the recorded binary")
    check = report(d)
    summary = json.loads((root / "report.json").read_bytes())
    model = json.loads(json_text(check))
    # The exact enclosures and the optical residuals are distinct evidence.
    for k in ("geometric", "spill", "ten_percent", "lighting"):
        if model[k] != summary[k]:
            raise ValueError("The annual certificate differs from the printed design")
    for k in ("nominal_sky", "sufficient"):
        if set(model[k]) != set(summary[k]) or any(
            not np.allclose(x, summary[k][q], atol=1e-11, rtol=1e-11) for q, x in model[k].items()
        ):
            raise ValueError("Changed light estimates")
    return dict(
        decisions=witness,
        recorded_checker=saved["executed"],
        pdf_match=True,
        printed=bits.size,
        input_match=job is not None,
        ten_percent=check["ten_percent"],
        mask_files=["entrance.svg", "code.svg"],
    )
