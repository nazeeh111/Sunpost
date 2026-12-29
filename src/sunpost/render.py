"""Photometric simulation output. Pixel brightness has one fixed scale across a run."""

import csv
from datetime import timedelta

import numpy as np
from PIL import Image

from .bundle import new_directory
from .encode import simulate
from .solar import instant


def rgb(L, white):
    if not np.isfinite(white) or white <= 0:
        raise ValueError("A positive white luminance is required")
    linear = np.clip(L / white, 0, 1)
    tone = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    return np.uint8(np.rint(tone[:, :, None] * np.array([255, 213, 135])))


def render(
    d, site, when, folder, *, count=1, step=60, light=None, registration=(0.0, 0.0), white=None
):
    """Emit a CSV and fixed-exposure PNGs. Omit images outside modeled coverage."""
    if count < 1 or not np.isfinite(step) or step <= 0:
        raise ValueError("Use positive count and step in seconds")
    times = [instant(when, site.zone) + timedelta(seconds=i * step) for i in range(count)]
    suns, status, t, L = simulate(
        d.job, d.plate, d.mask, site, times, registration=registration, light=light
    )
    if white is None:
        white = max(1, sum(d.job.light.factors(1, d.plate.fill)))
    with new_directory(folder) as target:
        np.savez_compressed(target / "measurements.npz", throughput=t, luminance=L)
        frames = []
        with (target / "samples.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "utc",
                    "status",
                    "azimuth_deg",
                    "elevation_deg",
                    "min_cd_m2",
                    "max_cd_m2",
                    "nearest_event_by_direct_mae",
                    "direct_mae",
                    "filename",
                    "white_cd_m2",
                ]
            )
            for i, st in enumerate(status):
                meta = [times[i].isoformat(), st, suns[i].az, suns[i].el]
                if st in ("outside", "grazing"):
                    w.writerow(meta + [None] * 5 + [white])
                    continue
                name = f"sample-{i:04d}.png"
                im = Image.fromarray(rgb(L[i], white))
                w0, h0 = im.size
                scale = max(1, min(20, 960 // max(im.size)))
                im = im.resize((w0 * scale, h0 * scale), Image.Resampling.NEAREST)
                im.save(target / name)
                frames.append(im)
                err = abs(d.job.targets - t[i]).mean(axis=(1, 2))
                valid = st == "modeled"
                w.writerow(
                    meta
                    + [
                        float(L[i].min()),
                        float(L[i].max()),
                        int(err.argmin()) + 1 if valid else None,
                        float(err.min()) if valid else None,
                        name,
                        white,
                    ]
                )
        if 1 < len(frames) == len(times):
            frames[0].save(
                target / "time-lapse.gif",
                save_all=True,
                append_images=frames[1:],
                duration=150,
                loop=0,
                disposal=2,
            )
    return {s: status.count(s) for s in set(status)}


def render_sky(d, folder, *, diffuse=None, viewer=None, white=None):
    from .cloud import sky_screen

    layer = d.stats.get("cloud", {})
    if diffuse is None:
        diffuse = layer.get("diffuse_lux", 20000.0)
    if viewer is None:
        viewer = layer.get("viewer_lux", d.job.light.viewer_lux)
    L = sky_screen(d, diffuse, viewer)
    if white is None:
        white = max(1, float(L.max()))
    with new_directory(folder) as target:
        im = Image.fromarray(rgb(L, white))
        k = max(1, min(20, 960 // max(im.size)))
        im.resize((im.width * k, im.height * k), Image.Resampling.NEAREST).save(
            target / "overcast.png"
        )
        np.savez_compressed(
            target / "measurements.npz",
            luminance=L,
            diffuse_lux=diffuse,
            viewer_lux=viewer,
            white_cd_m2=white,
        )
    return dict(
        min_cd_m2=float(L.min()),
        max_cd_m2=float(L.max()),
        white_cd_m2=white,
        diffuse_lux=diffuse,
        viewer_lux=viewer,
    )
