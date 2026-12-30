"""An independent mixed-integer formulation of the finite retiming problem.

Reads common ephemeris boxes and stock parameters. Constructs its own dense
coverage from those bounds. Uses no planner masks, constraints or search code.
HiGHS is a numerical cross-check, not a formal proof of optimality.
"""

import argparse
from pathlib import Path

import numpy as np
from scipy import __version__ as scipy_version
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from sunpost.appointments import appointments, load
from sunpost.envelope import LIGHTS, catalogue
from sunpost.project import json_text


def occupied(p, opt):
    # Dense bitmap reference, using integer rational division on all corners.
    b = np.array(opt.bundle.boxes, np.int64)
    size = p.pitch // 200
    half = p.half + 79
    i = (b[:, ::2] * (p.z - 80 * np.sign(b[:, ::2]))) // 1000000 - half - 1
    j = -((-b[:, 1::2] * (p.z + 80 * np.sign(b[:, 1::2]))) // 1000000) + half
    low = i // 200 + size // 2
    high = j // 200 + size // 2
    y = np.arange(size)[:, None]
    include = (y >= low[:, 1]) & (y <= high[:, 1])
    left = np.where(include, low[:, 0], size).min(axis=1)
    right = np.where(include, high[:, 0], -1).max(axis=1)
    return (y.T >= left[:, None]) & (y.T <= right[:, None])


def check(job, frames, p):
    if job["share"]:
        raise ValueError("This cross-check assumes independent writing of every frame")
    key = job["light"]
    limit = p.threshold(tuple(key) if isinstance(key, list) else LIGHTS[key])
    costs = [1 + sum(job["tracks"][f.track]["move"] for f in frames)]
    groups = []
    xs = []
    ys = []
    a = []
    lo = []
    hi = []

    def add(ids, values, lower, u):
        xs.extend(ids)
        ys.extend([len(lo)] * len(ids))
        a.extend(values)
        lo.append(lower)
        hi.append(u)

    seen = {}
    images = []
    for f in frames:
        opts = [v for v in f.options if v.bundle.cosine >= limit]
        if not opts:
            return dict(profile=p.priority, feasible=False, empty_frame=len(groups) + 1)
        ids = list(range(len(costs), len(costs) + len(opts)))
        move = [abs(v.shift) for v in opts]
        add(ids, [1] * len(opts), 1, 1)
        add([0] + ids, [-1] + move, -np.inf, 0)
        costs.extend(move)
        groups.append((ids, opts))
        for opt in opts:
            k = id(opt.bundle)
            if k not in seen:
                seen[k] = occupied(p, opt)
            images.append(seen[k])
    # At most one active appointment per rear tile. Collapse equal constraints.
    incidence = np.array(images).reshape(len(images), -1)
    groupset = np.unique(np.packbits(incidence.T, axis=1), axis=0)
    rows = np.unpackbits(groupset, axis=1, count=len(images))
    count = 0
    for mask in rows:
        k = np.nonzero(mask)[0] + 1
        if len(k) > 1:
            add(k, [1] * len(k), -np.inf, 1)
            count += 1
    for i, (ids, opts) in enumerate(groups):
        for j, (other, values) in enumerate(groups[:i]):
            if frames[i].track != frames[j].track:
                continue
            # Because exactly one time is selected for each frame, linear
            # expectations impose the full ordering and optional rigid motion.
            x = ids + other
            d = [v.at for v in opts] + [-v.at for v in values]
            add(x, d, 2 * job["hold"] + 1, np.inf)
            if frames[i].rigid:
                add(x, [v.shift for v in opts] + [-v.shift for v in values], 0, 0)
    matrix = coo_matrix((a, (ys, xs)), shape=(len(lo), len(costs))).tocsr()
    res = milp(
        costs,
        integrality=1,
        bounds=Bounds(0, [360] + [1] * len(images)),
        constraints=LinearConstraint(matrix, lo, hi),
        options={"mip_rel_gap": 0.0},
    )
    report = dict(
        profile=p.priority,
        variables=len(costs),
        distinct_tile_constraints=count,
        status=int(res.status),
    )
    if res.status == 2:
        return dict(report, feasible=False)
    if res.status != 0:
        raise ValueError(res.message)
    rounded = np.rint(res.x).astype(np.int64)
    used = matrix @ rounded
    if np.any(used < lo) or np.any(used > hi) or abs(round(res.fun) - res.fun) > 1e-4:
        raise ValueError("Rounded integer assignment is infeasible")
    shifts = [next(v.shift for k, v in zip(ids, opts) if rounded[k]) for ids, opts in groups]
    obj = [max(map(abs, shifts)), sum(map(abs, shifts)), p.priority]
    if obj[0] * costs[0] + obj[1] != round(res.fun):
        raise ValueError("Weighted objective mismatch")
    return dict(report, feasible=True, objective=obj, shifts=shifts)


def cross_check(job):
    if job["family"] != "isolated" or job["guard"] or job["extend"]:
        raise ValueError("Use the isolated unprotected catalogue for this cross-check")
    frames = appointments(job)
    records = []
    for p in catalogue():
        if p.z // 1000 not in job["stock_mm"] or any(
            n * p.pitch + 20000 > m * 1000 for n, m in zip(job["size"], job["max_mm"])
        ):
            continue
        row = check(job, frames, p)
        print(row, flush=True)
        records.append(row)
    return dict(
        scipy=scipy_version,
        method="HiGHS MILP with dense tile occupancy",
        step_min=job["step"],
        best=min((s["objective"] for s in records if s["feasible"]), default=None),
        profiles=records,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    data = cross_check(load(args.job))
    with args.out.open("x", encoding="utf8") as f:
        f.write(json_text(data))
    print("optimum", data["best"])
