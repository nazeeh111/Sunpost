"""Independent scalar angular-spectrum integration of a coherent periodic aperture array.

This uses the exact, non-paraxial Fourier propagation phase for every ray,
not the analytic intensity OTF used in design. The finite Fourier series and
finite solar quadrature are refined separately. Run from the source checkout.
"""

import argparse
import math
from pathlib import Path

import numpy as np

from sunpost.optics import SPECTRUM, kernels
from sunpost.project import json_text


def disk(center, radius, n):
    """Uniform solid angle using Gauss–Legendre radial nodes and periodic azimuth."""
    if radius == 0:
        return np.array([center]), np.array([1.0])
    x, w = np.polynomial.legendre.leggauss(n)
    v = np.cross(center, [0.0, 1.0, 0.0])
    v /= np.linalg.norm(v)
    a = np.cross(v, center)
    theta = (np.arange(4 * n) + 0.618) * math.pi / (2 * n)
    ring = np.cos(theta)[:, None] * v + np.sin(theta)[:, None] * a
    mu = 1 - (1 - x[:, None]) * math.sin(math.radians(radius) / 2) ** 2
    rays = (mu[:, :, None] * center + np.sqrt(1 - mu**2)[:, :, None] * ring).reshape(-1, 3)
    weight = np.repeat(w, len(theta)) * rays[:, 2]  # projected incident flux
    return rays, weight / weight.sum()


def angular(plate, q, radius, res=16, order=3, spectrum=SPECTRUM):
    """Field propagation on a torus, including interference among holes."""
    n = res * plate.cells
    # Analytic Fourier series of the *field*, with symmetric rectangular truncation.
    f = np.fft.fftfreq(n, d=plate.pitch / n)
    c = np.sinc(plate.aperture * f) * plate.aperture / plate.pitch
    if n % 2 == 0:
        c[n // 2] = 0.0
    pupil = np.outer(c, c)
    # FFT grid origin at the first tile's lower boundary. Use point centres.
    x, y = np.meshgrid(f, f)
    a, b = plate.pitch * (0.5 - 0.5 / n) + np.asarray(plate.offset)
    pupil = pupil * np.exp(-2j * np.pi * (x * a + y * b))
    carrier = np.r_[q, 1.0]
    directions, weights = disk(carrier / np.linalg.norm(carrier), radius, order)
    combined = np.zeros((n, n))
    for wave, fraction in spectrum:
        for (u, v, w), weight in zip(directions, weights):
            normal2 = 1 - (u + wave * x) ** 2 - (v + wave * y) ** 2
            if normal2.min() <= 0:
                raise ValueError("Grid includes evanescent modes, lower the cutoff")
            phase = 2j * np.pi * plate.gap / wave * (np.sqrt(normal2) - w)
            field = np.fft.ifft2(pupil * np.exp(phase)) * n**2
            combined += fraction * weight * (field.real**2 + field.imag**2)
    area = combined.mean() / plate.fill
    cell = combined.reshape(plate.cells, res, plate.cells, res).sum(axis=(1, 3))
    return (cell / cell.sum()).ravel(), float(area)


def geometric(plate, q, radius, order=10):
    """Direct, exact-in-area integration of shifted square pupils without waves."""
    p = plate.pitch
    carrier = np.r_[q, 1.0]
    directions, w = disk(carrier / np.linalg.norm(carrier), radius, order)
    spots = (
        directions[:, :2] / directions[:, 2, None] * plate.gap + np.array(plate.offset) + p / 2
    ) % p
    edge = np.linspace(0, p, plate.cells + 1)
    spans = []
    for coord in spots.T:
        lengths = np.zeros((len(spots), plate.cells))
        for period in [-1, 0, 1]:
            position = coord[:, None] + period * p
            lengths += np.clip(
                np.minimum(edge[1:], position + plate.aperture / 2)
                - np.maximum(edge[:-1], position - plate.aperture / 2),
                0,
                None,
            )
        spans.append(lengths / plate.aperture)
    return ((spans[1] * w[:, None]).T @ spans[0]).ravel()


def distance(a, b):
    return float(abs(a - b).sum() * 0.5)


def validate(d, refine=False):
    p = d.plate
    q, mu = p.mount.project(d.job.vectors)
    indices = sorted(set([int(np.argmax(mu)), int(np.argmin(mu)), len(q) - 1]))
    out = []
    for i in indices:
        r = d.job.radii[i]
        print("case", i, flush=True)
        high = kernels(p, q[i], r, oversample=8)[0]
        geom = kernels(p, q[i], r, oversample=8, spectral=((0, 1),))[0]
        spot = geometric(p, q[i], r, order=16)
        coarse, _ = angular(p, q[i], r, 8, 2)
        full, integral = angular(p, q[i], r, 16, 3)
        diff = full - d.H[i]
        row = dict(
            frame=i,
            slope=q[i],
            radius_deg=r,
            cutoff_tv=distance(high, d.H[i]),
            projected_square_tv=distance(geom, spot),
            geometric_vs_wave_tv=distance(spot, d.H[i]),
            coherent_array_tv=distance(full, d.H[i]),
            wave_refinement_tv=distance(coarse, full),
            coherent_energy_fraction=integral,
            max_pattern_error=float(abs(d.mask.patterns @ diff).max()),
        )
        if refine:
            extra, integral = angular(p, q[i], r, 24, 5)
            row.update(
                fine_refinement_tv=distance(extra, full),
                fine_array_tv=distance(extra, d.H[i]),
                fine_energy_fraction=integral,
                fine_max_pattern_error=float(abs(d.mask.patterns @ (extra - d.H[i])).max()),
            )
        print(row, flush=True)
        out.append(row)
    return dict(method="coherent scalar angular spectrum, periodic square lattice", cases=out)


if __name__ == "__main__":
    from sunpost.bundle import read

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--refine", action="store_true")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    data = validate(read(args.folder), args.refine)
    if args.out:
        args.out.write_text(json_text(data))
