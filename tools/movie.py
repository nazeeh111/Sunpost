"""Render actual mask transport, including in-betweens, to an indexed-color loop.

This is a data visualization. The only source for screen brightness is plate.npz
plus the light model. Target pictures are used solely to score the trajectory.
"""

import argparse
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import reportlab
from PIL import Image, ImageDraw, ImageFont

from sunpost.bundle import read
from sunpost.cloud import sky_screen
from sunpost.encode import simulate
from sunpost.project import json_text
from sunpost.solar import instant

FONT = Path(reportlab.__file__).parent / "fonts"
W, H = 1280, 548
STEP = 8
PALETTE = [
    int(round(n * v / 127))
    for rgb in [(255, 213, 135), (255, 255, 255)]
    for n in range(128)
    for v in rgb
]


def label(g, xy, text, size, shade=248, bold=False, anchor="la"):
    font = ImageFont.truetype(str(FONT / ("VeraBd.ttf" if bold else "Vera.ttf")), size)
    g.text(xy, text, fill=shade, font=font, anchor=anchor)


def meter(d, overcast):
    p = d.plate
    light = d.job.light
    if overcast:
        a = d.stats["cloud"]
        room, front = a["viewer_lux"], a["diffuse_lux"]
    else:
        room, front = light.viewer_lux, light.direct_lux + light.diffuse_lux
    return (
        light.reflect * room
        + light.transmit * light.clear**2 * (p.fill + light.black / light.clear) * front
    ) / np.pi


def panel(L, scale):
    """Linear illuminance to the shared amber sRGB scale, with one pixel gutters."""
    x = np.clip(L / scale, 0, 1)
    amp = np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)
    pix = np.repeat(np.repeat(np.rint(amp * 127).astype(np.uint8), STEP, axis=0), STEP, axis=1)
    pix[STEP - 1 :: STEP, :] = 128
    pix[:, STEP - 1 :: STEP] = 128
    return pix


def shot(d, t, exposure, ts, overcast=False):
    # Render labels in grayscale then assign the warm half of the palette to data only.
    surf = Image.new("L", (W, H), 9)
    g = ImageDraw.Draw(surf)
    for i in range(3):
        x, y = 34, 28 + 7 * i
        g.line([(x, y + 7), (x + 14, y + 14), (x + 28, y + 7)], fill=245, width=2)
    g.polygon([(34, 35), (48, 28), (62, 35), (48, 42)], fill=232)
    g.ellipse((45, 32, 50, 37), fill=10)
    label(g, (75, 43), "Sunpost", 27, bold=True, anchor="lm")
    label(g, (230, 44), "Atlantic correspondence", 18, 177, anchor="lm")
    label(g, (W - 36, 43), "SIMULATION     /     21 JUN 2027", 14, 184, anchor="rm")
    g.line((32, 79, W - 32, 79), fill=49)
    start = ts[0]
    time = ts[t]
    tracks = [e for e in d.job.events if e.frame == 0]
    for i, e in enumerate(tracks):
        x = 32 + 416 * i
        label(g, (x, 122), e.site.name, 25, bold=True, anchor="lm")
        label(
            g,
            (x + 384, 122),
            time.astimezone(ZoneInfo(e.site.zone)).strftime("%H:%M"),
            17,
            215,
            anchor="rm",
        )
        desc = "The same letter" if overcast else e.label
        label(g, (x, 418), desc, 16, 215, anchor="lm")
        label(g, (x + 384, 418), f"{exposure[i].max():.1f} cd/m²", 15, 160, anchor="rm")
    g.line((32, 452, W - 32, 452), fill=51)
    label(g, (32, 494), "Overcast" if overcast else "Direct sun", 17, bold=True, anchor="lm")
    label(g, (W - 32, 494), time.strftime("%H:%M:%S UTC"), 18, bold=True, anchor="rm")
    x0, x1 = 195, W - 235
    progress = (time - start) / (ts[-1] - start)
    end = x0 + round((x1 - x0) * progress)
    g.line((x0, 493, x1, 493), fill=66, width=2)
    g.line((x0, 493, end, 493), fill=231, width=2)
    for i in range(7):
        x = x0 + round((x1 - x0) * i / 6)
        g.ellipse((x - 3, 490, x + 3, 496), fill=234 if x <= end else 94)
    g.ellipse((end - 6, 487, end + 6, 499), fill=255)
    frame = 128 + np.array(surf, dtype=np.uint8) // 2
    for i, screen in enumerate(exposure):
        x = 32 + 416 * i
        frame[151:391, x : x + 384] = panel(screen, meter(d, overcast))
    result = Image.fromarray(frame)
    result.putpalette(PALETTE)
    return result


