"""Six separate paths on the identical, level plate. Each clock is local."""

import argparse
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from movie import PALETTE, label, meter, timeline
from PIL import Image, ImageDraw

from sunpost.bundle import read
from sunpost.project import json_text
from sunpost.solar import instant

WIDTH, HEIGHT = 1280, 877


def shot(d, k, maps):
    surf = Image.new("L", (WIDTH, HEIGHT), 9)
    g = ImageDraw.Draw(surf)
    for i in range(3):
        x, y = 34, 28 + 7 * i
        g.line([(x, y + 7), (x + 14, y + 14), (x + 28, y + 7)], fill=245, width=2)
    g.polygon([(34, 35), (48, 28), (62, 35), (48, 42)], fill=232)
    g.ellipse((45, 32, 50, 37), fill=10)
    label(g, (75, 43), "Sunpost", 27, bold=True, anchor="lm")
    label(g, (230, 44), "Six stops to Blacksburg", 18, 177, anchor="lm")
    label(g, (WIDTH - 32, 43), "SIMULATION     /     20 MAR 2027", 14, 184, anchor="rm")
    g.line((32, 79, WIDTH - 32, 79), fill=49)
    g.line((32, 785, WIDTH - 32, 785), fill=49)
    origins = []
    for i, e in enumerate([e for e in d.job.events if e.frame == 0]):
        s = e.site
        x = 32 + 416 * (i % 3)
        y = 120 + 344 * (i // 3)
        time = (instant(e.utc) + timedelta(minutes=k)).astimezone(ZoneInfo(s.zone))
        label(g, (x, y), s.name, 24, bold=True, anchor="lm")
        label(g, (x + 384, y), time.strftime("%H:%M"), 18, 223, anchor="rm")
        label(g, (x, y + 296), e.label, 16, 216, anchor="lm")
        label(g, (x + 384, y + 296), f"{maps[i].max():.1f} cd/m²", 15, 166, anchor="rm")
        origins.append((x, y + 28))
    label(g, (32, 828), "Local clocks", 17, bold=True, anchor="lm")
    label(g, (WIDTH - 32, 828), f"{k:02d} / 64 min", 18, bold=True, anchor="rm")
    x0, x1 = 187, WIDTH - 189
    end = x0 + round((x1 - x0) * k / 64)
    g.line((x0, 828, x1, 828), fill=75, width=2)
    g.line((x0, 828, end, 828), fill=234, width=2)
    for i in range(5):
        x = x0 + round((x1 - x0) * i / 4)
        g.ellipse((x - 3, 825, x + 3, 831), fill=234 if x <= end else 125)
    g.ellipse((end - 6, 822, end + 6, 834), fill=255)
    pixels = 128 + np.asarray(surf) // 2
    full = meter(d, False)
    for (x, y), L in zip(origins, maps):
        a = np.clip(L / full, 0, 1)
        amp = np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)
        patch = np.repeat(np.repeat(np.rint(amp * 127).astype(np.uint8), 12, 0), 12, 1)
        patch[11::12, :] = 128
        patch[:, 11::12] = 128
        pixels[y : y + 240, x : x + 384] = patch
    result = Image.fromarray(pixels)
    result.putpalette(PALETTE)
    return result


def run(folder, out, report):
    d = read(folder)
    scores, ts, x = timeline(d, step_seconds=60, collect=True)
    if not all(
        len(t["times"]) == 65 and t["monotone"] and not t["off_track"] and len(t["visits"]) == 5
        for t in scores
    ):
        raise ValueError("One of the six screen readouts does not track its own sequence")
    assert x.shape == (6, 65, 20, 32) and d.plate.mount.el == 90
    frames = [shot(d, i, x[:, i]) for i in range(len(ts))]
    fp = out / "Six-stops.gif"
    frames[32].save(out / "six-stops.png")
    frames[0].save(
        fp,
        save_all=True,
        append_images=frames[1:],
        loop=0,
        disposal=1,
        duration=[640] + [120] * 63 + [1450],
        optimize=False,
    )
    with Image.open(fp) as film:
        assert film.n_frames == 65
        for k in range(len(frames)):
            film.seek(k)
            if film.convert("RGB").tobytes() != frames[k].convert("RGB").tobytes():
                raise ValueError(f"Rendered screen {k} changed on GIF export")
    report.write_text(json_text(scores))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    run(args.folder, args.out, args.report)
