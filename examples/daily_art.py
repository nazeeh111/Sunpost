"""Draw the original two hemisphere stories and solar-hour numerals."""

import json
from pathlib import Path

from PIL import Image

TYPE = {
    0: ["111", "101", "101", "101", "111"],
    1: ["010", "110", "010", "010", "111"],
    2: ["111", "001", "111", "100", "111"],
    3: ["111", "001", "111", "001", "111"],
    4: ["101", "101", "111", "001", "001"],
}

BLOOM = [
    [
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
        "...##....",
        "..####...",
        "#########",
    ],
    [
        ".........",
        ".........",
        ".........",
        ".........",
        ".........",
        ".....###.",
        "....###..",
        "....#....",
        "...###...",
        "#########",
    ],
    [
        ".........",
        ".........",
        ".........",
        "...#.....",
        "....#....",
        ".##.#.##.",
        ".#######.",
        "....#....",
        "....#....",
        "#########",
    ],
    [
        ".........",
        "....#....",
        "..#####..",
        "...###...",
        "....#....",
        ".##.#.##.",
        ".#######.",
        "....#....",
        "....#....",
        "#########",
    ],
    [
        "...###...",
        "..##.##..",
        ".##...##.",
        "..##.##..",
        "...###...",
        ".##.#.##.",
        ".#######.",
        "....#....",
        "....#....",
        "#########",
    ],
]


def boat(i):
    pixels = set()
    x = i + 2
    for y in range(2, 7):
        pixels.add((x, y))
        for j in range(1, 1 + min(2, (y - 1) // 2)):
            pixels.add((x - j, y))
        if y >= 4:
            pixels.add((x + 1, y))
    for u in range(x - 2, x + 3):
        pixels.add((u, 7))
    for u in range(x - 1, x + 2):
        pixels.add((u, 8))
    for j in range(0, 9):
        if (j + i) % 3 != 0:
            pixels.add((j, 9))
    return ["".join("#" if (u, v) in pixels else "." for u in range(9)) for v in range(10)]


def frame(i, north):
    panel = Image.new("L", (18, 10), 0)
    icon = BLOOM[i] if north else boat(i)
    for y, line in enumerate(icon):
        for x, c in enumerate(line):
            if c == "#":
                panel.putpixel((x, y), 255)
    for x0, digit in [(10, 1), (14, i)]:
        for y, row in enumerate(TYPE[digit]):
            for x, d in enumerate(row):
                if d == "1":
                    panel.putpixel((x0 + x, 2 + y), 255)
    # A fixed bright fiducial at the far right, a moving dot and a dark gap.
    panel.putpixel((17, 0), 255)
    panel.putpixel((11 + i, 9), 255)
    return panel


def draw(folder):
    out = folder / "frames"
    out.mkdir(exist_ok=True, parents=True)
    job = dict(
        title="Meridian / Bloom and passage",
        size=[18, 10],
        config=dict(latitude_mdeg=[31500, 37500], minutes=[-120, -60, 0, 60, 120]),
    )
    for track in ("north", "south"):
        frames = []
        for i in range(5):
            name = f"meridian-{track}-{i + 1}.png"
            frame(i, track == "north").save(out / name)
            frames.append("frames/" + name)
        job[track] = frames
    (folder / "meridian.json").write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    job["strip"] = True
    (folder / "observatory.json").write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path, help="Fresh destination for examples")
    ns = p.parse_args()
    ns.out.mkdir(parents=True)
    draw(ns.out)
