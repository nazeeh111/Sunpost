"""Fabrication drawings for an optional array of hollow reflective cells."""

import struct
from hashlib import sha256

import numpy as np

from .bundle import fingerprints, new_directory
from .fabricate import layout
from .project import json_text


def grid_axis(n, pitch, wall):
    """Positions of alternating thin walls and open cells, including both end walls."""
    return (np.arange(n + 1)[:, None] * pitch + np.array([0.0, wall])).ravel()


def well_dxf(size, pitch, wall):
    """Top view inside and outside contours, millimetres. No kerf allowance."""
    w, h = size
    if not min(w, h) > 0 or not 0 < wall < pitch:
        raise ValueError("Invalid wall array")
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

    def rectangle(name, x0, y0, x1, y1):
        pairs.extend(
            [
                (0, "LWPOLYLINE"),
                (100, "AcDbEntity"),
                (8, name),
                (100, "AcDbPolyline"),
                (90, 4),
                (70, 1),
            ]
        )
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        if name == "BORE":
            corners.reverse()
        for x, y in corners:
            pairs.extend([(10, f"{x:.6f}"), (20, f"{y:.6f}")])

    for j in range(h):
        for i in range(w):
            rectangle("BORE", i * pitch + wall, j * pitch + wall, (i + 1) * pitch, (j + 1) * pitch)
    rectangle("OUTER", 0.0, 0.0, w * pitch + wall, h * pitch + wall)
    return "".join(f"{k}\n{v}\n" for k, v in pairs + [(0, "ENDSEC"), (0, "EOF")])


def well_stl(size, pitch, wall, height):
    """Mesh only the boundary of a single connected solid, in mm."""
    w, h = size
    if not min(w, h) > 0 or not 0 < wall < pitch or height <= 0:
        raise ValueError("Invalid well dimensions")
    X, Y = grid_axis(w, pitch, wall), grid_axis(h, pitch, wall)
    out = bytearray(b"Sunpost / mm / hollow square well array".ljust(80, b" ") + bytes(4))

    def quad(n, a, b, c, d):
        out.extend(struct.pack("<12fH", *n, *a, *b, *c, 0))
        out.extend(struct.pack("<12fH", *n, *a, *c, *d, 0))

    for j, (y0, y1) in enumerate(zip(Y, Y[1:])):
        for i, (x0, x1) in enumerate(zip(X, X[1:])):
            if i % 2 and j % 2:
                continue
            a, b, c, d = (x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)
            A, B, C, D = (x0, y0, height), (x1, y0, height), (x1, y1, height), (x0, y1, height)
            quad((0, 0, 1), A, B, C, D)
            quad((0, 0, -1), a, d, c, b)
            if i == 0 or j % 2:
                quad((-1, 0, 0), d, a, A, D)
            if i == 2 * w or j % 2:
                quad((1, 0, 0), b, c, C, B)
            if j == 0 or i % 2:
                quad((0, -1, 0), a, b, B, A)
            if j == 2 * h or i % 2:
                quad((0, 1, 0), c, d, D, C)
    struct.pack_into("<I", out, 80, (len(out) - 84) // 50)
    return bytes(out)


def make(d, report, out):
    best = report["selected"]
    if best is None:
        raise ValueError(
            "No depth met the requested uniformity, continuity and contrast. Run mixer without --out for diagnostics"
        )
    m = best["model"]
    p = d.plate
    grid = layout(d)
    pitch = p.pitch
    w, h = d.job.size
    wall = m["wall_mm"]
    depth = m["height"]
    report = dict(
        report,
        source=dict(
            plate_pitch=pitch,
            pixels=[w, h],
            rear_bitmap_sha256=sha256(d.mask.raster().tobytes()).hexdigest(),
        ),
    )
    note = f"""# Optional screen insert

Simulation design for the matching {w} × {h} image field. Dimensions in millimetres.
This part goes entirely **after** the first opal diffuser on the viewer side.
Keep the original air gap and both film files unchanged.

| Finished feature | Size |
|---|---:|
| Outside width × height | {w * pitch + wall:.4f} × {h * pitch + wall:.4f} |
| Axial length | {depth:.4f} |
| Wall thickness | {wall:.4f} |
| Interior square | {pitch - wall:.4f} |
| Horizontal and vertical pitch | {pitch:.4f} |
| Number of open cells | {w * h} |

The DXF describes the plan. The STL describes the same hollow grid as one solid.
These are final dimensions. Allow for kerf and coatings in the chosen process.
The thin walls are a precision part. Try a small section before a whole array.

1. Fit one well to each pixel. Each wall straddles a pixel boundary. With the
   diffuser facing you, the insert's upper left corner is {grid.active[0] - wall / 2:.4f}
   from the left edge and {grid.active[1] - wall / 2:.4f} from the top of the complete film.
   Both outside walls extend half a wall beyond the active image.
2. The inside of every wall must act as a mirror. Raw printed resin is unsuitable
   for this assumption. The model assumes {m["reflectance"]:.1%} specular power
   reflection at every bounce. Keep wall tips dark, bores open and sides straight.
3. Fit a second, non-see-through diffusing screen flush against the exit plane,
   transmission {m["exit_transmit"]:.1%}. The contact diffuser stays in place.
   Seal stray-light gaps. Put the assembly in its hood before any test.
4. Inspect only the fixed diffusing screen. Never look through the optics at the Sun.
   Verify film spacing and light leakage separately from the well geometry.

The result in mixer.json assumes ideal mirrors, a Lambertian emitter and no
extra scattering at the joins. It excludes recirculation, film warp, coating
variation and optical contact loss. Its uniformity applies inside the clear
square. The wall grid remains visible. The normal contact-screen setting
shows the film pair without this accessory.
"""
    with new_directory(out) as folder:
        (folder / "wells.stl").write_bytes(well_stl((w, h), pitch, wall, depth))
        (folder / "wells.dxf").write_text(well_dxf((w, h), pitch, wall))
        (folder / "mixer.json").write_text(json_text(report))
        (folder / "BUILD.md").write_text(note)
        (folder / "sha256.json").write_text(json_text(fingerprints(folder)))
    return dict(selected=best, output=str(out))
