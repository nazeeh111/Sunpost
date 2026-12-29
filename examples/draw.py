"""Draw the original monochrome reels. Run directly to regenerate every input."""

import json
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
FRAME = (48, 30)
SEVEN = range(7)


def new(size=FRAME):
    im = Image.new("L", size, 0)
    return im, ImageDraw.Draw(im)


def at(points, x=0, y=0):
    return [(x + i, y + j) for i, j in points]


def sea(d, t):
    # Non-repeating broken strokes with a westward phase.
    for i in range(-1, 6):
        for j in range(3):
            x = i * 11 + (j * 7 - t * (j + 1)) % 11 - 4
            y = 24 + j * 2
            d.line((x, y, x + (i * j + 3) % 5 + 2, y), 255)
    d.line((0, 22, 47, 22), 255)


def whale(t):
    im, d = new()
    sea(d, t)
    d.polygon(
        [
            (0, 17),
            (4, 15),
            (7, 18),
            (12, 14),
            (18, 19),
            (24, 20),
            (32, 18),
            (40, 14),
            (47, 17),
            (47, 21),
            (0, 21),
        ],
        255,
    )
    d.line([(0, 18), (5, 16), (6, 18)], 0)
    d.line([(38, 17), (40, 16), (43, 18)], 0)
    d.line((0, 21, 47, 21), 0)
    # Moon and a pair of distant gulls.
    d.ellipse((36, 3, 43, 10), 255)
    d.ellipse((35, 2, 41, 8), 0)
    for x, y in [(4, 6), (10, 3)]:
        d.line(at([(0, 0), (2, 1), (4, 0)], x, y), 255)
    x = 15 + 3 * t
    y = [22, 18, 14, 12, 14, 18, 22][t]
    if t in (0, 6):
        if t == 0:
            d.pieslice((5, 17, 26, 29), 180, 360, fill=255)
            d.line([(13, 18), (16, 15), (17, 18)], fill=255)
        else:
            for i in range(4):
                d.line((19 + i * 6, 21 - i % 2, 21 + i * 6, 19 - i % 2), 255)
            d.line((20, 23, 39, 23), 255)
        return im
    tail = [
        (-3, 10),
        (-3, 4),
        (-10, 0),
        (-12, -5),
        (-7, -5),
        (-3, -4),
        (0, -1),
        (3, -4),
        (7, -5),
        (12, -5),
        (10, 0),
        (3, 4),
        (3, 10),
    ]
    pts = at([(a, b + round(a * (t - 3) * 0.15)) for a, b in tail], x, y)
    d.line(pts + [pts[0]], 0, width=4, joint="curve")
    d.polygon(pts, 255)
    d.line(at([(-8, -3), (-4, 0), (-3, 0)], x, y), 0)
    d.line(at([(2, 1), (6, -1), (8, -3)], x, y), 0)
    d.line((x - 1, y + 5, x - 1, y + 9), 0)
    for u in (-1, 1):
        d.line((x + 4 * u, 22, x + 8 * u, 20), 255)
        d.point((x + 10 * u, 18 + (t % 2)), 255)
        d.point((x + 12 * u, 20), 255)
    d.rectangle((0, 23, 47, 29), 0)
    sea(d, t)
    return im


def sail(t):
    im, d = new()
    sea(d, t)
    # Two stone bridge towers and a suspended deck behind the moving ship.
    for x in (6, 40):
        d.rectangle((x, 5, x + 1, 22), 255)
        d.line((x - 1, 6, x + 2, 6), 255)
    d.line((0, 13, 47, 13), 255)
    d.line([(0, 8), (6, 5), (15, 9), (23, 10), (32, 9), (41, 5), (47, 8)], 255)
    for x in range(1, 48, 3):
        d.line((x, round(10 - 5 * min(((x - 23) / 17) ** 2, 1)), x, 12), 255)
    x = 5 + 6 * t
    y = 20 + t % 2
    # Outline leaves a black channel between the sail and bridge.
    hull = at([(-10, -1), (11, -1), (6, 3), (-6, 3)], x, y)
    mast = at([(-2, -2), (-2, -16)], x, y)
    fore = at([(0, -14), (0, -3), (9, -3)], x, y)
    aft = at([(-4, -13), (-10, -4), (-4, -4)], x, y)
    for pts in (hull, mast, fore, aft):
        d.line(pts + [pts[0]], 0, width=4, joint="curve")
    d.line(mast, 255)
    d.polygon(hull, 255)
    d.polygon(fore, 255)
    d.polygon(aft, 255)
    d.line((x - 6, y, x + 6, y), 0)
    d.line(at([(-2, -16), (-5, -17), (-7, -16 + t % 2)], x, y), 255)
    d.point((x + 2, y - 5), 0)
    d.line((x - 14, y + 3, x - 9, y + 2), 255)
    return im


