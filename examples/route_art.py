"""Draw five original 11 × 8 animations and the reference requests."""

import argparse
import json
from pathlib import Path

from PIL import Image

# Latitude, east longitude, civil zone. All timings are apparent unless stated.
ANNUAL = [
    ("Amman", 31.95, 35.93, "Asia/Amman"),
    ("Blacksburg", 37.23, -80.41, "America/New_York"),
    ("Cape Town", -33.92, 18.42, "Africa/Johannesburg"),
]
VOYAGE = [
    ("Reykjavík", 64.1466, -21.9426, "Atlantic/Reykjavik", "2028-06-21"),
    ("Kiritimati", 1.8721, -157.4278, "Pacific/Kiritimati", "2028-03-20"),
    ("Ushuaia", -54.8019, -68.3030, "America/Argentina/Ushuaia", "2028-12-21"),
]


def artwork(track, i):
    # In the same cycle a bird lifts off, an arch spans the river and a swimmer dives.
    p = Image.new("L", (11, 8))

    def paint(x, y, *rows):
        for j, row in enumerate(rows):
            for k, mark in enumerate(row):
                if mark == "#" and 0 <= x + k < 11 and 0 <= y + j < 8:
                    p.putpixel((x + k, y + j), 255)

    if track == 0:
        paint(0, 7, "###...###..")
        shape = [
            ["....##", "###.###", ".####", "...#."],
            ["#.....#", ".#...#.", "..####.", "....#.."],
            ["##...##", "..#.#..", "...#..."],
        ][i]
        paint(2 * i, [3, 1, 0][i], *shape)
    if track == 1:
        paint(0, 6, "..##...##..", "##...##..##")
        paint(0, 2, ".##.....##.", "#.#.....#.#", "..#.....#..", "..#.....#..")
        if i >= 1:
            paint(2, 1, "##...##", "#.....#")
        if i == 2:
            paint(4, 0, "###")
            paint(0, 3, "###########")
    if track == 2:
        paint(0, 7, "##..##..##." if i != 1 else "..##..##..#")
        shape = [
            ["....##.", "...###.", "..####.", ".###...", "##....."],
            ["..####..", ".##..###", "#....###"],
            ["...#...", "#..#..#", ".#...#.", "..###.."],
        ][i]
        paint([0, 2, 3][i], [1, 1, 3][i], *shape)
    if track == 3:
        # A pulse opens, fills and sends out four sparks.
        for size, rows in enumerate(
            (
                [".....", "##.##", "#####", ".###.", "..#.."],
                [
                    "..##...##..",
                    ".####.####.",
                    "###########",
                    "###########",
                    ".#########.",
                    "..#######..",
                    "...#####...",
                    ".....#.....",
                ],
                [
                    ".#.......#.",
                    "...##.##...",
                    "..#..#..#..",
                    "#.#.....#.#",
                    "...#...#...",
                    "....#.#....",
                    ".#...#...#.",
                    "...........",
                ],
            )
        ):
            if i == size:
                paint((11 - len(rows[0])) // 2, (8 - len(rows)) // 2, *rows)
    if track == 4:
        # A sloop passes in front of the waves.
        paint(i * 2, 0, "...#...", "..##...", ".###.#.", "####.##", "...#...", "#######", ".#####.")
        paint(0, 7, ["##..##..##.", ".##..##..##", "..##..##..#"][i])
    return p


def draw(folder):
    (folder / "frames").mkdir(parents=True, exist_ok=True)
    movies = []
    for i, slug in enumerate(("flight", "crossing", "dive", "pulse", "sloop")):
        path = f"frames/{slug}.gif"
        frames = [artwork(i, j) for j in range(3)]
        frames[0].save(
            folder / path,
            save_all=True,
            append_images=frames[1:],
            duration=600,
            loop=0,
            disposal=2,
            optimize=False,
        )
        movies.append(path)
    for name, title, places in [
        ("crossing", "Flight, bridge and dive", ANNUAL),
        ("voyage", "Islands and high latitudes", VOYAGE),
    ]:
        tracks = []
        for i, (city, lat, lon, zone, *dates) in enumerate(places):
            tracks.append(
                dict(
                    name=city,
                    lat=lat,
                    lon=lon,
                    zone=zone,
                    date=dates[0] if dates else "annual",
                    start="11:00",
                    every=60,
                    frames=movies[i],
                )
            )
        job = dict(
            title=title,
            size=[11, 8],
            max_mm=[405, 285],
            hold=3,
            step=5,
            move=90 if name == "crossing" else 60,
            light="hood",
            tracks=tracks,
        )
        (folder / (name + ".json")).write_text(
            json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
        if name == "crossing":
            two = [dict(t, date="2027-06-21", start="11:20", every=40) for t in tracks[:2]]
            design = dict(
                title="Solstice / Two cities, one clock",
                size=[11, 8],
                max_mm=[285, 198],
                family="periodic",
                guard=["11:14", "12:46"],
                extend=60,
                hold=3,
                move=0,
                tracks=two,
                light="booth",
            )
            (folder / "solstice.json").write_text(
                json.dumps(design, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
            )
            design.update(
                title="Daylight / Pulse and passage",
                guard=["11:04", "12:56"],
                fins=True,
                hold=2,
                tracks=[
                    dict(t, start="11:33", every=27, frames=movies[3 + i])
                    for i, t in enumerate(two)
                ],
            )
            (folder / "daylight.json").write_text(
                json.dumps(design, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True)
    draw(args.out)