def timeline(d, step_seconds=30, collect=False):
    j, p, m = d.job, d.plate, d.mask
    len(j.events)
    tracks = sorted(set(x.track for x in j.events))
    J = []
    exposure = []
    for k in tracks:
        evs = [x for x in j.events if x.track == k]
        stop = instant(evs[-1].utc)
        start = instant(evs[0].utc)
        ts = [
            start + timedelta(seconds=u)
            for u in range(0, int((stop - start).total_seconds()) + 1, step_seconds)
        ]
        suns, states, t, luminance = simulate(j, p, m, evs[0].site, ts, oversample=3)
        if any(s != "modeled" for s in states):
            raise AssertionError("Out of the usable field")
        if collect:
            exposure.append(luminance)
        # Compare against all images (including frames from every other city).
        MAE = np.array([np.abs(frame - j.targets).mean((1, 2)) for frame in t])
        nearest = np.argmin(MAE, axis=1)
        wrong = [i for i, a in enumerate(nearest) if j.events[a].track != k]
        frame = np.array([j.events[a].frame + 1 for a in nearest])
        resp = MAE.min(1)
        same = (t > 0.5) == j.targets[nearest]
        row = dict(
            name=evs[0].site.name,
            n=len(ts),
            off_track=wrong,
            monotone=bool((np.diff(frame) >= 0).all()),
            visits=np.unique(frame),
            largest_nearest_mae=float(resp.max()),
            peak_cd=luminance.max((1, 2)),
            nearest_frame=frame,
            times=[tt.isoformat() for tt in ts],
            nearest_mae=resp,
            complete_binary_match=same.all((1, 2)).astype(int),
        )
        J.append(row)
        print(
            row["name"],
            len(wrong),
            "out of track",
            row["monotone"],
            row["largest_nearest_mae"],
            flush=True,
        )
    return J, ts, np.asarray(exposure)


def movie(folder, out):
    d = read(folder)
    record, ts, x = timeline(d, collect=True)
    assert d.job.size == (48, 30) and len(record) == 3 and "cloud" in d.stats
    assert all(row["times"] == record[0]["times"] for row in record)
    # Clear and diffuse states get separate exposures, shared by the three cities.
    cloud = d.stats["cloud"]
    L = sky_screen(d, cloud["diffuse_lux"], cloud["viewer_lux"])
    frames = [shot(d, i, x[:, i], ts) for i in range(len(ts))]
    frames.append(shot(d, len(ts) - 1, np.array([L] * 3), ts, True))
    durations = [60] * (len(frames) - 1) + [2200]
    durations[0] = 400
    durations[-2] = 650
    frames[len(ts) // 2].save(out / "sun.png")
    frames[-1].save(out / "sky.png")
    frames[0].save(
        out / "Sunpost.gif",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        disposal=1,
        optimize=False,
    )
    with Image.open(out / "Sunpost.gif") as film:
        assert film.n_frames == len(frames)
        for n in [0, 24, 57, len(ts) // 2, len(ts) - 1, len(ts)]:
            film.seek(n)
            assert np.array_equal(np.array(film.convert("RGB")), np.array(frames[n].convert("RGB")))
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("editions", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    r = dict(step_seconds=30, letter=movie(a.editions / "letter", a.out))
    for folder in ("atlantic", "bright"):
        r[folder] = timeline(read(a.editions / folder))[0]
    a.report.write_text(json_text(r))
