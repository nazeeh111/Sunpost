"""A reproducible animated time stamp for every member of the 27-row construction.

The moving symbols, type and clock numbers below are source artwork. The player
knows only the masks and optics. No lettering is drawn on top of the readout.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from draw import save, write
from PIL import Image, ImageDraw

# Five-bit rows, drawn from scratch for this small luminous grid.
DIGITS = [
    [14, 17, 19, 21, 25, 17, 14],
    [4, 12, 4, 4, 4, 4, 14],
    [14, 17, 1, 2, 4, 8, 31],
    [30, 1, 1, 14, 1, 1, 30],
    [2, 6, 10, 18, 31, 2, 2],
    [31, 16, 30, 1, 1, 17, 14],
    [6, 8, 16, 30, 17, 17, 14],
    [31, 1, 2, 4, 8, 8, 8],
    [14, 17, 17, 14, 17, 17, 14],
    [14, 17, 17, 15, 1, 2, 12],
]
LETTERS = {
    "R": [30, 17, 17, 30, 20, 18, 17],
    "K": [17, 18, 20, 24, 20, 18, 17],
    "V": [17, 17, 17, 17, 17, 10, 4],
    "L": [16, 16, 16, 16, 16, 16, 31],
    "I": [14, 4, 4, 4, 4, 4, 14],
    "S": [15, 16, 16, 14, 1, 1, 30],
    "D": [30, 17, 17, 17, 17, 17, 30],
}


def glyph(d, x, y, rows, size=1):
    for dy, word in enumerate(rows):
        for j in range(5):
            if (16 >> j) & word:
                u = x + size * j
                v = y + size * dy
                d.rectangle((u, v, u + size - 1, v + size - 1), fill=255)


def draw(code, t, dt):
    img = Image.new("L", (48, 30), 0)
    d = ImageDraw.Draw(img)
    for j, letter in enumerate(code):
        glyph(d, 1 + j * 6, 1, LETTERS[letter])
    if code == "RKV":
        # A small satellite crosses an ice ridge.
        d.line([(19, 7), (24, 3), (28, 6), (33, 1), (38, 6), (42, 4), (46, 7)], 255)
        x = 21 + t * 3
        d.line([(x - 1, 1), (x + 1, 1)], 255)
        d.line([(x, 0), (x, 2)], 255)
    elif code == "LIS":
        # A ferry under a suspension bridge.
        d.line([(19, 1), (27, 4), (32, 4), (40, 1), (46, 4)], 255)
        for x in (21, 40):
            d.line([(x, 0), (x, 6)], 255)
        x = 20 + t * 3
        d.line([(x, 6), (x + 3, 6)], 255)
        d.line([(x + 1, 7), (x + 2, 7)], 255)
    else:
        # A moving sun over the water.
        y = (6, 5, 4, 3, 2, 3, 4, 5, 6)[t]
        d.ellipse((19 + 3 * t, y - 2, 23 + 3 * t, y + 2), fill=255)
        for x in range(19, 45, 5):
            d.line([(x, 7), (x + 2, 7)], 255)
    d.line([(1, 9), (46, 9)], 255)
    for x, c in zip((1, 12, 26, 37), dt.strftime("%H%M")):
        glyph(d, x, 11, DIGITS[int(c)], 2)
    for y in (14, 20):
        d.rectangle((23, y, 24, y + 1), fill=255)
    for k in range(9):
        x = 2 + 5 * k
        if t == k:
            d.rectangle((x, 26, x + 3, 29), fill=255)
        else:
            d.line((x, 28, x + 3, 28), 255)
    return img


def main():
    root = Path(__file__).resolve().parent
    start = datetime.fromisoformat("2027-06-21T12:25:00Z")
    source = json.loads((root / "atlantic.json").read_text())
    tracks = []
    for track, code in zip(source["tracks"], ("RKV", "LIS", "DKR")):
        loc = track["site"]
        pictures = [
            draw(code, t, (start + timedelta(minutes=t * 9)).astimezone(ZoneInfo(loc["zone"])))
            for t in range(9)
        ]
        tracks.append(
            dict(
                site=loc,
                label="Local postmark",
                start=track["start"],
                minutes=9,
                frames=save(code.lower(), pictures),
            )
        )
    write(
        "postmarks",
        dict(
            title="Twenty-seven postmarks",
            size=[48, 30],
            tracks=tracks,
            search=dict(
                pitches=[3.2],
                gaps=[10.0],
                apertures=[0.32],
                rolls=[65],
                normals=[[174.9570750378289, 74.46435937503102]],
                hold_seconds=0,
                shortlist=1,
                error=0.10,
                contrast=4.0,
            ),
        ),
    )
    certificate = json.loads((root.parent / "studies/joint.json").read_text())["9"]["partition"][
        "owners"
    ]
    write("owners", certificate)


if __name__ == "__main__":
    main()
