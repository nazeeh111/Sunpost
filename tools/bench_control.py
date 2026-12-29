"""Challenge calibration with exact synthetic signals and a wrong sequence.

No hardware is read by this program. Its intermediate CSVs are synthetic.
"""

import argparse
import csv
from pathlib import Path

import numpy as np

from sunpost.bench import FIELDS, reduce
from sunpost.bundle import read
from sunpost.project import json_text


def sample(d, path, *, swap=False, drop_last=False, duplicate=False):
    p, j = d.plate, d.job
    light = j.light
    mu = p.mount.project(j.vectors)[1]
    T = d.mask.pixels(d.H @ d.mask.patterns.T)
    if swap:
        T = np.roll(T, 1, axis=0)
    # Independent radiometric computation from the forward model.
    A = d.mask.pixels(d.mask.area)
    b = light.black
    delta = light.clear - b
    F = p.fill
    B, E = light.viewer_lux * light.reflect / np.pi, light.transmit / np.pi
    with Path(path).open("x", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for k, y, x in np.ndindex(T.shape):
            if drop_last and (k, y, x) == tuple(s - 1 for s in T.shape):
                continue
            line = [k + 1, x + 1, y + 1]
            for a, t in [(A[y, x], T[k, y, x]), (1.0, 1.0), (0.0, 0.0)]:
                background = B + E * light.diffuse_lux * (F * light.clear + (1 - F) * b) * (
                    b + delta * a
                )
                signal = (
                    E * mu[k] * light.direct_lux * (b * b + b * delta * (a + F) + F * delta**2 * t)
                )
                line.extend([float(signal + background), float(background)])
            w.writerow(line)
        if duplicate:
            w.writerow(line)


def test(d, out):
    out.mkdir(exist_ok=False)
    records = {}
    for key in ["clean", "cycled"]:
        path = out / (key + ".csv")
        sample(d, path, swap=key == "cycled")
        metrics = reduce(d, path)
        records[key] = {k: v for k, v in metrics.items() if k not in ("origin", "frames")}
    assert records["clean"]["peak_deviation"] < 1e-10 and records["clean"]["wrong_pixels"] == 0
    assert records["cycled"]["wrong_pixels"] > 0 and not records["cycled"]["summary"]["meets"]
    return dict(source="Synthetic calibration exercise only. No physical data.", **records)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("edition", type=Path)
    a.add_argument("--work", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    p = a.parse_args()
    result = test(read(p.edition), p.work)
    with p.out.open("x") as f:
        f.write(json_text(result))
