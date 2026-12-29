"""Independent scalar wave test after inserting the proposed angular filter.

No analytic OTF or geometric gate multiplication. Propagate the complex field
from a periodic square lattice to a patterned binary gate, multiply the field,
then propagate again. Normalize energy against the same unfiltered aperture.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from wave_reference import disk

from sunpost.optics import SPECTRUM
from sunpost.project import json_text


def cascade(plate, gate, fraction, q, radius, res, order):
    m = plate.cells
    n = res * m
    p = plate.pitch
    f = np.fft.fftfreq(n, d=p / n)
    a = plate.aperture
    c = np.sinc(a * f) * a / p
    if n % 2 == 0:
        c[n // 2] = 0.0
    X, Y = np.meshgrid(f, f)
    ax, ay = p * (0.5 - 0.5 / n) + np.asarray(plate.offset)
    pupil = np.outer(c, c) * np.exp(-2j * np.pi * (X * ax + Y * ay))
    screen = np.repeat(np.repeat(gate, res, axis=0), res, axis=1)
    u = np.r_[q, 1.0]
    rays, weights = disk(u / np.linalg.norm(u), radius, order)
    output = np.zeros((n, n))
    plain = np.zeros((n, n))
    total = 0.0
    for wave, power in SPECTRUM:
        for (a, b, mu), w in zip(rays, weights):
            k = np.sqrt(1 - (a + wave * X) ** 2 - (b + wave * Y) ** 2)
            theta = 2j * np.pi * plate.gap / wave * (k - mu)
            first = pupil * np.exp(theta * fraction)
            second = np.exp(theta * (1 - fraction))
            incident = np.fft.ifft2(first)
            masked = incident * screen
            total += w * power * (abs(masked) ** 2).sum()
            post = np.fft.ifft2(np.fft.fft2(masked) * second)
            output += w * power * abs(post) ** 2
            plain += w * power * abs(np.fft.ifft2(first * second)) ** 2
    reference = plain.sum()
    assert abs(total - output.sum()) / reference < 2e-10

    def integrate(intensity):
        return (intensity.reshape(m, res, m, res).sum((1, 3)) / reference).ravel()

    return integrate(plain), integrate(output)


def validate(d, plan, *, res=8, order=2, ids=None, negative=9):
    j, p, m = d.job, d.plate, d.mask
    cells = np.asarray(plan["open_pattern"])
    f = plan["fraction"]
    q, mu = p.mount.project(j.vectors)
    rows = []

    def one(i, v, kind, trans, idx=None):
        a, b = cascade(p, cells, f, v, j.radii[i], res, order)
        plain = m.pixels(a @ m.patterns.T)
        gated = m.pixels(b @ m.patterns.T)
        goal = j.targets[i].astype(bool)
        err = np.abs(gated - j.targets[i])
        row = dict(
            event=i + 1,
            kind=kind,
            location_index=idx,
            otf_transmission=trans,
            wave_transmission=b.sum(),
            bare_mae=abs(plain - j.targets[i]).mean(),
            gated_mae=err.mean(),
            max_error=err.max(),
            threshold_errors=int(((gated > 0.5) != goal).sum()),
            bright=float(gated[goal].mean()),
            dark=float(gated[~goal].mean()),
        )
        print(
            kind,
            i + 1,
            "gate",
            round(row["wave_transmission"], 4),
            "bad",
            row["threshold_errors"],
            flush=True,
        )
        rows.append(row)

    for i in ids if ids is not None else range(len(q)):
        one(i, q[i], "request", plan["target_event_open"][i])
    locs = plan["locations"]
    sorted_ids = np.argsort([x["nominal_open"] for x in locs])
    for n in np.linspace(0, len(locs) - 1, negative).astype(int):
        idx = sorted_ids[n]
        r = locs[idx]
        one(r["event"] - 1, r["q"], "repeat", r["nominal_open"], int(idx))
    return dict(
        grid_per_tile=res,
        radial_order=order,
        assumption="ideal zero thickness, clear=1, opaque=0",
        repeat_sample="evenly spaced ranks of transmitted gate power, including both extremes",
        cases=rows,
    )


if __name__ == "__main__":
    from sunpost.bundle import read

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("gate", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    plate = read(a.edition)
    plan = json.loads((a.gate / "gate.json").read_text())
    a.out.write_text(
        json_text(
            dict(
                all=validate(plate, plan),
                refined=validate(plate, plan, res=12, order=3, ids=[0, 8, 20], negative=3),
            )
        )
    )
