"""Render the changing-light experiment from Studio's optical coefficients."""

import argparse
import json
from pathlib import Path

import numpy as np
from movie import PALETTE, label, panel
from PIL import Image, ImageDraw

from sunpost.bundle import read
from sunpost.encode import readback
from sunpost.project import json_text

SIZE = (1280, 616)


def mix(t):
    # A hypothetical common illumination change, one value per minute.
    u = np.clip((abs(t - 36) - 3) / 20, 0, 1)
    return float(((1 - np.cos(np.pi * u)) * 0.5) ** 1.7)


def shot(d, time, weight, levels, white):
    im = Image.new("L", SIZE, 7)
    g = ImageDraw.Draw(im)
    label(g, (32, 41), "Sunpost", 26, 248, True, "lm")
    label(g, (184, 41), "The lighthouse", 19, 185, False, "lm")
    label(g, (1248, 41), "OPTICAL SIMULATION   /   21 JUN 2027", 14, 175, True, "rm")
    g.line((32, 77, 1248, 77), fill=55)
    for i, track in enumerate(d["tracks"]):
        x = 32 + 416 * i
        label(g, (x, 118), track["name"], 25, 247, True, "lm")
        label(g, (x + 384, 118), f"{levels[i].max():.1f} cd/m²", 16, 174, False, "rm")
    label(g, (32, 425), "Overcast", 16, 205, False, "lm")
    label(g, (1248, 425), "Clear sun", 16, 205, False, "rm")
    x0, x1 = 144, 1136
    p = x0 + round(weight * (x1 - x0))
    for start, stop, shade in [(x0, x1, 51), (x0, p, 190)]:
        g.line((start, 425, stop, 425), fill=shade, width=3)
    g.ellipse((p - 7, 418, p + 7, 432), fill=255)
    g.line((32, 469, 1248, 469), fill=55)
    for x, k, v in [
        (32, "UTC", time[11:16]),
        (325, "Direct normal", f"{weight * 80000:,.0f} lx"),
        (639, "Diffuse on film", f"{18000 - weight * 10000:,.0f} lx"),
        (950, "Light at viewer", f"{10 + 5 * weight:.1f} lx"),
    ]:
        label(g, (x, 501), k, 16, 174, False, "lm")
        label(g, (x, 537), v, 26, 246, True, "lm")
    label(
        g,
        (32, 582),
        "All three copies have the same films. The light fields change together.",
        15,
        178,
        False,
        "lm",
    )
    label(g, (1248, 582), f"White point   {white:.1f} cd/m²", 15, 178, False, "rm")
    a = 128 + np.array(im, dtype=np.uint8) // 2
    for i, L in enumerate(levels):
        x = 32 + i * 416
        a[148:388, x : x + 384] = panel(L, white)
    pic = Image.fromarray(a)
    pic.putpalette(PALETTE)
    return pic


def render(path, folder):
    html = Path(path).read_text()
    d = json.loads(
        html.split('<script id="edition" type="application/json">')[1].split("</script>")[0]
    )
    assert (len(d["tracks"]), d["width"], d["height"], d["segments"]) == (3, 48, 30, 12)
    assert [d["lighting"][key] for key in ("direct", "front", "viewer", "sky", "room")] == [
        80000,
        8000,
        15,
        18000,
        10,
    ]
    parent = read(folder)
    j, p = parent.job, parent.plate
    exact = readback(parent.H, parent.mask, p, j.light, p.mount.project(j.vectors)[1])[1]
    source = np.vstack((np.ravel(parent.stats["cloud"]["target"]), j.y, np.ones(j.y.shape[1])))
    sky = np.einsum("ij,ji->j", source, d["sky"])
    assert np.allclose(sky, np.ravel(parent.stats["cloud"]["luminance"]), atol=1e-9)
    W = d["lighting"]["white"]
    C = d["lighting"]["skyWhite"]
    frames = []
    stats = []
    for i in range(73):
        alpha = mix(i)
        rows = [x["samples"][i] for x in d["tracks"]]
        assert all(x["utc"] == rows[0]["utc"] for x in rows)
        actual = np.array([x["light"] for x in rows]) @ source
        if i % 12 == 0:
            assert np.max(abs(actual.reshape(3, 30, 48) - exact[i // 12 :: 7])) < 1e-8
        result = (actual * alpha + sky * (1 - alpha)).reshape(3, 30, 48)
        scale = alpha * W + (1 - alpha) * C
        frames.append(shot(d, rows[0]["utc"], alpha, result, scale))
        stats.append(
            dict(
                utc=rows[0]["utc"],
                sun_weight=alpha,
                white_cd=scale,
                peak_cd=result.max(axis=(1, 2)),
            )
        )
    return frames, stats


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("studio", type=Path)
    p.add_argument("edition", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists() or a.report.exists():
        raise FileExistsError("Choose new destinations")
    frames, stats = render(a.studio, a.edition)
    delays = [125 if i % 12 else 680 for i in range(len(frames))]
    delays[36] = 1350
    with a.out.open("xb") as f:
        frames[0].save(
            f,
            format="GIF",
            save_all=True,
            append_images=frames[1:],
            duration=delays,
            loop=0,
            disposal=1,
            optimize=False,
        )
    with Image.open(a.out) as im:
        assert im.n_frames == 73
        for i in range(73):
            im.seek(i)
            assert np.array_equal(
                np.asarray(im.convert("RGB")), np.asarray(frames[i].convert("RGB"))
            )
    with a.report.open("x") as f:
        f.write(json_text(stats))
