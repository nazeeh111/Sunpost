"""Seek a larger minimum distance on the folded pupil lattice.

Use this optional study on a new schedule or before a finer discrete search.
The dimensionless surrogate only suggests parameters. Evaluate the rounded
parameters with the real diffractive compiler before making a decision.
"""

import argparse
from pathlib import Path

import numpy as np
from scipy.optimize import differential_evolution

from sunpost.project import json_text, load
from sunpost.solar import Mount


def proposals(job, az, el, ratio, roll, seeds):
    v = job.vectors
    a, b = np.triu_indices(len(v), 1)
    need = np.any(job.y[a] != job.y[b], axis=1)
    i, k = a[need], b[need]
    if len(i) == 0:
        raise ValueError("No pair of distinct targets")

    def score(x):
        yaw, tilt, r, d = x
        mount = Mount(yaw, tilt, r)
        mu = v @ mount.basis()[2]
        if mu.min() < np.cos(np.deg2rad(job.search.max_incidence_deg)):
            return 1.0 - mu.min()
        s, _ = mount.project(v)
        phase = s * d
        delta = phase[i] - phase[k]
        dist = np.sqrt(((delta - np.rint(delta)) ** 2).sum(1))
        # In pitch units. Approximate allowances for the finite disk,
        # growing angular errors, residual gap error and a minimum width.
        radius = np.sqrt((0.00535 * d / mu**2) ** 2 + 0.00055 * np.sum(s * s, axis=1) + 0.0015)
        margins = dist / (radius[i] + radius[k])
        take = min(4, len(margins))
        return float(-(0.2 * np.partition(margins, take - 1)[:take].mean() + 0.8 * margins.min()))

    rows = []
    for n, seed in enumerate(seeds):
        fit = differential_evolution(
            score,
            [az, el, roll, ratio[n % len(ratio)]],
            seed=seed,
            popsize=16,
            maxiter=200,
            tol=0.00002,
        )
        rows.append(
            dict(
                seed=seed,
                score=-fit.fun,
                parameters=fit.x,
                evaluations=fit.nfev,
                optimizer_converged=fit.success,
            )
        )
    return dict(
        order=["azimuth_deg", "elevation_deg", "roll_deg", "gap_over_pitch"],
        bounds=[az, el, roll, ratio],
        suggestions=rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("--out", type=Path)
    for key, default in [("az", [135, 225]), ("el", [64, 89]), ("roll", [0, 90])]:
        p.add_argument("--" + key, nargs=2, type=float, default=default)
    p.add_argument("--ratio", action="append", type=float, nargs=2)
    p.add_argument("--seeds", type=int, nargs="+", default=[27, 28, 29, 30])
    a = p.parse_args()
    r = proposals(
        load(a.job),
        a.az,
        a.el,
        a.ratio or [[3, 5.6], [3.5, 5.6], [3.5, 5.6], [3.5, 5.6]],
        a.roll,
        a.seeds,
    )
    if a.out:
        a.out.write_text(json_text(r))
    print(json_text(r))
