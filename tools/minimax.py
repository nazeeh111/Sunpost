"""Trade average ghost power for a bound on the strongest alternate location."""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

from sunpost.bundle import read
from sunpost.gate import samples
from sunpost.optics import kernels
from sunpost.project import json_text


def solve(d, depths, minimum=0.94):
    Q, r, centers, locs = samples(d)
    j, p = d.job, d.plate
    tq = replace(j.tol, register_mm=0.045, gap_mm=0.05)
    A = np.asarray([a["q"] for a in locs])
    R = np.asarray([j.radii[a["event"] - 1] for a in locs])
    tested = []
    for z in depths:
        pp = replace(p, gap=z)
        useful = kernels(pp, Q, r, tol=tq, oversample=2)
        leak = kernels(pp, A, R, oversample=2)
        # Allow fractional masks in the relaxation. Any binary version can
        # only increase the best worst-case leak in this finite model.
        n = p.cells**2
        mat = np.vstack(
            [
                np.column_stack((-useful, np.zeros(len(Q)))),
                np.column_stack((leak, -np.ones(len(A)))),
            ]
        )
        vec = np.r_[-minimum * np.ones(len(Q)), np.zeros(len(A))]
        lp = linprog(np.r_[np.zeros(n), 1.0], A_ub=mat, b_ub=vec, bounds=(0.0, 1.0), method="highs")
        if not lp.success:
            raise ValueError(lp.message)
        # The LP can leave many irrelevant tiles open. Now price the average
        # subject to a tight upper bound on its worst repeated phase.
        refit = linprog(
            leak.mean(0) + 0.002 / n,
            A_ub=mat[:, :-1],
            b_ub=np.r_[vec[: len(Q)], np.full(len(A), lp.fun + 0.002)],
            bounds=(0.0, 1.0),
            method="highs",
        )
        if not refit.success:
            raise ValueError(refit.message)
        mask = refit.x > 1e-8
        if (useful @ mask).min() + 1e-6 < minimum:
            raise RuntimeError("LP feasibility lost to rounding")
        # Remove redundant tiles, prioritizing those that most illuminate
        # the current worst false pass. Only relax within the stated floor.
        while True:
            spare = useful @ mask - minimum
            can = mask & np.all(useful <= spare[:, None] + 1e-11, axis=0)
            if not can.any():
                break
            worst = np.argmax(leak @ mask)
            weights = leak[worst] + 0.05 * leak.mean(0) + 1e-15
            mask[np.argmax(weights * can)] = False
        incident = useful @ mask
        total = leak @ mask
        # Floating solver optimum alone is not a rigorous certificate. Recompute a
        # conservative weak-duality bound with nonnegative weights. For any mask x:
        # c'x >= -b'y + sum_i min(0,c_i+(A'y)_i), y>=0, x in [0,1].
        dual = np.maximum(-lp.ineqlin.marginals, 0)
        lower = float(-vec @ dual + np.minimum(0, np.r_[np.zeros(n), 1] + mat.T @ dual).sum())
        if lower > total.max() + 1.0e-8:
            raise ValueError("Invalid dual result")
        row = dict(
            depth_mm=z,
            dual=lower,
            relaxation=lp.fun,
            rounded=float(total.max()),
            area=mask.mean(),
            mean_target=incident.mean(),
            min_target=min(incident),
            mean_ghost=total.mean(),
            below_tenth=int((total < 0.1).sum()),
            open_pattern=np.packbits(mask, bitorder="little").tolist(),
        )
        tested.append(row)
        print(z, round(lower, 4), round(row["rounded"], 4), round(row["mean_ghost"], 4), flush=True)
    best = min(tested, key=lambda row: row["rounded"])
    z = best["depth_mm"]
    mask = np.unpackbits(np.array(best["open_pattern"], dtype=np.uint8), bitorder="little")[
        : p.cells**2
    ]
    pp = replace(p, gap=z)

    def high(q, rad, tol=None):
        T = kernels(pp, q, rad, oversample=5, tol=tol) @ mask
        return dict(mean=T.mean(), min=T.min(), max=T.max(), below_tenth=int((T < 0.1).sum()))

    return dict(
        minimum=minimum,
        sweep=tested,
        selected=z,
        refined=dict(
            intended=high(Q, r),
            intended_robust=high(Q, r, tq),
            repeats=high(A, R),
            repeats_robust=high(A, R, tq),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.write_text(
        json_text(
            solve(
                read(a.edition),
                [1.8, 2, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 3, 3.3, 4, 5, 6, 6.7, 7.5, 8],
            )
        )
    )
