"""Prove a grid-specific upper bound by exhausting every ordered ten-row subset.

The optical rows are rebuilt at one minute spacing. A path bound discards most
subsets. The rest get a concrete alternating-word obstruction, sometimes after
branching on one or more binary mask tiles. The optimizer only proposes cuts.
Use check_frontier.py for a second implementation that needs no LP solver.
"""

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
from grid_bounds import matrix
from scipy.optimize import linprog

from sunpost.bundle import read
from sunpost.chains import candidates, scaled
from sunpost.project import json_text


def eliminate(H, counts, cap, word, *, depth=0, forced=()):
    """Farkas-style weighted error certificate with an optional binary case split."""
    k, n = H.shape
    bounds = np.column_stack((np.zeros(n + 1), np.ones(n + 1)))
    for t, bit in forced:
        bounds[t] = bit
    loss = H * (1 - 2 * word[:, None])
    # Cost of an opaque tile is H if the target is 1. A parameter r bounds
    # every error from above. Minimize r in the continuous relaxation.
    result = linprog(
        np.r_[np.zeros(n), 1.0],
        A_ub=np.c_[loss, -np.ones(k)],
        b_ub=-word,
        bounds=bounds,
        method="highs",
        options=dict(dual_feasibility_tolerance=1.0e-9, primal_feasibility_tolerance=1.0e-9),
    )
    if not result.success:
        raise ArithmeticError(result.message)
    weights = np.rint(np.maximum(0, -result.ineqlin.marginals) * (1 << 20)).astype(np.int64)
    if not 0 < weights.sum() < 2**21:
        raise ArithmeticError("Weights exceed the arithmetic range")
    zero = (word * weights) @ counts
    one = ((1 - word) * weights) @ counts
    lower = np.minimum(zero, one)
    for t, bit in forced:
        lower[t] = (one if bit else zero)[t]
    if lower.sum() > cap * weights.sum():
        return dict(weights=weights.tolist())
    values = result.x[:-1]
    frac = np.minimum(values, 1 - values) * H.max(0)
    tile = int(frac.argmax())
    if frac[tile] <= 1.0e-10 or depth >= 10:
        raise ValueError("No disproof found. The upper bound is unverified")
    return dict(
        tile=tile,
        branches=[
            eliminate(H, counts, cap, word, depth=depth + 1, forced=forced + ((tile, bit),))
            for bit in [0, 1]
        ],
    )


def site(H, name, *, target=10):
    p = candidates(H, target, 0.1)
    X = scaled(H, p["unit"])
    ps = p.pop("paths")
    word = np.arange(target) % 2
    out = []
    print(name, "paths after pruning", len(ps), flush=True)
    for i, path in enumerate(ps):
        proof = eliminate(H[path], X[path], p["budget"], word)
        out.append(dict(rows=path, proof=proof))
        if i % 50 == 49:
            print(i + 1, flush=True)
    return dict(site=name, goal=target, **p, remaining=out)


def run(d):
    items, H = matrix(d, 1)
    assert H.shape == (219, 1024)
    groups = []
    for k in range(3):
        groups.append(site(H[73 * k : 73 * (k + 1)], items[73 * k][0].name))
    return dict(
        cadence_minutes=1,
        period_minutes=72,
        views_per_track=73,
        unrounded_rows_sha256=sha256(H.astype("<f8").tobytes()).hexdigest(),
        rule="reject alternating 0,1 on every ten chosen rows per track",
        groups=groups,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    report = run(read(a.edition))
    with a.out.open("x") as file:
        file.write(json_text(report))
