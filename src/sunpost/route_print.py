"""Verified film positives for a general appointment plan.

Tile spans are stored half open. Ink is the black area. All printed
coordinates are integer nanometres in the outside view of each film.
"""

from dataclasses import dataclass, replace
from xml.etree import ElementTree as ET

import numpy as np

from .annual_print import MARGIN, _marks, _rectangle, compare, pdf, svg
from .envelope import TILE, coverage, footprints, readout, translate, union
from .placement import illumination


def rectangles(rows):
    """Merge identical horizontal spans on consecutive scan lines."""
    current = None
    out = []
    for y, left, right in rows:
        if current is not None and y == current[3] and (left, right) == (current[0], current[2]):
            current[3] += 1
        else:
            current = [left, y, right, y + 1]
            out.append(current)
    return tuple(map(tuple, out))


def runs(mask, n):
    row = (1 << n) - 1
    for y in range(n):
        m = mask & row
        while m:
            a = (m & -m).bit_length() - 1
            r = m >> a
            b = a + ((r + 1) & -(r + 1)).bit_length() - 1
            yield y, a, b
            m ^= ((1 << (b - a)) - 1) << a
        mask >>= n


@dataclass
class Film:
    job: dict
    frames: tuple
    p: object
    choices: tuple
    masks: tuple
    rows: tuple
    cells: tuple
    season: int

    @property
    def dimensions_nm(self):
        return tuple(v * 1000 for v in self.p.size_um(self.job["size"]))

    def layout(self):
        return dict(
            format="sunpost-route/1",
            profile=self.p.priority,
            plate_um=[v // 1000 for v in self.dimensions_nm],
            thickness_um=self.p.z,
            aperture_um=[2 * self.p.half, 2 * self.p.hy],
            pitch_um=self.p.pitch,
            tile_um=TILE,
            apron_cells=self.p.pad,
            north_offset_um=self.p.phase,
            season=self.season,
            guard=self.job["guard"],
            readout_offset_um=self.p.origin,
            appointments=[
                dict(
                    track=f.track + 1,
                    frame=f.index + 1,
                    shift=o.shift,
                    latitude=o.latitude,
                    declination=o.declination,
                    hour=o.hour,
                    min_cos_ppm=o.bundle.cosine,
                    boxes=len(o.bundle.boxes),
                    spans=s,
                )
                for f, o, s in zip(self.frames, self.choices, self.rows)
            ],
        )


def make(job, frames, result):
    if result.profile is None:
        raise ValueError("No permitted assignment")
    p = result.profile
    masks, rows = zip(*(coverage(p, o.bundle) for o in result.choices))
    if p.pad:
        all_tiles = 0
        for m in masks:
            all_tiles |= m
        offsets = readout(p, all_tiles)
        if offsets is None:
            raise ValueError("No unused row and column for physical pixel boundaries")
        p = replace(p, origin=tuple(v * TILE for v in offsets))
        moved, rows = zip(*(coverage(p, o.bundle) for o in result.choices))
        if moved != tuple(translate(p, m, offsets) for m in masks):
            raise ValueError("Readout translation changed the physical ray assignment")
        masks = moved
    for i, (o, m) in enumerate(zip(result.choices, masks)):
        if not m or o.bundle.cosine < p.threshold(illumination(job)):
            raise ValueError("Empty or too dim")
        for j in range(i):
            f, g = frames[i], frames[j]
            if m & masks[j] and (not job["share"] or f.word != g.word):
                raise ValueError("Incompatible frames occupy the same tile")
            if f.track == g.track:
                prev = result.choices[j]
                if o.at - prev.at <= 2 * job["hold"] or (f.rigid and prev.shift != o.shift):
                    raise ValueError("Film order, duration or cadence violated")
    if job["guard"]:
        for k, g in {f.track: f.sweep for f in frames}.items():
            sweep = union(p, g)
            if g.cosine < p.floor or not sweep:
                raise ValueError("Viewing period exceeds the certified angular range")
            if any(sweep & m for f, m in zip(frames, masks) if f.track != k):
                raise ValueError("A protected station can illuminate a foreign frame")
    w, h = job["size"]
    cells = [0] * (w * h)
    for m, f in zip(masks, frames):
        for j, bit in enumerate(f.word):
            if bit == "1":
                cells[j] |= m
    return Film(job, frames, p, result.choices, masks, rows, tuple(cells), result.season)


def paths(d, front):
    p = d.p
    w, h = d.dimensions_nm
    cols, rows = d.job["size"]
    cache = {}
    if front:
        for j in range(rows + 2 * p.pad):
            for i in range(cols + 2 * p.pad):
                x = MARGIN + i * p.pitch * 1000 + p.pitch * 500
                y = MARGIN + j * p.pitch * 1000 + p.pitch * 500 + p.phase * 1000
                yield _rectangle(w - x, y, p.half * 1000, p.hy * 1000)
    else:
        for i, m in enumerate(d.cells):
            x = MARGIN + (i % cols + p.pad) * p.pitch * 1000 + p.origin[0] * 1000
            y = MARGIN + (i // cols + p.pad) * p.pitch * 1000 + p.origin[1] * 1000
            if m not in cache:
                cache[m] = rectangles(runs(m, p.side))
            for a, b, c, e in cache[m]:
                x0, x1 = x + a * TILE * 1000, x + c * TILE * 1000
                y0, y1 = y + b * TILE * 1000, y + e * TILE * 1000
                yield ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    for poly in _marks(w, h):
        yield tuple((w - x, y) if front else (x, y) for x, y in poly)


def wraps(d):
    """Two copies of each opaque edge strip, with 5 mm returns on all sides."""
    height = d.p.z + 10000
    lengths = [v // 1000 + 10000 for v in d.dimensions_nm]
    return {
        f"wrap-{name}.svg": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{length / 1000:.3f}mm" height="{height / 1000:.3f}mm" viewBox="0 0 {length} {height}">\n'
            f'<rect width="{length}" height="{height}" fill="#000"/>\n</svg>\n'
        ).encode("ascii")
        for name, length in zip(("north-south", "east-west"), lengths)
    }


def films(d):
    return {
        **wraps(d),
        "entrance.svg": svg(d, True, polygons=paths),
        "code.svg": svg(d, False, polygons=paths),
        "film-pair.pdf": pdf(d, polygons=paths, series="Route"),
    }


def read_cells(d, raw):
    """Parse clear rectangles back to every bit on the fabricated lattice."""
    node = ET.fromstring(raw)
    if raw != svg(d, False, polygons=paths):
        raise ValueError("The printed receiver has changed")
    n = d.p.side
    w, h = d.job["size"]
    tile = TILE * 1000
    x0, y0 = [MARGIN + (d.p.pad * d.p.pitch + u) * 1000 for u in d.p.origin]
    result = [0] * (w * h)
    marks = 0
    for path in list(node)[1:]:
        coords = [tuple(map(int, xy.split(","))) for xy in path.attrib["points"].split()]
        left, top = coords[0]
        right, bottom = coords[2]
        if left < x0 or top < y0 or right > x0 + w * n * tile or bottom > y0 + h * n * tile:
            marks += 1
            continue
        if coords != [(left, top), (right, top), (right, bottom), (left, bottom)]:
            raise ValueError("Invalid clear rectangle")
        u = [(q - s) // tile for q, s in zip((left, top, right, bottom), (x0, y0, x0, y0))]
        if any(
            x * tile + s != q for x, s, q in zip(u, (x0, y0, x0, y0), (left, top, right, bottom))
        ):
            raise ValueError("An opening is off the print lattice")
        x, y = u[0] // n, u[1] // n
        a, b = u[0] % n, u[1] % n
        c, e = u[2] - x * n, u[3] - y * n
        if not (0 < a < c < n and 0 < b < e < n):
            raise ValueError("Receiver enters the isolation border")
        v = ((1 << (c - a)) - 1) << a
        for k in range(b, e):
            if result[y * w + x] & (v << (k * n)):
                raise ValueError("Overprinted clear area")
            result[y * w + x] |= v << (k * n)
    if marks != 10:
        raise ValueError("Missing alignment marks")
    return tuple(result)


def replay(d, raw, command=None):
    """Read every slot over its *entire* footprint and independently check spans."""
    cells = read_cells(d, raw)
    if cells != d.cells:
        raise ValueError("Tile readback disagrees with the encoded masks")
    p = d.p
    offset = 2**31
    rows = []

    def greater(a, b):
        rows.append((0, offset + a, offset + b, 0))

    def check_box(box, allowed, protected=False):
        left, right, top, bottom = box
        starts = [(a + p.pitch // 2 - 1) // TILE for a in (left, top)]
        ends = [(a + p.pitch // 2) // TILE for a in (right, bottom)]
        # Walk every tile in the unfolded print, then locate the physical
        # translated pupil in the finite apron. Independent of span merging.
        x0, y0 = starts
        x1, y1 = ends
        if not protected and (x0 // p.side != x1 // p.side or y0 // p.side != y1 // p.side):
            raise ValueError("Scheduled light would cross the physical detector boundary")
        span = 0
        for x in range(x0, x1 + 1):
            if abs(x // p.side) > p.pad:
                raise ValueError("Missing entrance column")
            span |= 1 << (x % p.side)
        for y in range(y0, y1 + 1):
            if abs(y // p.side) > p.pad or (span << (y % p.side * p.side)) & allowed != span << (
                y % p.side * p.side
            ):
                raise ValueError("A tile lacks a valid translated pupil or coverage")
        greater(top, y0 * TILE - p.pitch // 2)
        greater((y1 + 1) * TILE - p.pitch // 2, bottom)
        greater(left, x0 * TILE - p.pitch // 2)
        greater((x1 + 1) * TILE - p.pitch // 2, right)

    for opt, mask in zip(d.choices, d.masks):
        for box in footprints(p, opt.bundle):
            check_box(box, mask)
    count = len(rows)
    worst = min(a - b for _, a, b, _ in rows)
    if worst <= 0:
        raise ValueError("An interval ray loses its full guard")
    for f, mask in zip(d.frames, d.masks):
        for k, cell in zip(f.word, cells):
            a = cell & mask
            if a not in (0, mask):
                raise ValueError("A printed clear region only partly covers a frame")
            rows.append((1, int(k), int(bool(a)), 0))
    n = len(rows) - count
    if any(a != b for _, a, b, _ in rows[count:]):
        raise ValueError("Printed bits disagree with original frames")
    for i, v in enumerate(d.masks):
        for j in range(i):
            if d.job["share"] and d.frames[i].word == d.frames[j].word:
                continue
            rows.append((1, int(bool(v & d.masks[j])), 0, 0))
    pairs = len(rows) - count - n
    guards = 0
    if d.job["guard"]:
        for track, g in {f.track: f.sweep for f in d.frames}.items():
            sweep = union(p, g)
            for box in footprints(p, g):
                check_box(box, sweep, protected=True)
            for f, m in zip(d.frames, d.masks):
                if f.track != track:
                    rows.append((1, int(bool(sweep & m)), 0, 0))
            greater(g.cosine, p.floor - 1)
        guards = len(rows) - count - n - pairs
    if d.job["fins"]:
        from .fins import certificate

        stop = certificate(d)
        for field in ("min_side_excess_um", "min_end_excess_um", "cutoff_excess_um"):
            greater(stop[field], -1)
        guards += 3
    rows.append((1, 10**9 - p.miss, 10**9, 10**8))
    greater(p.isolation - max(map(abs, p.origin)), TILE)
    greater(min(v.bundle.cosine for v in d.choices), p.threshold(illumination(d.job)) - 1)
    table = np.array(rows, dtype="<u4")
    if any((a <= b + tol if kind == 0 else abs(a - b) > tol) for kind, a, b, tol in rows):
        raise ValueError("A film comparison failed")
    return compare(
        table,
        np.ones(len(rows), dtype="<u8"),
        command,
        containment=count,
        printed_bits=n,
        disjoint_masks=pairs,
        guard_checks=guards,
        minimum_extra_um=worst,
    )


def instructions(d):
    p = d.p
    w, h = (q / 1e6 for q in d.dimensions_nm)
    light = illumination(d.job)
    budget = "Optics only. There is no contrast or ambient-light guarantee for this plate."
    if light is not None:
        beam, diffuse, viewer, ratio = light
        budget = (
            f"Target white-to-black ratio at least {ratio}∶1. Direct normal illuminance must be\n"
            f"at least {beam} lux. Keep diffuse horizontal illuminance at or below {diffuse} lux\n"
            f"and viewer-side illuminance at or below {viewer} lux across the entire screen."
        )
    return f"""# Build the Route plate

The two pages are positive masks in outside view, showing the intended ink
when looking at each face. Black blocks light. White passes light. Use one
{w:.2f} × {h:.2f} mm sheet of transparent, plane-parallel stock. Print both
pages at actual size. Check the full dimensions. Disable page fitting.

1. Measure the actual optical path through the sheet. The separation of the
   patterned planes must be {p.z / 1000:.2f} ± 0.08 mm, with refractive index
   between 1.480 and 1.505 over the modeled band. Air gaps change the path.
2. Page one faces the sky. Each clear pupil is {p.half * 2} × {p.hy * 2} µm
   on a {p.pitch / 1000:.2f} mm pitch with a north offset of {p.phase} µm.
   Keep the full entrance, including {p.pad} extra rows and columns on
   each edge. The {d.job["size"][0]} × {d.job["size"][1]} cells on page
   two form the image. The active rectangle is offset {p.origin[0]} µm
   east and {p.origin[1]} µm north from the plate center. Preserve this
   shift and align the registration marks. Page two uses 200 µm
   tiles. Fill adjacent white tiles continuously. The front is mirrored
   already. Keep the marked north ends together, align the crosshairs
   through the sheet and cover all alignment marks with opaque tape.
3. Check placement error within 45 µm per axis across the whole field,
   including rotation and scale. Edge displacement may be at most 12 µm
   per layer. Verify constant pupil size, clear transmission 0.88 and
   optical density at least 4.2. A desktop printer may miss these limits.
4. Fit a contact diffuser with matched index, 0.48 transmission and 0.30
   reflectance. Level the plate and align its double-marked end north.
   The total deviation from each solar direction, including the solar disk,
   pointing, clock, refraction and other angular errors, must fit in 0.72°.
   View the underside in shade. Never look through the mask toward the Sun.

5. Seal all four slab edges with continuous matte, opaque wraps. Make
   two each from wrap-north-south.svg and wrap-east-west.svg. These are
   cut outlines for black film. Center the 5 mm returns on the outer
   faces and overlap at every corner. Keep all openings clear. Block
   side entry even where the masks meet the diffuser. With the entire
   entrance covered, illuminate each edge and corner separately. Look
   only at the diffuser. Reject visible leakage or a measured increase
   above the dark-control uncertainty before proceeding.

## Light and screen

{budget}

Use a Lambertian contact screen. The model needs the same incident
radiance over the sheet for each direction and wavelength. Equal lux
alone cannot establish this. It assumes 430–700 nm, no side entry,
no internal reflections and no scattering between layers. Check wall
shadows, edge leakage and stray light separately on a physical assembly.

Use schedule.csv. Annual appointments give one example civil date.
Check solar time again for each visit. Check report.json for any protected
solar interval. Unscheduled images can appear outside the stated limits.
Read report.json for the required light levels and tolerances. Validate
the screen, printer and incoming light on a test coupon before scaling up.
This is a simulated design. No hardware measurements are included.
"""
