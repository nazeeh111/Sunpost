"""Search for a single static rear film with synchronized animation timing.

Build directional rows at five registration settings, assign binary tiles
and a shared fade with a mixed integer program, then reclaim lightly used
tiles. Numerical rechecks are independent of the solver termination status.
This is a design aid. Use fade_bound.py for a separate continuum test.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from check_fade import fit
from scipy.optimize import Bounds, LinearConstraint, linear_sum_assignment, milp
from scipy.sparse import coo_matrix, csc_matrix

from sunpost.bundle import check_manifest, read
from sunpost.duplex import groups, validate
from sunpost.motion import field, schedule
from sunpost.optics import SPECTRUM, _fold, _spectrum
from sunpost.project import json_text

SCENARIOS = np.array([[0, 0], [-1, -1], [-1, 1], [1, -1], [1, 1]])


def rays(d, segments, shift, over):
    p = d.plate
    sky, t = schedule(d.job, segments)
    q, _ = field(d.job, p, [s.vector for s in sky])
    r = np.array([s.radius for s in sky])
    shifts = SCENARIOS * shift
    curves = []
    for k in range(0, len(q), 12):
        rows = slice(k, k + 12)
        spec = _spectrum(p, q[rows], r[rows], over, None, SPECTRUM)
        curves.append(np.stack([_fold(spec, p.phase(q[rows]) + s, p, over) for s in shifts]))
    return t, np.concatenate(curves, axis=1)


def propose(d, phase, H, segments, err, seconds=100):
    """Choose positive groups and a nondecreasing global opacity at each phase."""
    k, m = d.H.shape
    cand = d.train.copy()
    for (a, b, t), h in zip(phase, H.max(0), strict=True):
        for key, w in [(int(a), 1 - t), (int(b), t)]:
            cand[key] = np.maximum(cand[key], h * w)
    active = cand >= 0.002
    fixed = d.train >= 0.02
    if fixed.sum(0).max() > 1:
        raise ValueError("Design has overlapping minimum cores")
    active[:, fixed.any(0)] = False
    names = np.argwhere(active)
    N = len(names)
    index = np.full((k, m), -1)
    index[active] = np.arange(N)
    rows = []
    cols = []
    values = []
    rhs = []

    def add(ids, terms, bound):
        if bound <= 0 and np.min(terms, initial=0) >= 0:
            return
        if not len(ids):
            raise ValueError("No eligible tiles left to satisfy a constraint")
        rows.extend([len(rhs)] * len(ids))
        cols.extend(ids)
        values.extend(terms)
        rhs.append(bound)

    for j in np.where(active.sum(0) > 1)[0]:
        who = index[active[:, j], j]
        add(who, [-1] * len(who), -1)
    for i in range(segments):
        add([N + i, N + i + 1], [-1, 1], 0.0)

    def mass(row, i):
        # Omitted weights are nonnegative, so dropping them is conservative.
        part = (row >= 1e-5) & active[i]
        return row[fixed[i]].sum(), index[i, part], row[part]

    for i, row in enumerate(d.train):
        power, ids, terms = mass(row, i)
        add(ids, terms, 0.915 - power)
    for scenario in H:
        for (i, j, u), row in zip(phase, scenario, strict=True):
            knot = round(u * segments)
            a, ia, va = mass(row, int(i))
            b, ib, vb = mass(row, int(j))
            if 0 < u < 1:
                add(np.r_[ia, ib], np.r_[va, vb], 1 - err - a - b)
            if u < 1 and a < 1 - err:
                add(np.r_[ia, N + knot], np.r_[va, 1.0], 1 - err - a)
            if u > 0 and b < 1 - err:
                add(np.r_[ib, N + knot], np.r_[vb, -1.0], -err - b)
    A = coo_matrix((values, (rows, cols)), shape=(len(rhs), N + segments + 1)).tocsc()
    lo = np.zeros(A.shape[1])
    hi = np.ones(A.shape[1])
    lo[-1] = 1
    hi[N] = 0
    # Prevent a solution from moving every fade to the end of its interval.
    u = np.arange(segments + 1) / segments
    lo[N:] = np.maximum(lo[N:], u - 0.19)
    hi[N:] = np.minimum(hi[N:], u + 0.19)
    integrality = np.r_[np.ones(N), np.zeros(segments + 1)]
    cost = np.r_[1.0 - 0.2 * cand[active], np.zeros(segments + 1)]
    out = milp(
        cost,
        integrality=integrality,
        bounds=Bounds(lo, hi),
        constraints=LinearConstraint(A, np.array(rhs), np.inf),
        options=dict(time_limit=seconds, mip_rel_gap=0.01),
    )
    if out.x is None:
        raise ValueError("No incumbent. Increase time or loosen the trial targets")
    role = fixed.astype(int)
    role[active] = np.rint(out.x[:N]).astype(int)
    if role.sum(0).max() > 1 or not np.isin(role, [0, 1]).all():
        raise ValueError("Invalid rounded assignment")
    return dict(
        primary=(np.arange(1, k + 1) @ role).tolist(),
        phase=out.x[N:].tolist(),
        criterion=err,
        termination=str(out.message),
    )


def strip(d, phase, H, seed, err=0.087, train=0.91):
    """Remove the tile that consumes the least relative slack, when safe."""
    start = np.asarray(seed["primary"])
    alpha = np.asarray(seed["phase"])
    k, m = d.H.shape
    if start.shape != (m,) or start.dtype.kind not in "iu" or start.min() < 0 or start.max() > k:
        raise ValueError("Bad seed primary labels")
    if not (
        np.isfinite(alpha).all()
        and alpha.shape == (17,)
        and alpha[0] == 0
        and alpha[-1] == 1
        and (np.diff(alpha) >= 0).all()
    ):
        raise ValueError("Bad seed timing")
    q = H.reshape(-1, m)
    a, b, u = np.tile(phase, (len(H), 1)).T
    i, j, s = a.astype(int), b.astype(int), np.rint(u * 16).astype(int)
    rr, cc = np.nonzero(np.arange(1, k + 1)[:, None] == start)
    h = q[:, cc]
    A = h * (rr == i[:, None])
    B = h * (rr == j[:, None])
    T = d.train[:, cc] * (rr == np.arange(k)[:, None])
    matrix = np.concatenate([A, B, A + B, T], axis=0)
    required = np.r_[
        1 - err - alpha[s], alpha[s] - err, np.full(len(q), 1 - err), np.full(k, train)
    ]
    actual = matrix.sum(1)
    seed_error = max(
        1 - (A + B).sum(1).min(), (1 - A.sum(1) - alpha[s]).max(), (alpha[s] - B.sum(1)).max()
    )
    if seed_error > seed["criterion"] + 1e-8 or T.sum(1).min() < 0.915 - 1e-8:
        raise ValueError("The saved starting solution does not replay")
    slack = actual - required
    if slack.min() < -1e-10:
        raise ValueError("Seed misses the pruning target")
    F = csc_matrix(matrix)
    if np.any(np.diff(F.indptr) == 0):
        raise ValueError("A seed tile is outside all active regions")
    active = np.ones(len(rr), bool)
    while True:
        ratio = F.data / np.maximum(slack[F.indices], 1e-16)
        cost = np.maximum.reduceat(ratio, F.indptr[:-1])
        cost[~active] = np.inf
        key = int(np.argmin(cost))
        if cost[key] > 0.999999:
            break
        slack -= matrix[:, key]
        active[key] = False
    if np.any(matrix[:, active].sum(1) < required - 1e-10):
        raise ArithmeticError("A constraint was lost when pruning")
    roles = np.zeros(m, int)
    roles[cc[active]] = rr[active] + 1
    return roles, dict(
        initial_tiles=int(len(rr)),
        initial_error=seed_error,
        retained=int(active.sum()),
        minimum_pruning_slack=float(slack.min()),
    )


def assign(d, positive, budget):
    """Use remaining area on weak training events and allocate opposite groups."""
    k, n = d.H.shape
    m = d.plate.cells
    roles = positive.copy()
    gap = budget - np.count_nonzero(roles)
    if gap < 0 or 2 * budget >= n:
        raise ValueError("Increase the positive budget or choose another starting point")
    ops = []
    for _ in range(gap):
        signal = ((np.arange(1, k + 1)[:, None] == roles) * d.train).sum(1)
        i = int(signal.argmin())
        t = int(np.argmax(np.where(roles == 0, d.train[i], -1.0)))
        roles[t] = i + 1
        ops.append([i + 1, t])
    primary = np.flatnonzero(roles)
    free = np.flatnonzero(roles == 0)
    xy = np.column_stack(np.unravel_index(np.arange(n), (m, m)))
    cost = ((xy[primary, None] - xy[free]) ** 2).sum(2).astype(float)
    cost += m**2 * np.minimum(1, n * d.train[roles[primary, None] - 1, free])
    a, b = linear_sum_assignment(cost)
    roles[free[b]] = -roles[primary[a]]
    return validate(roles, k, n), ops


def score(d, roles, t, H, segments):
    """Fit one common nondecreasing curve for each specified set of rows."""
    k, n = d.H.shape
    K = H.reshape(-1, n)
    i = np.tile(t[:, 0].astype(int) + 1, len(H))
    a, b = groups(K, roles, k)
    rows = np.arange(len(i))
    opt = np.minimum(a, b)
    opt[rows, i] = 0
    opt[rows, i + 1] = 0
    x = a[rows, i]
    y = a[rows, i + 1]
    lower = np.column_stack([x, y, x + y])
    worst = (
        lower
        + np.column_stack([b[rows, i + 1], b[rows, i], np.zeros(len(i))])
        + opt.sum(1)[:, None]
    )

    def margins(data):
        C = np.floor(10**7 * data.reshape(len(H), -1, segments + 1, 3)).astype(int)
        return dict(
            aligned=fit(C[0], 10**7)["error"] / 10**7,
            all_five=fit(C.min(0), 10**7)["error"] / 10**7,
            persistent=1 - data[:, 2].min(),
        )

    return dict(
        core=margins(lower),
        signed=margins(worst),
        training_min=((np.arange(1, k + 1)[:, None] == roles) * d.train).sum(1).min(),
        positive_tiles=int((roles > 0).sum()),
    )


def run(args):
    hashes = check_manifest(args.edition)
    d = read(args.edition)
    shift = args.shift
    if not 0 <= shift < 0.5 or not 0 < args.error <= 0.087:
        raise ValueError("Check shift or trial target")
    if "duplex" not in d.stats:
        raise ValueError("Start with a paired plate")
    if args.out.exists():
        raise FileExistsError(args.out)
    args.out.mkdir(parents=True)
    original = np.array(d.stats["duplex"]["mapping"])
    t, H = rays(d, 16, shift, 2)
    if args.seed:
        seed = json.loads(args.seed.read_text())
        if seed["plate_sha256"] != hashes["plate.npz"]:
            raise ValueError("The seed is for a different plate")
    else:
        seed = propose(d, t, H, 16, args.error, args.seconds)
        seed.update(plate_sha256=hashes["plate.npz"])
    (args.out / "seed.json").write_text(json_text(seed))
    kept, result = strip(d, t, H, seed)
    budget = int((original > 0).sum()) if args.pairs is None else args.pairs
    labels, added = assign(d, kept, budget)
    result.update(
        added=added,
        changed_labels=int(np.sum(labels != original)),
        plate_sha256=hashes["plate.npz"],
        shifts_mm=shift * SCENARIOS,
        training=dict(divisions=16, cutoff=2),
    )
    (args.out / "mapping.json").write_text(json_text(labels.tolist()))
    result["training"].update(
        revised=score(d, labels, t, H, 16), original=score(d, original, t, H, 16)
    )
    print("Training", result["training"], flush=True)
    del H
    t, H = rays(d, 40, shift, 3)
    result["check"] = dict(
        divisions=40,
        cutoff=3,
        revised=score(d, labels, t, H, 40),
        original=score(d, original, t, H, 40),
    )
    print("Comparison", result["check"], flush=True)
    (args.out / "comparison.json").write_text(json_text(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("--seed", type=Path, help="Replay a saved feasible integer solution")
    parser.add_argument("--seconds", type=float, default=100)
    parser.add_argument("--error", type=float, default=0.082)
    parser.add_argument(
        "--shift", type=float, default=0.010, help="Test translation on each axis in mm"
    )
    parser.add_argument(
        "--pairs", type=int, help="Positive tile budget, defaults to the input count"
    )
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args())
