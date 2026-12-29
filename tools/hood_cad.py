"""Dimensioned housing panels for the Lighthouse viewing shade.

Cuts only. No text, registration lines, fills or dimensions on the cutting layer.
The setup sketch and parts list are separate from both machine drawings.
"""

from __future__ import annotations

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path

from sunpost.bundle import fingerprints, new_directory
from sunpost.project import json_text


def plan(data):
    p = data["selected"]
    s = data["assumed"]
    w, h, d = p["width"], p["height"], p["depth"]
    t = s["board_mm"]
    x, y = w + 2 * t, h + 2 * t
    fw, fh = data["screen"]["film"]
    c = s["port_diameter"] / 2
    # The end panels close the two open faces. The long top and bottom
    # panels overlap the edges of the long side panels. Gap for a square cut.
    pad = 7.0
    a = pad
    b = pad * 2 + x
    e = pad * 3 + x + h
    raw = [
        ("A", "Top", a, a, d, x),
        ("B", "Bottom", 2 * pad + d, a, d, x),
        ("C", "Left", a, b, d, h),
        ("D", "Right", 2 * pad + d, b, d, h),
        ("E", "Screen collar", a, e, x, y),
        ("F", "Inspection cap", 2 * pad + x, e, x, y),
    ]
    parts = [
        dict(id=i, title=name, x=left, y=top, width=width, height=height)
        for i, name, left, top, width, height in raw
    ]
    collar = parts[-2]
    cap = parts[-1]
    inner = dict(
        x=collar["x"] + (x - fw - 2) / 2, y=e + (y - fh - 2) / 2, width=fw + 2, height=fh + 2
    )
    aperture = dict(cx=cap["x"] + x / 2, cy=e + y / 2 + p["port_y"], r=c)
    stock = (max(1220.0, 2 * d + 3 * pad, 2 * x + 3 * pad), max(915.0, e + y + pad))
    if min((x - fw - 2) / 2, (y - fh - 2) / 2, y / 2 - abs(p["port_y"]) - c) <= 0:
        raise ValueError("Interior cut leaves the part")
    return dict(
        stock=stock,
        panels=parts,
        window=inner,
        port=aperture,
        thickness=t,
        interior=(w, h, d),
        film=(fw, fh),
        port_offset=p["port_y"],
    )


def drawings(layout):
    sw, sh = layout["stock"]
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
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{sw:g}mm" height="{sh:g}mm" viewBox="0 0 {sw:g} {sh:g}">',
        "<title>Viewing hood / through cuts / mm / no tool allowance</title>",
    ]

    def rect(i, k):
        x, y, w, h = (k[n] for n in ("x", "y", "width", "height"))
        svg.append(
            f'<rect id="{i}" x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="none" stroke="black" stroke-width=".1"/>'
        )
        pairs.extend(
            [
                (0, "LWPOLYLINE"),
                (100, "AcDbEntity"),
                (8, "INNER" if i == "Window" else "OUTER"),
                (100, "AcDbPolyline"),
                (90, 4),
                (70, 1),
            ]
        )
        points = [(x, sh - y - h), (x + w, sh - y - h), (x + w, sh - y), (x, sh - y)]
        if i == "Window":
            points.reverse()
        for a, b in points:
            pairs.extend([(10, a), (20, b)])

    r = layout["port"]
    x, y, radius = r["cx"], r["cy"], r["r"]
    pairs.extend(
        [
            (0, "CIRCLE"),
            (100, "AcDbEntity"),
            (8, "INNER"),
            (100, "AcDbCircle"),
            (10, x),
            (20, sh - y),
            (30, 0.0),
            (40, radius),
        ]
    )
    svg.append(
        f'<circle id="Port" cx="{x:g}" cy="{y:g}" r="{radius:g}" fill="none" stroke="black" stroke-width=".1"/>'
    )
    rect("Window", layout["window"])
    for part in layout["panels"]:
        rect(part["id"], part)
    pairs.extend([(0, "ENDSEC"), (0, "EOF")])
    svg.append("</svg>")
    dxf = "".join(f"{code}\n{val}\n" for code, val in pairs)
    return "\n".join(svg) + "\n", dxf


