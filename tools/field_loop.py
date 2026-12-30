"""Encode and inspect the time series rendered by tools/field_movie.cjs."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from PIL import Image

from sunpost.project import json_text


def encode(folder, out, report):
    if out.exists() or report.exists():
        raise FileExistsError("Choose fresh figure paths")
    data = json.loads((folder / "records.json").read_bytes())
    rows = data["samples"]
    if [r["minute"] for r in rows] != list(range(693, 748)):
        raise ValueError("Bad clock sequence")
    w, h = data["canvas"]
    atlas = Image.new("RGB", (w, h * 4))
    for j, k in enumerate([0, 13, 27, 54]):
        with Image.open(folder / rows[k]["file"]) as image:
            atlas.paste(image, (0, j * h))
    palette = atlas.quantize(256, method=Image.Quantize.MEDIANCUT)
    frames = []
    for row in rows:
        with Image.open(folder / row["file"]) as image:
            assert image.size == (w, h)
            frames.append(image.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE))
    durations = [v["duration_ms"] for v in rows]
    frames[0].save(
        out,
        save_all=True,
        append_images=frames[1:],
        loop=0,
        duration=durations,
        optimize=False,
        disposal=1,
        palette=frames[0].getpalette(),
    )
    with Image.open(out) as image:
        assert image.n_frames == len(rows)
        for i, t in enumerate(durations):
            image.seek(i)
            assert image.info["duration"] == t
    data["gif_sha256"] = sha256(out.read_bytes()).hexdigest()
    for row in rows:
        del row["file"]
    report.write_text(json_text(data), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("gif", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    encode(args.source, args.gif, args.report)
