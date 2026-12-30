"""Stress the annual receiver with coherent scalar fields through a slab.

One periodic cell, exact square-root propagation phase, rectangular field
coefficients and independent quadrature over a finite solar cap. The fields
interfere across holes. No analytic intensity transfer, convolution, projected
spot approximation or paraxial approximation is used to transport the field.
"""

import argparse
from dataclasses import asdict
from itertools import product
from math import cos, radians, sin
from pathlib import Path

import numpy as np
from scipy.fft import ifft2
from wave_reference import disk

from sunpost.meridian import Annual, optimize, spill_bound
from sunpost.project import json_text
from sunpost.slab import PMMA


def cap(theta, latitude, declination):
    """Positive propagation coordinates east, north, into the slab."""
    a, p, d = np.deg2rad([theta, latitude, declination])
    return np.array(
        [
            np.cos(d) * np.sin(a),
            np.sin(p) * np.cos(d) * np.cos(a) - np.cos(p) * np.sin(d),
            np.cos(p) * np.cos(d) * np.cos(a) + np.sin(p) * np.sin(d),
        ]
    )


def _crop(cell, step, grid):
    """Identify each output bin by its subcell sample points."""
    # X and Y in micrometres from the centre of a pixel. Integrate
    # over a small 2D grid within each intensity sample near sloping edges.
    w, h = cell.pitch_um
    x = (np.arange(step) + 0.5 - step / 2) * w / step
    y = (np.arange(step) + 0.5 - step / 2) * h / step
    tally = []
    for dv in (np.arange(grid) + 0.5) / grid - 0.5:
        vy = (y + dv * h / step)[:, None]
        borders = [(c + s * abs(vy)) * 0.001 for c, s in cell.boundaries()]
        for du in (np.arange(grid) + 0.5) / grid - 0.5:
            vx = x + du * w / step
            idx = np.zeros((step, step), dtype=np.int16)
            for k, (left, r) in enumerate(zip(borders, borders[1:])):
                mask = (vx >= left) & (vx < r) & (abs(vy) < cell.extent_um[1])
                idx[mask] = np.broadcast_to(
                    k + 1 + (vy < 0) * len(cell.boundaries()[:-1]), idx.shape
                )[mask]
            tally.append(idx)
    return tally


def _bins(irradiance, cell, grid=2):
    size = 2 * (len(cell.cuts) + 1) + 1
    total = np.zeros(size)
    for tags in _crop(cell, len(irradiance), grid):
        total += np.bincount(tags.ravel(), weights=irradiance.ravel(), minlength=size)
    return total / total.sum()


