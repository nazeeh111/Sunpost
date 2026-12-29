"""Measure what the well walls do between frames. Keep the loss in the signal."""

import argparse
from dataclasses import asdict
from pathlib import Path

import numpy as np

from sunpost.bundle import read, verify
from sunpost.mixer import Mixer, center, transport
from sunpost.motion import assess, trajectory
from sunpost.project import json_text


def run(d, segments=24):
    p = d.plate
    m = Mixer(1.75 * p.feature * (p.cells - 2))
    eta, tail = transport(p, m, matrix=False)
    weights = np.zeros((p.cells, p.cells))
    inside = center(p, m, weights)
    inside[:] = eta.reshape(inside.shape) * m.exit_transmit
    t, mu, H = trajectory(d, segments)
    W = weights.ravel()
    available = H @ W
    # These rows are deliberately not normalized. Each sample reports
    # transmission relative to one common peak including wall and screen loss.
    peak = available.max()
    mixed = assess(d, (t, mu, H * W / peak), details=False)
    normal = assess(d, (t, mu, H), details=False)
    offcenter = {}
    for dx in [-1, -0.5, 0, 0.5, 1]:
        for dy in [-1, -0.5, 0, 0.5, 1]:
            weight = weights
            for step, axis in [(dx, 1), (dy, 0)]:
                weight = (1 - abs(step)) * weight + abs(step) * np.roll(
                    weight, int(np.sign(step)), axis
                )
            trans = H @ weight.ravel()
            offcenter[str((dx, dy))] = dict(
                x_mm=dx * p.feature,
                y_mm=dy * p.feature,
                min_transmission=trans.min(),
                peak_transmission=trans.max(),
                ratio=trans.min() / trans.max(),
            )
    return dict(
        mixer=asdict(m),
        segments=segments,
        tail=tail,
        samples=len(t),
        min_transmission=available.min(),
        peak_transmission=peak,
        min_to_peak=available.min() / peak,
        bare=normal,
        mixed=mixed,
        offsets=list(offcenter.values()),
        transmission=available,
        intervals=t[:, 0].astype(int) + 1,
        phase=t[:, 2],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("editions", nargs="+", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    results = {}
    for folder in a.editions:
        verify(folder, deep=False)
        r = run(read(folder))
        print(folder.name, r["min_to_peak"], r["mixed"]["largest_common_on_loss"], flush=True)
        results[folder.name] = r
    with a.out.open("x") as f:
        f.write(json_text(results))
