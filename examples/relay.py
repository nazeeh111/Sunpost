"""Six independent short scenes in successive sunlight windows on one level object."""

from datetime import timedelta

from draw import at, save, site, write
from PIL import Image, ImageDraw

from sunpost.solar import Site, instant, solar

SIZE = (32, 20)


def scene():
    im = Image.new("L", SIZE, 0)
    return im, ImageDraw.Draw(im)


def roof(d, x, y, w):
    d.polygon([(x - w, y), (x - 2, y - 2), (x, y - 3), (x + 2, y - 2), (x + w, y)], 255)
    d.point((x - w, y - 1), 255)
    d.point((x + w, y - 1), 255)


def osaka(t):
    """A heron clears the stepped roofline."""
    im, d = scene()
    for i in range(3):
        y = 17 - 4 * i
        roof(d, 9, y - 1, 8 - 2 * i)
        d.rectangle((5 + i, y, 13 - i, y + 1), 255)
        for x in range(6 + i, 13 - i, 3):
            d.point((x, y), 0)
    d.line((9, 4, 9, 5), 255)
    d.line((0, 19, 31, 19), 255)
    for x in range(17, 33, 6):
        d.line([(x, 16), (x + 2, 14), (x + 4, 16), (x + 4, 18)], 255)
    x = 13 + 4 * t
    y = [10, 7, 6, 4, 4][t]
    s = [-6, -3, 3, -2, -4][t]
    pts = at(
        [
            (-7, 2),
            (-2, 0),
            (-6, s),
            (-3, s),
            (1, -1),
            (2, -3),
            (5, -3),
            (4, -1),
            (2, -1),
            (1, 1),
            (-3, 2),
        ],
        x,
        y,
    )
    d.line(pts + [pts[0]], 0, width=3, joint="curve")
    d.polygon(pts, 255)
    d.line((x + 4, y - 3, x + 6, y - 3), 255)
    return im


