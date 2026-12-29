"""Parallax after the image mask. Test finite supports at a fixed pixel grid.

Incoming irradiance includes the wave calculation through the first air gap.
After the rear mask we translate the light geometrically through a parallel
support. The test excludes additional diffraction and scattering in this layer.
It is sensitivity evidence, not a correction for the instantaneous viewer.
"""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from editions import LABELS
from sunpost.bundle import read
from sunpost.optics import kernels
from sunpost.project import json_text


def beam_shift(q, depth, index):
    if not np.isfinite([depth, index]).all() or index < 1 or depth < 0:
        raise ValueError("Use nonnegative support thickness and refractive index >= 1")
    q = np.asarray(q)
    return q * depth / np.sqrt(index**2 + (index**2 - 1) * np.sum(q * q, axis=-1, keepdims=True))


def cross(n, pitch, d):
    """Fraction of each input subdivision crossing an output-pixel seam."""
    if abs(d) >= pitch:
        raise ValueError("Offset exceeds the one-neighbor model")
    frac = np.clip(abs(d) * n / pitch - n + np.arange(1, n + 1), 0, 1)
    return frac if d >= 0 else frac[::-1]


def move_pixel(d, fine, shifts, *, eta=None):
    """Given an illumination per input pixel, integrate open flux by output cell.

    Each subdivision is a uniform little patch. Optional eta represents a
    stationary output mask at original tile resolution, with both rims opaque.
    """
    p, m = d.plate, d.mask
    K = len(fine)
    h, w = m.index.shape
    n = fine.shape[1]
    s = n // p.cells
    if n != p.cells * s or fine.shape != (K, n, n):
        raise ValueError("Use a whole number of bins per tile")
    if eta is not None:
        if np.max(abs(shifts)) > p.feature:
            raise ValueError("Support shift exceeds the width of the blocked rim")
        if np.any(eta[[0, -1]]) or np.any(eta[:, [0, -1]]):
            raise ValueError("The output mask must have a blocked rim")
    result = np.zeros((K, h, w))

    def collapse(A):
        return A.reshape(K, p.cells, s, p.cells, s).sum(axis=(2, 4)).reshape(K, -1)

    if eta is not None:
        # Get the gain of the receiving tile, linearly interpolated at subdivisions
        # straddling a receiving tile boundary. The rim absorbs every crossing seam.
        gross = np.zeros_like(fine)
        expanded = np.repeat(np.repeat(eta, s, 0), s, 1)
        for i, (x, y) in enumerate(shifts):
            moved = expanded
            for axis, var in [(0, y), (1, x)]:
                u = var * n / p.pitch
                a = int(np.floor(u))
                t = u - a
                moved = (1 - t) * np.roll(moved, -a, axis) + t * np.roll(moved, -a - 1, axis)
            gross[i] = moved
        return m.pixels(collapse(fine * gross) @ m.patterns.T)
    a = np.stack([cross(n, p.pitch, x) for x, y in shifts])[:, None, :]
    b = np.stack([cross(n, p.pitch, y) for x, y in shifts])[:, :, None]
    for dx, wx in enumerate([1 - a, a]):
        for dy, wy in enumerate([1 - b, b]):
            values = m.pixels(collapse(fine * wx * wy) @ m.patterns.T)
            for i, (x, y) in enumerate(shifts):
                sx = dx if x >= 0 else -dx
                sy = dy if y >= 0 else -dy
                ri = slice(max(0, -sy), h - max(0, sy))
                ci = slice(max(0, -sx), w - max(0, sx))
                ro = slice(max(0, sy), h - max(0, -sy))
                co = slice(max(0, sx), w - max(0, -sx))
                result[i, ro, co] += values[i, ri, ci]
    return result


def simulate(
    d, *, refinement=4, depths=(0, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0), index=1.5, insert=False
):
    j, p, m = d.job, d.plate, d.mask
    n = p.cells * refinement
    hi = replace(p, cells=n)
    q, mu = p.mount.project(j.vectors)
    new = kernels(hi, q, j.radii, oversample=2).reshape(-1, n, n)
    flat = np.full_like(new, 1 / n**2)
    # Signal is the fraction of the modulated direct channel.
    # Apply the same chief-ray translation to the background openness as a
    # diagnostic only. Diffuse direction changes are not solved here.
    original = d.mask.pixels(d.H @ d.mask.patterns.T)
    fine = move_pixel(d, new, np.zeros_like(q))
    incident0 = move_pixel(d, flat, np.zeros_like(q))
    assert np.max(abs(incident0 - m.pixels(m.area))) < 1e-10
    eta = None
    if insert:
        from sunpost.mixer import Mixer, center, transport

        obj = Mixer(1.75 * p.feature * (p.cells - 2))
        eta = np.zeros((p.cells, p.cells))
        g = center(p, obj, eta)
        g[:] = transport(p, obj, matrix=False)[0].reshape(g.shape) * obj.exit_transmit
        mixed0 = move_pixel(d, new, np.zeros_like(q), eta=eta)
    records = []
    for t in depths:
        drift = beam_shift(q, t, index)
        at_exit = move_pixel(d, new, drift)
        artifact = abs(fine - at_exit)
        hit = abs(at_exit - j.targets)
        r = dict(
            thickness_mm=t,
            max_shift_mm=np.linalg.norm(drift, axis=1).max(),
            max_change=artifact.max(),
            mean_change=artifact.mean(),
            largest_absolute_error=hit.max(),
            worst_event=int(np.argmax(artifact.max(axis=(1, 2)))) + 1,
        )
        if j.binary:
            r["wrong_pixels"] = int(np.count_nonzero((at_exit > 0.5) != (j.targets > 0.5)))
        if insert and np.max(abs(drift)) <= p.feature:
            mixed = move_pixel(d, new, drift, eta=eta)
            r["insert_max_shifted_fraction"] = abs(mixed - mixed0).max()
        records.append(r)
    return dict(
        index=index,
        subdivision=refinement,
        reference_change_vs_compiler=abs(original - fine).max(),
        max_obliquity_deg=np.rad2deg(np.arccos(mu.min())),
        records=records,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    report = {}
    for key, label in LABELS:
        d = read(a.folder / key)
        results = [
            simulate(d, refinement=n, insert=(key == "gallery"))
            for n in [2, min(4, 160 // d.plate.cells)]
        ]
        print(key, [round(row["max_change"], 5) for row in results[-1]["records"]], flush=True)
        report[key] = results
    with a.out.open("x") as file:
        file.write(json_text(report))