def diagram(layout):
    sw, sh = layout["stock"]
    w, h, d = layout["interior"]
    shapes = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="990" height="835" viewBox="0 0 990 835">',
        '<rect width="990" height="835" fill="#faf9f4"/>',
        '<g font-family="Inter,Helvetica,Arial,sans-serif" fill="#182126">',
        '<text x="36" y="43" font-weight="700" font-size="25">Lighthouse   /   viewing shade</text>',
        '<text x="36" y="70" font-size="15">Position guide, millimetres. Use panels.dxf or panels.svg for the through cuts.</text>',
        '<g transform="translate(38 102) scale(.58)">',
        f'<rect x="0" y="0" width="{sw:g}" height="{sh:g}" stroke="#a6afa9" stroke-width="2" fill="#e7ebe6"/>',
    ]
    for part in layout["panels"]:
        k = part["id"]
        x, y, a, b = [part[n] for n in ("x", "y", "width", "height")]
        shapes.append(
            f'<rect x="{x:g}" y="{y:g}" width="{a:g}" height="{b:g}" fill="#15292d" stroke="#132328" stroke-width="1"/>'
        )
        if k not in ("E", "F"):
            shapes.extend(
                [
                    f'<text x="{x + a / 2}" y="{y + b / 2 - 5}" font-weight="600" text-anchor="middle" font-size="26" fill="#fcfaf6">{k}  /  {part["title"]}</text>',
                    f'<text x="{x + a / 2}" y="{y + b / 2 + 35}" text-anchor="middle" font-size="25" fill="#ffce7a">{a:g} × {b:g}</text>',
                ]
            )
    r = layout["window"]
    shapes.append(
        f'<rect x="{r["x"]}" y="{r["y"]}" width="{r["width"]}" height="{r["height"]}" fill="#e7ebe6"/>'
    )
    for part in layout["panels"][-2:]:
        x, y, a, b = [part[n] for n in ("x", "y", "width", "height")]
        shapes.append(
            f'<text x="{x + a / 2}" y="{y + 34}" text-anchor="middle" font-weight="600" font-size="23" fill="#ffce7a">TOP</text>'
        )
        shapes.append(
            f'<text x="{x + a / 2}" y="{y + b - 20}" text-anchor="middle" font-size="22" fill="white">{part["id"]}   /   {a:g} × {b:g}</text>'
        )
    r = layout["port"]
    shapes.extend(
        [
            f'<circle cx="{r["cx"]}" cy="{r["cy"]}" r="{r["r"]}" fill="#ffd06a"/>',
            f'<path d="M{r["cx"] + 9} {r["cy"]} h81" stroke="#ffd06a" stroke-width="2" fill="none"/>',
            f'<text x="{r["cx"]}" y="{r["cy"] + 86}" font-size="24" text-anchor="middle" fill="#faf9f4">Inspection cap</text>',
            f'<text x="{layout["panels"][4]["x"] + layout["panels"][4]["width"] / 2}" y="{layout["panels"][4]["y"] + 157}" font-size="24" text-anchor="middle" font-weight="600">Screen collar</text>',
            "</g>",
        ]
    )
    for z, (title, lines) in enumerate(
        [
            (
                "E    /    Collar",
                [
                    f"{layout['window']['width']:g} × {layout['window']['height']:g} cutout",
                    "Centered in panel E.",
                    "Seat diffuser flush with",
                    "the inside face.",
                ],
            ),
            (
                "F    /    Port",
                [
                    f"Ø {2 * r['r']:g} centered left to right.",
                    f"Center {r['cy'] - layout['panels'][5]['y']:g} below top edge.",
                    "Maintain this orientation",
                    "on the assembled box.",
                ],
            ),
            (
                "Finished cavity",
                [
                    f"{w:g} wide × {h:g} high",
                    f"{d:g} clear depth.",
                    f"{layout['thickness']:g} mm matte board.",
                    "Seal all seams outside.",
                ],
            ),
        ]
    ):
        y = 134 + 169 * z
        shapes.append(f'<text x="768" y="{y}" font-size="17" font-weight="700">{title}</text>')
        for i, line in enumerate(lines):
            shapes.append(
                f'<text x="768" y="{y + 31 + 23 * i}" font-size="15" fill="#3e525c">{line}</text>'
            )
    shapes.extend(
        [
            '<path d="M38 658 H950" stroke="#bec6bf"/>',
            '<text x="38" y="692" font-weight="700" font-size="17">Assemble with the sunward side covered</text>',
            '<text x="38" y="719" font-size="16">Fit C and D between A and B. Close the ends with E and F. Support the assembly on a separate frame.</text>',
            '<text x="38" y="752" font-size="16" font-weight="700" fill="#97401a">The hood provides shade only. It offers no protection for direct solar viewing.</text>',
            '<text x="38" y="779" font-size="16">Use a fixed non-see-through diffuser and an opaque border. Never look or aim a camera through the masks at the Sun.</text>',
            '<text x="38" y="811" font-size="13" fill="#516368">SIMULATION ONLY      /      SEE BUILD.md FOR MATERIALS, ORIENTATION AND INSTALLATION</text>',
            "</g></svg>",
        ]
    )
    return "\n".join(shapes) + "\n"


def write(data, out, guide):
    layout = plan(data)
    svg, dxf = drawings(layout)
    with new_directory(out) as root:
        (root / "panels.svg").write_text(svg)
        (root / "panels.dxf").write_text(dxf, encoding="ascii")
        (root / "parts.svg").write_text(diagram(layout))
        (root / "BUILD.md").write_text(guide.read_text(encoding="utf8"))
        (root / "dimensions.json").write_text(json_text(layout))
        with (root / "parts.csv").open("x", newline="") as f:
            table = csv.writer(f)
            table.writerow(["panel", "part", "width_mm", "height_mm", "thickness_mm"])
            for p in layout["panels"]:
                table.writerow([p["id"], p["title"], p["width"], p["height"], layout["thickness"]])
        (root / "sha256.json").write_text(json_text(fingerprints(root)))
    return layout


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("search", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    source = json.loads(a.search.read_bytes())
    if (
        source["selected"]["width"],
        source["selected"]["height"],
        source["selected"]["depth"],
        source["selected"]["port_y"],
    ) != (295, 290, 530, -64):
        raise ValueError("A different box needs its own mounting guide")
    write(source, a.out, Path(__file__).resolve().parents[1] / "hood/BUILD.md")
    print(sha256((a.out / "panels.dxf").read_bytes()).hexdigest())
