"""An upper bound on weather contrast for *any* pixel encoder at this geometry.

The all-white direct history with sky off needs a minimum weighted area.
Complementing the all-black direct history with sky on gives the same
constraint. A dual witness proves an area lower bound without trusting
the numerical LP solution. Input channels are exact normalized dyadics.
"""

import argparse
import json
from fractions import Fraction
from pathlib import Path

import numpy as np
from check_frontier import comparison, replay
from scipy.optimize import linprog

from sunpost.bundle import read
from sunpost.capacity import ExactRows
from sunpost.cloud import irradiance
from sunpost.project import json_text
from sunpost.stress import _table

Q = 1 << 32
D = 1 << 12


def rounded(row, s, *, ceil=False, mul=1):
    return [(x * Q * mul + (s - 1 if ceil else 0)) // s for x in row]


def setup(H, e):
    X = ExactRows(H, e)
    Y = [rounded(row, s, ceil=True) for row, s in zip(X.X, X.S)]
    need = Q - (X.e * Q) // X.den
    return Y, need


def propose(H, error, c):
    # Weights in tile-count units. Marginals are for -H x <= -(1-error).
    fit = linprog(
        len(c) * c / c.sum(),
        A_ub=-H,
        b_ub=np.full(len(H), error - 1),
        bounds=(0, 1),
        method="highs",
    )
    if not fit.success:
        raise ArithmeticError("No valid proposal from LP")
    return np.maximum(0, np.rint(-D * fit.ineqlin.marginals)).astype(int).tolist()


def certified(Y, need, c, w, stream):
    n = len(c)
    if not len(Y) == len(w) or any(type(a) is not int or a < 0 for a in w):
        raise ValueError("Bad dual weights")
    X = ExactRows(c[None, :], 0.0)
    # A required clear area in tile equivalents, multiplied by QD.
    costs = rounded(X.X[0], X.S[0], mul=n)
    surplus = sum(
        max(0, sum(lam * h for lam, h in zip(w, col)) - D * value)
        for col, value in zip(zip(*Y), costs)
    )
    bound = need * sum(w) - surplus
    if bound <= 0:
        raise ValueError("Trivial lower bound")
    minimum = Fraction(bound, Q * D)
    # Assert a downward-truncated bound to a millionth of a tile.
    # Use a single 64-bit comparison by rounding the RHS upward.
    unit = 1_000_000
    floor = bound * unit // (Q * D)
    comparison(stream, bound, (floor * Q * D - 1) // unit)
    return dict(
        w=w,
        exact_numerator=bound,
        denominator=Q * D,
        lower_tiles=float(minimum),
        millionths=floor,
        lower_fraction=float(minimum / n),
    )


def bound(d, witnesses=None, bridges=0):
    j, p = d.job, d.plate
    H = np.vstack((d.H, d.train))
    err = j.search.error
    if bridges:
        from sunpost.duplex import groups
        from sunpost.motion import trajectory

        labels = np.asarray(d.stats["duplex"]["mapping"])
        timing, _, path = trajectory(d, bridges, oversample=3)
        pick = (timing[:, 2] > 0) & (timing[:, 2] < 1)
        i = timing[pick, 0].astype(int) + 1
        a, b = groups(path[pick], labels, len(d.H))
        minima = np.minimum(a, b)
        for column in (i, i + 1):
            minima[np.arange(len(i)), column] = a[np.arange(len(i)), column]
        if minima.sum(axis=1).min() < 1 - err:
            raise ValueError("This signed code fails the requested persistence criterion")
        H = np.vstack((H, path[pick]))
    a = d.stats["duplex"]
    sky = d.stats["cloud"]
    Y, need = setup(H, err)
    n = H.shape[1]
    X = _table(irradiance(d), p.cells)
    # Fixed witness pixels suffice. These indices optimize neither the decoder
    # nor the impossibility result. Their extrema are from the paired decoder.
    light = j.light
    rows = {}
    stream = []
    over = a["bounds"]["overcast"]
    if over["white_xy"] == over["black_xy"]:
        raise ValueError("Choose distinct witness pixels")
    for target in ["uniform", "white", "black"]:
        c = np.ones(n)
        if target != "uniform":
            x, y = over[target + "_xy"]
            c = X[(y - 1) * j.size[0] + x - 1]
        w = propose(H, err, c) if witnesses is None else witnesses["cases"][target]["w"]
        entry = certified(Y, need, c, w, stream)
        if target == "uniform":
            lo = entry["exact_numerator"]
            integer = (lo + Q * D - 1) // (Q * D)
            comparison(stream, lo, (integer - 1) * Q * D)
            entry.update(
                clear_tiles_at_least=integer,
                maximum_sky_swing=n - 2 * integer,
                achieved_swing=a["bounds"]["sky_tiles"],
            )
        else:
            B = entry["lower_fraction"]
            allowed = 1 - B if target == "white" else B
            gain = light.transmit * sky["diffuse_lux"] * c.mean() / np.pi
            cd = light.reflect * sky["viewer_lux"] / np.pi + gain * (
                light.black + (light.clear - light.black) * allowed
            )
            entry.update(xy=[x, y], luminance_bound=float(cd))
        rows[target] = entry
    ceiling = rows["white"]["luminance_bound"] / rows["black"]["luminance_bound"]
    if ceiling <= over["min_ratio"]:
        raise ValueError("Weather bound contradicted by constructive decoder")
    scope = dict(matrices=["nominal", "expected"])
    if bridges:
        scope.update(
            subdivisions=bridges,
            cutoff=3,
            constraints=len(H),
            persistent_min=float(minima.sum(axis=1).min()),
        )
    return dict(
        q=Q,
        dual_unit=D,
        required=need,
        assumed_direct_error=err,
        **scope,
        contrast_lower=over["min_ratio"],
        contrast_upper=ceiling,
        cases=rows,
    ), stream


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument(
        "--bridges", type=int, default=0, help="also require stable pixels at these subdivisions"
    )
    p.add_argument("--replay", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rattle", type=Path)
    p.add_argument("--runner", type=Path)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    src = None if a.replay is None else json.loads(a.replay.read_text())
    result, stream = bound(read(a.edition), src, src.get("subdivisions", 0) if src else a.bridges)
    if src:
        for key, v in result.items():
            if src[key] != v:
                raise ValueError(f"Replay mismatch for {key}")
    if a.rattle:
        cmd = ([str(a.runner.resolve())] if a.runner else []) + [str(a.rattle.resolve())]
        result["rattle"] = replay(stream, cmd)
    with a.out.open("x") as out:
        out.write(json_text(result))
    print(
        result["contrast_lower"],
        result["contrast_upper"],
        result["cases"]["uniform"]["clear_tiles_at_least"],
    )