def hanoi(t):
    """A lotus opens on the water."""
    im, d = scene()
    d.ellipse((23, 2, 28, 7), 255)
    for h, left, r in [(5, 4, 6), (8, 3, 7), (11, 2, 8)]:
        d.line((left - 1, h, r + 1, h), 255)
        d.rectangle((left, h + 1, r, h + 2), 255)
        d.point((5, h + 2), 0)
    d.point((5, 4), 255)
    d.line((0, 14, 31, 14), 255)
    d.ellipse((7, 13, 29, 16), 255)
    for x in (1, 14, 24):
        d.line((x, 18, x + 4, 18), 255)
    for i in range(t, -1, -1):
        x = 18
        for sign in [-1, 1]:
            pt = at(
                [
                    (0, 0),
                    ((i * 2 + 2) * sign, -3 + i // 2),
                    ((i * 2 + 1) * sign, -11 + i * 2),
                    ((i - 1) * sign, -7 + i),
                    (0, 0),
                ],
                x,
                14,
            )
            d.line(pt, 0, width=3)
            d.polygon(pt, 255)
    return im


def plane(d, x, y, down=False):
    rows = ["       ##", "    #####", "### ###  ", "    ##   ", "    #    "]
    if down:
        rows = rows[::-1]
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            if c == "#":
                d.point((x + i, y + j), 255)
    for i in range(1, 4):
        d.point((x - i * 3, y + 2 + i * (-1 if down else 1)), 255)


def amman(t):
    """A paper letter lifts off over a hilltop colonnade."""
    im, d = scene()
    d.line([(0, 17), (5, 15), (15, 14), (20, 17), (27, 13), (31, 15)], 255)
    d.rectangle((6, 9, 17, 10), 255)
    for x in (7, 11, 15):
        d.rectangle((x, 11, x + 1, 15), 255)
    d.ellipse((23, 10, 29, 16), 255)
    d.rectangle((23, 13, 29, 16), 255)
    d.rectangle((25, 14, 26, 16), 0)
    d.line((26, 8, 26, 9), 255)
    for y in (17, 18):
        for x in range(1, 32, 4):
            d.point((x + y % 2, y), 255)
    plane(d, 5 * t, [5, 3, 2, 0, 0][t])
    return im


def accra(t):
    """A kite banks over Black Star Gate."""
    im, d = scene()
    d.polygon([(3, 17), (5, 10), (15, 10), (17, 17)], 255)
    d.rectangle((2, 9, 18, 10), 255)
    d.line((3, 8, 17, 8), 255)
    d.rectangle((7, 12, 13, 17), 0)
    d.line((10, 12, 10, 17), 255)
    d.polygon(
        [(10, 2), (11, 4), (14, 4), (12, 6), (13, 8), (10, 6), (7, 8), (8, 6), (6, 4), (9, 4)], 255
    )
    d.line((0, 18, 31, 18), 255)
    x = [21, 23, 25, 26, 24][t]
    y = [10, 8, 5, 4, 6][t]
    d.line(at([(0, 2), (-2, 5), (-1, 7), (-4, 9)], x, y), 255)
    d.polygon(at([(0, -4), (-4, 0), (0, 4), (4, 0)], x, y), 255)
    d.line((x, y - 1, x, y + 3), 0)
    d.line((x + 1, y, x + 3, y), 0)
    d.point((x - 3, y + 6), 255)
    return im


def rio(t):
    """A cable car crosses two granite peaks."""
    im, d = scene()
    d.line((0, 1, 31, 9), 255)
    d.ellipse((-6, 2, 6, 22), 255)
    d.polygon([(2, 6), (10, 17), (2, 17)], 255)
    d.ellipse((24, 10, 37, 23), 255)
    d.rectangle((25, 13, 31, 18), 255)
    d.line([(1, 5), (3, 10), (4, 13)], 0)
    d.line([(31, 12), (28, 14), (27, 17)], 0)
    x = 6 + t * 5
    y = round(x * 8 / 31) + 5
    d.line((x, y - 4, x, y - 1), 255)
    d.rectangle((x - 4, y - 1, x + 4, y + 5), 0)
    d.rectangle((x - 3, y, x + 3, y + 4), 255)
    d.rectangle((x - 2, y + 1, x + 2, y + 2), 0)
    d.line((x, y + 1, x, y + 2), 255)
    d.rectangle((0, 17, 31, 19), 0)
    for i in range(0, 29, 6):
        d.line((i, 18, i + 3, 18), 255)
    return im


def blacksburg(t):
    """The folded plane descends into the Blue Ridge."""
    im, d = scene()
    d.line([(0, 12), (4, 9), (9, 13), (14, 11), (20, 14), (27, 10), (31, 13)], 255)
    for i in [2, 6, 26, 29]:
        d.polygon([(i - 2, 16), (i, 12), (i + 2, 16)], 255)
        d.line((i, 16, i, 18), 255)
    d.rectangle((10, 12, 21, 18), 255)
    d.rectangle((14, 8, 17, 14), 255)
    for i in (14, 17):
        d.point((i, 7), 255)
    for i in (11, 13, 18, 20):
        d.line((i, 14, i, 15), 0)
    d.line((15, 10, 15, 11), 0)
    d.rectangle((15, 16, 16, 18), 0)
    d.line((0, 19, 31, 19), 255)
    plane(d, 1 + 5 * t, [0, 0, 1, 3, 5][t], True)
    return im


def transit(s):
    # Solve for geometric meridian crossing, not a time-zone-based noon.
    base = instant("2027-03-20T12:00Z") - timedelta(hours=s.lon / 15)
    a, b = -120.0, 120.0
    for _ in range(34):
        t = (a + b) / 2
        if solar(s, base + timedelta(minutes=t)).vector[0] > 0:
            a = t
        else:
            b = t
    return (base + timedelta(minutes=round(t))).replace(second=0, microsecond=0)


def main():
    items = [
        (osaka, "Heron", site("Osaka", 34.6937, 135.5023, "Asia/Tokyo")),
        (hanoi, "Lotus", site("Hanoi", 21.0278, 105.8342, "Asia/Ho_Chi_Minh")),
        (amman, "Departure", site("Amman", 31.95, 35.93, "Asia/Amman")),
        (accra, "Kite", site("Accra", 5.6037, -0.187, "Africa/Accra")),
        (rio, "Cable car", site("Rio de Janeiro", -22.9068, -43.1729, "America/Sao_Paulo")),
        (blacksburg, "Arrival", site("Blacksburg", 37.23, -80.41, "America/New_York")),
    ]
    tracks = []
    for make, label, loc in items:
        start = transit(Site(**loc)) - timedelta(minutes=32)
        tracks.append(
            dict(
                label=label,
                site=loc,
                start=start.isoformat(),
                minutes=16,
                frames=save(make.__name__, [make(i) for i in range(5)]),
            )
        )
    write(
        "relay",
        dict(
            title="Six stops to Blacksburg",
            size=SIZE,
            tracks=tracks,
            search=dict(
                cells=40,
                pitches=[5.0],
                gaps=[11.20, 11.25, 11.275, 11.30, 11.35],
                rolls=[0],
                normals=[[180, 90]],
                apertures=[0.32, 0.36, 0.40, 0.44, 0.48, 0.52],
                max_incidence_deg=42.0,
                hold_seconds=225,
                shortlist=18,
                error=0.10,
                contrast=4.0,
            ),
        ),
    )


if __name__ == "__main__":
    main()