def bird(t):
    im, d = new()
    # Acacia canopy and low Sun. A forked swallow banks before the landing.
    d.ellipse((4, 5, 13, 14), fill=255)
    d.line((4, 11, 9, 11), 0)
    d.line((4, 13, 14, 13), 0)
    d.polygon(
        [(0, 26), (9, 24), (13, 25), (22, 24), (28, 26), (36, 25), (47, 23), (47, 26), (0, 27)], 255
    )
    d.line((5, 29, 28, 29), 255)
    d.line((34, 28, 44, 28), 255)
    d.polygon([(31, 25), (34, 20), (34, 16), (36, 16), (37, 20), (39, 25)], 255)
    for x, y in ((26, 16), (30, 13), (39, 12), (43, 16), (35, 13)):
        d.line([(35, 21), (x, 15)], 255, width=1)
        d.ellipse((x - 4, y - 2, x + 4, y + 1), 255)
    x = [5, 11, 16, 22, 27, 32, 36][t]
    y = [18, 16, 12, 8, 7, 8, 10][t]
    spread = [-5, -2, 5, -1, -5, -2, 1][t]
    silhouette = [
        (-8, -1),
        (-3, -1),
        (-6, spread),
        (-4, spread - 1),
        (1, -2),
        (4, -2),
        (5, -1),
        (8, 0),
        (4, 0),
        (1, 1),
        (-4, 3 - spread // 2),
        (-2, 1),
        (-8, 2),
        (-5, 0),
    ]
    if t == 6:
        silhouette = [
            (-4, 1),
            (-3, -2),
            (0, -1),
            (1, -4),
            (3, -4),
            (4, -2),
            (6, -2),
            (3, -1),
            (2, 0),
            (1, 1),
            (1, 2),
            (-1, 1),
            (-7, 2),
        ]
    pts = at(silhouette, x, y)
    d.line(pts + [pts[0]], 0, width=3, joint="curve")
    d.polygon(pts, 255)
    if t == 6:
        d.point((x + 2, y - 3), 0)
    return im


def symbol(track, t):
    im, d = new((16, 12))
    if track == 0:
        # A rising balloon with a hanging basket.
        x, y = 4 + t * 3, 7 - t * 2
        d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=255)
        d.point((x - 1, y - 1), 0)
        d.line((x, y + 3, x, y + 4), 255)
        d.rectangle((x - 1, y + 5, x + 1, y + 5), 255)
        d.line((0, 11, 4, 11), 255)
        d.line((12, 11, 15, 11), 255)
    else:
        x = 5 + t * 3
        y = 5
        d.polygon(at([(-4, 0), (1, -3), (4, 0), (1, 3)], x, y), 255)
        d.polygon(at([(-3, 0), (-5, -2 + t % 2), (-5, 2 - t % 2)], x, y), 255)
        d.point((x + 2, y), 0)
        for i in range(2):
            d.point((x + 4 + i, 3 - i * 2), 255)
        for i in range(0, 15, 5):
            d.line([(i, 10), (i + 1, 9), (i + 3, 10)], 255)
    return im


def seasons(track, t):
    im, d = new((24, 20))
    if track == 0:
        for j in range(9):
            x = (8 * j + 4 * t + j * j) % 24
            y = (j * 7 + t * 3) % 15
            d.point((x, y), 255)
        for j in range(3):
            y = 3 + j * 3
            d.polygon([(11, y), (8 - j * 2, y + 6), (14 + j * 2, y + 6)], 255)
        d.rectangle((10, 14, 12, 18), 255)
        d.line((0, 18, 23, 18), 255)
    else:
        d.line((12, 8, 12, 18), 255)
        d.ellipse((7, 12, 11, 14), 255)
        d.ellipse((13, 14, 18, 16), 255)
        for j in range(4 + 2 * t):
            a = j * 2 * pi / (4 + 2 * t)
            x, y = round(12 + 4 * cos(a)), round(7 + 4 * sin(a))
            d.ellipse((x - 2, y - 2, x + 2, y + 2), 255)
        d.ellipse((10, 5, 14, 9), 0)
        d.point((12, 7), 255)
    return im


def save(name, images):
    dest = HERE / "frames"
    dest.mkdir(exist_ok=True)
    files = []
    for i, im in enumerate(images):
        p = dest / f"{name}-{i + 1}.png"
        im.save(p)
        files.append(p.relative_to(HERE).as_posix())
    return files


def site(name, latitude, longitude, zone):
    return dict(name=name, lat=latitude, lon=longitude, zone=zone)


