"""Find a short piecewise linear timing curve for a shared physical crossfade.

The LP is a design aid only. The saved rational recipe is independently
rounded both ways and all inequalities are checked again using integers.
"""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
from check_fade import complete, join_bounds, records, replay, validate
from scipy.optimize import linprog

from sunpost.bundle import check_manifest, read
from sunpost.project import json_text


def candidate(C, Q, t, period, count, symmetric):
    """Try uniformly spaced control points, including an optional symmetry."""
    if period % count or any(x not in t for x in range(0, period + 1, period // count)):
        raise ValueError("The control points must be a subset of the audited grid")
    a, b, c = C.min(axis=0).T / Q
    T = np.asarray(t)
    weights = np.maximum(0, 1 - abs(T[:, None] / (period // count) - np.arange(count + 1)))
    eye = np.eye(count + 1)
    obj = np.r_[np.zeros(count + 1), 1.0]
    RHS = np.r_[a - 1, b, np.zeros(count)]
    A = np.column_stack(
        (
            np.vstack([-weights, weights, eye[:-1] - eye[1:]]),
            np.r_[-np.ones(len(t) * 2), np.zeros(count)],
        )
    )
    if symmetric:
        idx = np.arange(1, count // 2 + 1)
        lhs = np.column_stack((eye[idx] + eye[-idx - 1], np.zeros(len(idx))))
        rhs = np.ones(len(idx))
    else:
        lhs = rhs = None
    res = linprog(
        obj,
        A_ub=A,
        b_ub=RHS,
        A_eq=lhs,
        b_eq=rhs,
        bounds=[(0, 0)] + [(0, 1)] * (count - 1) + [(1, 1), (max(0.0, 1.0 - c.min()), 1.0)],
        method="highs",
    )
    if not res.success:
        raise ValueError("No curve in this family")
    return res.x[:-1]


def exact(C, Q, t, N, values, scale):
    """A checker for a proposed curve that needs no floating point fit."""
    K = len(values) - 1
    if (
        type(scale) is not int
        or not 1 <= scale <= 10**9
        or K < 1
        or any(type(v) is not int for v in values)
        or values[0] != 0
        or values[-1] != scale
        or any(u > v for u, v in zip(values, values[1:]))
        or N % K
        or any(x not in t for x in range(0, N + 1, N // K))
        or t != sorted(set(t))
        or t[0] != 0
        or t[-1] != N
    ):
        raise ValueError("Invalid phase recipe")
    C = validate(C, Q)
    if C.shape[1] != len(t):
        raise ValueError("Knot count mismatch")
    step = N // K
    denom = step * scale
    low = []
    high = []
    for x in t:
        i = min(x // step, K - 1)
        k = x - step * i
        num = Q * ((step - k) * values[i] + k * values[i + 1])
        low.append(num // denom)
        high.append((num + denom - 1) // denom)
    a, b, c = C.min(axis=0).T
    eps = int(max(Q - c.min(), max(Q - a - low), max(np.array(high) - b)))
    return eps, low, high


def search(C, Q, t, N):
    trials = []
    # Prefer fewer control points, then symmetry, then fewer decimal places.
    # Record each rounded candidate, with its error evaluated after rounding.
    for n in [2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 24, 30, 40, 60]:
        if N % n or any(x not in t for x in range(0, N + 1, N // n)):
            continue
        for symmetric in [True, False]:
            fractions = candidate(C, Q, t, N, n, symmetric)
            for scale in [100, 1000, 10000, 100000]:
                rounded = np.rint(fractions * scale).astype(int)
                if symmetric:
                    rounded[n - n // 2 :] = scale - rounded[: n // 2 + 1][::-1]
                values = rounded.tolist()
                eps, lo, hi = exact(C, Q, t, N, values, scale)
                trials.append(dict(segments=n, symmetric=symmetric, scale=scale, error=eps))
                if 10 * eps <= Q:
                    return dict(values=values, scale=scale, error=eps, trials=trials)
    raise ValueError(f"No short curve passed. Best error {min(r['error'] for r in trials) / Q}")


def check(C, Q, t, N, recipe, cmd=None):
    eps, low, high = exact(C, Q, t, N, recipe["values"], recipe["scale"])
    if eps != recipe["error"] or eps * 10 > Q:
        raise ValueError("The claimed rational recipe misses a bound")
    stream = []
    for fade in (low, high):
        stream.extend(records(C, Q, dict(error=eps, fade=fade)))
    return replay(stream, cmd)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("curves", type=Path)
    p.add_argument("refined", type=Path, nargs="?", help="Optional signed refinement directory")
    p.add_argument("--replay", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rattle", type=Path)
    p.add_argument("--runner", type=Path)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    cmd = (
        ([str(a.runner.resolve())] if a.runner else []) + [str(a.rattle.resolve())]
        if a.rattle
        else None
    )
    paths = sorted(a.refined.glob("event-*.json")) if a.refined else []
    if a.refined and not paths:
        raise FileNotFoundError("Missing signed curves")
    fine = [json.loads(k.read_bytes()) for k in paths]
    manifest = check_manifest(a.edition)
    artifact = json.loads(a.curves.read_bytes())
    result = complete(read(a.edition), artifact, manifest, None, fine)
    Q = artifact["unit"]
    events = [r["event"] for r in artifact["transitions"]]
    coarse = validate([r["knots"] for r in artifact["transitions"]], Q)
    C, N, t = join_bounds(coarse, events, artifact, fine)
    recipe = json.loads(a.replay.read_bytes())["recipe"] if a.replay else search(C, Q, t, N)
    audit = check(C, Q, t, N, recipe, cmd)
    print(
        "Unrestricted",
        result["common_error"] / Q,
        "Recipe",
        recipe["values"],
        recipe["scale"],
        recipe["error"] / Q,
        flush=True,
    )
    out = dict(
        unit=Q,
        phase_denominator=N,
        recipe=recipe,
        rattle=audit,
        source_sha256=sha256(a.curves.read_bytes()).hexdigest(),
        refined_sha256={k.name: sha256(k.read_bytes()).hexdigest() for k in paths},
    )
    with a.out.open("x") as f:
        f.write(json_text(out))