def wave(
    cell, center, *, radius=0.272, z=10000, shift=(0, 0), grow=0.0, size=512, order=2, bands=PMMA
):
    w, h = cell.pitch_um
    a, b = 2 * (np.asarray(cell.half_um) + grow)
    fx = np.fft.fftfreq(size, d=w / size)
    fy = np.fft.fftfreq(size, d=h / size)[:, None]
    dx = w * (0.5 - 0.5 / size) + shift[0]
    dy = h * (0.5 - 0.5 / size) + shift[1]
    pupil = (
        a
        * b
        / (w * h)
        * np.sinc(a * fx)
        * np.sinc(b * fy)
        * np.exp(-2j * np.pi * (dx * fx + dy * fy))
    )
    if size % 2 == 0:
        pupil[:, size // 2] = 0
        pupil[size // 2, :] = 0
    rays, weights = disk(center, radius, order)
    intensity = np.zeros((size, size))
    flux = 0.0
    for wavelength, index, relative in bands:
        wave_um = wavelength / 1000
        xx = wave_um * fx
        yy = wave_um * fy
        for (ux, uy, mu), weight in zip(rays, weights):
            k = np.sqrt(index * index - ux * ux - uy * uy)
            modes = index * index - (ux + xx) ** 2 - (uy + yy) ** 2
            if modes.min() <= 0:
                raise ValueError("Use a lower mode cutoff")
            phase = (2j * np.pi * z / wave_um) * (np.sqrt(modes) - k)
            field = ifft2(pupil * np.exp(phase)) * size**2
            # Rs and Rp in admittance form, evaluated at this solar ray.
            sine = np.sqrt(max(0.0, 1 - mu**2)) / index
            ct = np.sqrt(1 - sine * sine)
            T = 1 - 0.5 * (
                (mu - index * ct) ** 2 / (mu + index * ct) ** 2
                + (ct - index * mu) ** 2 / (ct + index * mu) ** 2
            )
            wt = weight * relative * T
            intensity += wt * (field.real**2 + field.imag**2)
            flux += wt
    norm = intensity.mean() / flux / (a * b / (w * h))
    direct = _bins(intensity, cell)
    return dict(
        order=order, spatial=size, included_power=norm, slot_mass=direct[1:], guard=direct[0]
    )


def perturb(v, az, angle):
    e1 = np.cross(v, [0, 1, 0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(v, e1)
    return v * cos(radians(angle)) + sin(radians(angle)) * (e1 * cos(az) + e2 * sin(az))


def stress(cfg, cell):
    """Locate geometric grazes independently for each slot using sampled defects."""
    lo, hi = [v * 0.001 for v in cfg.latitude_mdeg]
    best = {}
    for index, minute in enumerate(cfg.minutes):
        left, right = cell.boundaries()[index : index + 2]
        a, b = np.array(cell.half_um) + cfg.source_edge_um + cfg.shift_um + cfg.code_edge_um
        for lat, delta, edge in product((lo, hi), (-23.5, 0, 23.5), (-1, 1)):
            theta = (minute + edge * cfg.hold_minutes) / 4
            base = cap(theta, lat, delta)
            for az in np.arange(0, 2 * np.pi, np.pi / 8):
                # Part of the cone moves the centre. The rest contains the solar disk.
                v = perturb(base, az, cfg.cone_mdeg / 1000 - 0.272)
                for dz, n in product(
                    [-cfg.thickness_error_um, cfg.thickness_error_um], cfg.index_ppm
                ):
                    z = cfg.thickness_um + dz
                    ix = n * 1e-6
                    q = v[:2] / np.sqrt(ix * ix - 1 + v[2] ** 2)
                    x, y = q * z
                    A, S = left[0] * 0.001, left[1] * 0.001
                    C, T = right[0] * 0.001, right[1] * 0.001
                    for margin, nx, ny in [
                        (x - A - S * y - a - abs(S) * b, -1, np.sign(S)),
                        (C + T * y - x - a - abs(T) * b, 1, -np.sign(T)),
                        (y - b, 0, -1),
                        (cell.extent_um[1] - y - b, 0, 1),
                    ]:
                        if index in best and best[index]["ranking_um"] <= margin:
                            continue
                        best[index] = dict(
                            slot=index,
                            latitude=lat,
                            declination=delta,
                            hour_angle=theta,
                            ranking_um=margin,
                            center=v,
                            z=z,
                            shift=(
                                nx * (cfg.shift_um + cfg.code_edge_um),
                                ny * (cfg.shift_um + cfg.code_edge_um),
                            ),
                            index=ix,
                            azimuth_rad=az,
                        )
    return list(best.values())


def main(folder, quick=False):
    cfg = Annual(latitude_mdeg=(31500, 37500))
    cell, info = optimize(cfg)
    data = dict(
        config=asdict(cfg),
        cell=asdict(cell),
        bound=spill_bound(cfg, cell),
        nominal=[],
        challenge=[],
    )
    # Northern grid. Southern reflection has the opposite declination and equal response.
    for t in cfg.minutes:
        i = cfg.minutes.index(t)
        for dec in [-23.44, 0, 23.44]:
            center = cap(t / 4, 34.5, dec)
            row = wave(cell, center, size=256 if quick else 512, order=1 if quick else 2)
            data["nominal"].append(dict(**row, slot=i, declination=dec, hit=row["slot_mass"][i]))
            print("center", t, dec, row["slot_mass"][i], flush=True)
    for candidate in stress(cfg, cell):
        i = candidate["slot"]
        params = dict(
            z=candidate["z"],
            shift=candidate["shift"],
            grow=cfg.source_edge_um,
            center=candidate["center"],
            bands=[(700.0, candidate["index"], 1.0)],
        )
        result = []
        for size, order in [(256, 1)] if quick else [(512, 2), (1024, 2), (1024, 3)]:
            row = wave(cell, size=size, order=order, **params)
            result.append(dict(**row, hit=row["slot_mass"][i]))
            print("edge", i, size, order, result[-1]["hit"], flush=True)
        data["challenge"].append(dict(settings=candidate, cases=result))
    if not quick:
        case = min(data["challenge"], key=lambda r: r["cases"][-1]["hit"])
        c = case["settings"]
        i = c["slot"]
        row = wave(
            cell,
            c["center"],
            size=2048,
            order=3,
            z=c["z"],
            shift=c["shift"],
            grow=cfg.source_edge_um,
            bands=[(700.0, c["index"], 1.0)],
        )
        case["cases"].append(dict(**row, hit=row["slot_mass"][i]))
    data["summary"] = dict(
        min_center=min(r["hit"] for r in data["nominal"]),
        min_last_edge=min(r["cases"][-1]["hit"] for r in data["challenge"]),
        max_change_last_edge=(
            max(abs(r["cases"][-1]["hit"] - r["cases"][-2]["hit"]) for r in data["challenge"])
            if not quick
            else None
        ),
        screening_only=quick,
    )
    with folder.open("x", encoding="utf-8") as out:
        out.write(json_text(data))
    print(data["summary"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--quick", action="store_true")
    ns = p.parse_args()
    main(ns.out, ns.quick)
