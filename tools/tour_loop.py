"""Encode the original simulated RGB frames using a shared palette."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

from PIL import Image

from sunpost.project import json_text


def save(folder, file, report):
    source = json.loads((folder / "tour.json").read_text())
    rows = source["samples"]
    if file.exists() or report.exists():
        raise FileExistsError("Use fresh outputs")
    if len(rows) != 111:
        raise ValueError("Incomplete scene")
    if not all(
        r["minute"] == 2 * (i % 37) and r["turn"] == [130, 0, -95][i // 37]
        for i, r in enumerate(rows)
    ):
        raise ValueError("Wrong scene order")
    sizes = tuple(source["canvas"])
    base = Image.new("RGB", (sizes[0], sizes[1] * 3))
    for i, k in enumerate([10, 55, 101]):
        with Image.open(folder / rows[k]["file"]) as image:
            base.paste(image, (0, i * sizes[1]))
    palette = base.quantize(256, method=Image.Quantize.MEDIANCUT)
    frames = []
    for row in rows:
        with Image.open(folder / row["file"]) as image:
            if image.size != sizes:
                raise ValueError("Different frame size")
            frames.append(image.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE))
    durations = [r["duration_ms"] for r in rows]
    frames[0].save(
        file,
        save_all=True,
        append_images=frames[1:],
        loop=0,
        duration=durations,
        optimize=False,
        disposal=1,
        palette=frames[0].getpalette(),
    )
    with Image.open(file) as image:
        if image.n_frames != len(rows):
            raise ValueError("Lost frames")
        for i in range(len(rows)):
            image.seek(i)
            if (
                image.info["duration"] != durations[i]
                or image.convert("RGB").tobytes() != frames[i].convert("RGB").tobytes()
            ):
                raise ValueError(f"Bad GIF reconstruction at {i}")
    source["gif_sha256"] = sha256(file.read_bytes()).hexdigest()
    report.write_text(json_text(source))
    return len(rows), file.stat().st_size


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    a = p.parse_args()
    print(save(a.folder, a.out, a.report))
