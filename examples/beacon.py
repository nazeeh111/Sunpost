"""Create the fourth, low-ambient still for the paired Atlantic code."""

import json
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent


def beacon():
    plate = Image.new("L", (48, 30), 0)
    d = ImageDraw.Draw(plate)
    # Cones of light are bounded by the top edge of the night sky.
    d.polygon([(19, 7), (0, 2), (0, 10), (19, 8)], 255)
    d.polygon([(29, 7), (47, 2), (47, 10), (29, 8)], 255)
    # Lantern and catwalk.
    d.line((24, 1, 24, 4), 255)
    d.polygon([(20, 5), (24, 3), (28, 5)], 255)
    d.rectangle((22, 7, 26, 8), 255)
    d.line((19, 10, 29, 10), 255)
    d.line((19, 9, 19, 10), 255)
    d.line((29, 9, 29, 10), 255)
    # Striped tower and a doorway.
    d.polygon([(22, 11), (26, 11), (28, 23), (20, 23)], 255)
    for h in (15, 20):
        d.line((19, h, 29, h - 3), 0, 2)
    d.rectangle((23, 21, 24, 23), 0)
    # Headland, breakers and the reflected light.
    d.polygon([(9, 25), (16, 22), (18, 22), (23, 24), (33, 22), (39, 25)], 255)
    for x, y, n in [
        (0, 23, 5),
        (7, 23, 4),
        (40, 23, 7),
        (3, 26, 6),
        (38, 26, 4),
        (46, 26, 1),
        (18, 27, 11),
        (21, 29, 5),
        (9, 28, 4),
        (33, 28, 6),
        (42, 28, 2),
    ]:
        d.line((x, y, x + n, y), 255)
    for x, y in [(6, 15), (34, 18), (11, 13)]:
        d.line([(x - 2, y - 1), (x, y), (x + 2, y - 1)], 255)
    return plate


if __name__ == "__main__":
    source = json.loads((HERE / "atlantic.json").read_text(encoding="utf-8"))
    source.update(
        title="The lighthouse",
        lighting=dict(viewer_lux=15, diffuse_lux=8000),
        search=dict(
            pitches=[4.9],
            cells=52,
            gaps=[13.185],
            apertures=[0.34],
            normals=[[158.19, 71.82]],
            rolls=[7.51],
            shortlist=1,
            hold_seconds=60,
            error=0.1,
            contrast=4.0,
            max_plate_mm=[298, 208],
        ),
    )
    (HERE / "duplex.json").write_text(
        json.dumps(source, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    beacon().save(HERE / "frames/beacon.png")