def write(name, data):
    (HERE / (name + ".json")).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main():
    # The same paper letter for every port when a diffuse sky replaces the Sun.
    letter, d = new()
    d.polygon([(4, 12), (43, 3), (32, 22), (22, 17), (16, 23), (16, 16)], 255)
    d.line([(16, 16), (37, 6), (21, 16), (16, 23)], 0, width=1)
    d.line([(20, 16), (37, 6)], 0, width=1)
    for x, y in [(4, 21), (8, 20), (0, 23)]:
        d.line((x, y, x + 1, y - 1), 255)
    for i in range(5):
        d.line([(i * 11 - 4, 27), (i * 11, 25), (i * 11 + 4, 27), (i * 11 + 6, 27)], 255)
    (HERE / "frames").mkdir(exist_ok=True)
    letter.save(HERE / "frames" / "letter.png")
    atlantic = []
    for place, label, f in [
        (site("Reykjavík", 64.1466, -21.9426, "Atlantic/Reykjavik"), "Sounding", whale),
        (site("Lisbon", 38.7223, -9.1393, "Europe/Lisbon"), "Under sail", sail),
        (site("Dakar", 14.7167, -17.4677, "Africa/Dakar"), "Homeward", bird),
    ]:
        atlantic.append(
            dict(
                site=place,
                label=label,
                start="2027-06-21T12:25:00Z",
                minutes=12,
                frames=save(f.__name__, [f(t) for t in SEVEN]),
            )
        )
    write(
        "atlantic",
        dict(
            title="Three Atlantic crossings",
            size=FRAME,
            tracks=atlantic,
            search=dict(shortlist=30, hold_seconds=60, error=0.1, contrast=4),
        ),
    )
    # Rounded from a separate continuous direction-packing experiment.
    write(
        "bright",
        dict(
            title="Atlantic in bright light",
            size=FRAME,
            tracks=atlantic,
            search=dict(
                pitches=[3.2],
                gaps=[11.6],
                apertures=[0.36],
                normals=[[162, 73.5]],
                rolls=[26.5],
                shortlist=1,
                hold_seconds=60,
                error=0.1,
                contrast=4,
            ),
        ),
    )
    # Leaves a light-pipe wall around each moving spot. See tools/pack_wells.py.
    write(
        "gallery",
        dict(
            title="Atlantic in close view",
            size=FRAME,
            tracks=atlantic,
            search=dict(
                pitches=[3.2],
                gaps=[8.61],
                apertures=[0.325],
                normals=[[158.19, 71.82]],
                rolls=[7.51],
                shortlist=1,
                hold_seconds=60,
                error=0.1,
                contrast=4,
            ),
        ),
    )
    coupon = []
    for j, (place, label, time) in enumerate(
        [
            (site("Amman", 31.95, 35.93, "Asia/Amman"), "Lift", "2027-03-20T12:15:00"),
            (
                site("Blacksburg", 37.23, -80.41, "America/New_York"),
                "Current",
                "2027-03-20T13:05:00",
            ),
        ]
    ):
        coupon.append(
            dict(
                site=place,
                label=label,
                start=time,
                minutes=24,
                frames=save("balloon" if j == 0 else "fish", [symbol(j, t) for t in range(3)]),
            )
        )
    write(
        "postcard",
        dict(
            title="Air and water",
            size=[16, 12],
            tracks=coupon,
            search=dict(
                pitches=[4],
                cells=20,
                apertures=[0.8],
                min_feature_mm=0.2,
                gaps=[15],
                hold_seconds=360,
                shortlist=1,
                rolls=[45],
            ),
            tolerance=dict(
                register_mm=0.09, aim_deg=0.22, aperture_mm=0.025, gap_mm=0.1, edge_mm=0.02
            ),
            lighting=dict(optical_density=3.2, viewer_lux=200),
        ),
    )
    write(
        "calendar",
        dict(
            title="Winter and summer",
            size=[24, 20],
            tracks=[
                dict(
                    site=atlantic[1]["site"],
                    label=label,
                    start=f"2027-{mo}-21T12:20:00Z",
                    minutes=18,
                    frames=save(label.lower(), [seasons(j, t) for t in range(3)]),
                )
                for j, (mo, label) in enumerate([("12", "Snowfall"), ("06", "Flowering")])
            ],
        ),
    )
    write(
        "collision",
        dict(
            title="Impossible double exposure",
            size=[16, 12],
            tracks=[
                dict(site=coupon[0]["site"], start=coupon[0]["start"], frames=[t["frames"][0]])
                for t in coupon
            ],
        ),
    )
    write(
        "tonal",
        dict(
            title="A waxing crescent",
            size=[12, 8],
            mode="gray",
            tracks=[
                dict(
                    site=atlantic[1]["site"],
                    start="2027-08-01T12:25Z",
                    minutes=25,
                    frames=save("crescent", [crescent(t) for t in range(3)]),
                )
            ],
            search=dict(
                cells=16,
                gaps=[12, 16],
                apertures=[0.3, 0.4],
                pitches=[2.4],
                rolls=[0, 30, 60],
                shortlist=4,
            ),
        ),
    )


def crescent(t):
    im, d = new((96, 64))
    d.ellipse((20, 4, 75, 59), 230)
    d.ellipse((28 + 10 * t, 1, 83 + 10 * t, 56), 38)
    return im.resize((12, 8), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    main()
