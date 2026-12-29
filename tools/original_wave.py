"""Local scalar diffraction check of the exact Sunpost.html positives.

Unlike the geometric audit, this is a convergence study on selected physical
apertures. The finite front pattern near each probe is extended periodically.
Tests vary the crop and Fourier cutoff. Flux is relative to a clear entrance
plane. Our independent reference recomputes the complex propagation phase
for each Sun ray. No original image or mask is written.
"""

import argparse
import hashlib
import json
from math import pi
from pathlib import Path

import numpy as np
from check_original import LOCATIONS, Direct, extract, local_from_equatorial
from wave_reference import disk

from sunpost.optics import SPECTRUM
from sunpost.project import json_text

GAP = 10.0


def field_series(rects, length, n):
    """Fourier coefficients of the indicator union on a local periodic square.

    Coordinates in rects are relative to the central ray at the front plane.
    Only non-overlapping rectangles may be used. x and y increase to east/south.
    """
    step = length / n
    f = np.fft.fftfreq(n, step)
    low = np.maximum(-length / 2, rects[:, :2])
    high = np.minimum(length / 2, rects[:, :2] + rects[:, 2:])
    hit = (high > low).all(1)
    sizes = (high[hit] - low[hit]) / length
    centers = (high[hit] + low[hit] + length - step) / 2

    def axis(k):
        c = np.exp(-2j * pi * centers[:, k, None] * f)
        w = sizes[:, k, None]
        return c * w * np.sinc(w * f * length)

    spectrum = axis(1).T @ axis(0)
    if n % 2 == 0:
        spectrum[n // 2, :] = 0
        spectrum[:, n // 2] = 0
    return spectrum, f


def propagate(v, f, spectrum, chief, wave):
    """Tilted incident carrier. Back plane origin lies under the reference opening."""
    x, y = f[None, :], f[:, None]
    # v points from detector to source. The incident wave travels in (-vx,-vy,vz).
    w2 = 1 - (-v[0] + wave * x) ** 2 - (-v[1] + wave * y) ** 2
    if w2.min() <= 0:
        raise ValueError("Use a coarser grid or an evanescent-wave extension")
    slope = chief[:2] / chief[2]
    phase = (np.sqrt(w2) - v[2]) / wave - (x * slope[0] + y * slope[1])
    U = np.fft.ifft2(spectrum * np.exp((2j * pi * GAP) * phase)) * len(f) ** 2
    return U.real**2 + U.imag**2


def box(n, length, offsets, width=0.30, height=0.4):
    """Pixel-area weights for the actual aperture, including partial grid cells."""
    edge = np.linspace(-length / 2, length / 2, n + 1)

    def axis(shift, w):
        return (
            np.maximum(
                0.0,
                np.minimum(edge[1:], shift[:, None] + w / 2)
                - np.maximum(edge[:-1], shift[:, None] - w / 2),
            )
            / w
        )

    x = axis(offsets[:, 0], width)
    y = axis(offsets[:, 1], height)
    if np.min(x.sum(1)) < 0.999999 or np.min(y.sum(1)) < 0.999999:
        raise ValueError("Detector outside the computational crop")
    return x, y


def probe(rects, direction, length, n, order=8, *, exact_disk=False, spectrum=SPECTRUM):
    """Freeze the field envelope across the small disk, or integrate each ray exactly."""
    A, f = field_series(rects, length, n)
    if not np.any(A):
        return 0.0
    dirs, weights = disk(direction, 0.2665, order)
    offsets = GAP * (dirs[:, :2] / dirs[:, 2, None] - direction[:2] / direction[2])
    x, y = box(n, length, np.zeros((1, 2)) if exact_disk else offsets)
    total = 0.0
    for wave, part in spectrum:
        if exact_disk:
            for r, coef in zip(dirs, weights):
                L = propagate(r, f, A, direction, wave)
                total += coef * part * float(y[0] @ (L @ x[0]))
        else:
            L = propagate(direction, f, A, direction, wave)
            i, j = x.any(0), y.any(0)
            total += part * float(weights @ np.sum((y[:, j] @ L[j][:, i]) * x[:, i], axis=1))
    return total


def crop(engine, index, v):
    center = engine.ac[index] + GAP * v[:2] / v[2]
    return engine.f - np.r_[center, 0.0, 0.0]


def select(raw):
    """Choose a lit-to-dark moving detail and an unchanged bright control per site."""
    y = np.array(raw["targets"]).reshape(2, 8, 18, 32)
    for c in range(2):
        changing = np.argwhere((y[c, 3] == 1) & (y[c, 4] == 0))
        solid = np.argwhere(y[c].sum(axis=0) == 8)
        for label, items, minutes in [
            ("leaving", changing, [-8, 0, 8]),
            ("stationary", solid, [-56, -8, 56]),
        ]:
            i, j = items[np.argmin(((items - [8.5, 15.5]) ** 2).sum(axis=1))]
            for t in minutes:
                yield c, label, int(i), int(j), t


def run(path, *, refine=False, cache=None):
    raw = extract(path)
    optical = Direct(raw)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    cases = []
    grid = [(3.2, 384), (4.8, 768)]
    if refine:
        grid.extend([(6.4, 1024), (6.4, 1536)])
    if cache:
        cache.mkdir(exist_ok=True, parents=True)

    def cached(key, action):
        if not cache:
            return action()
        salt = sha + hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        name = cache / hashlib.sha256((salt + repr(key)).encode()).hexdigest()
        if name.exists():
            return json.loads(name.read_text())
        result = action()
        with name.open("x") as f:
            f.write(json_text(result))
        return result

    for c, label, i, j, m in select(raw):
        v = local_from_equatorial(LOCATIONS[c].lat, m)
        geometric = float(optical.read(v, order=24)[i * 32 + j])
        # Apertures are sorted by descending east coordinate, then ascending south.
        ids = (54 * j + i * 3) + np.arange(3)
        record = dict(
            place=LOCATIONS[c].name,
            feature=label,
            row=i + 1,
            column=j + 1,
            solar_minutes=m,
            geometric=geometric,
            levels=[],
        )
        patches = [crop(optical, index, v) for index in ids]
        print(record["place"], label, i + 1, j + 1, m, geometric, flush=True)
        for length, n in grid:
            values = cached(
                (c, label, m, n, length), lambda: [probe(p, v, length, n) for p in patches]
            )
            row = dict(crop_mm=length, grid=n, apertures=values, pixel=float(np.mean(values)))
            record["levels"].append(row)
            print(length, n, row["pixel"], flush=True)
        if label == "leaving" and refine:
            # Vary the complex propagation operator on each chief ray for one
            # physical hole in the triple and use the identical grid for both.
            def compare():
                common = dict(length=3.2, n=448, order=3)
                approximate = probe(patches[1], v, **common)
                reference = probe(patches[1], v, **common, exact_disk=True)
                return dict(
                    common,
                    translated=approximate,
                    individual=reference,
                    difference=abs(approximate - reference),
                )

            record["angular_check"] = cached((c, label, m, "individual"), compare)
            print("angular", record["angular_check"], flush=True)
        cases.append(record)
    return dict(
        input_sha256=sha,
        model="scalar angular spectrum, ideal binary film, local periodic patch",
        samples=cases,
        case_count=len(cases),
        rays_main=256,
        rays_check=36,
        spectrum_nm=[[a * 1e6, b] for a, b in SPECTRUM],
        radius_deg=0.2665,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cache", type=Path)
    p.add_argument("--refine", action="store_true")
    args = p.parse_args()
    if args.out.exists():
        raise SystemExit("Choose a new report path")
    data = run(args.source, refine=args.refine, cache=args.cache)
    args.out.write_text(json_text(data))
