"""A dynamic-programming upper bound for ordered independent addresses.

Use alternating requested bits. Split each row into disjoint contributions
facing earlier and later neighbors. Any two consecutive chosen rows must
spend error on their common mass. Carry the least forced error to the next row.
The arithmetic rounds toward *feasibility*, so rejecting a length is safe.
"""

import numpy as np

from .capacity import ExactRows

RATIOS = (
    (1, 1),
    (1, 2),
    (2, 1),
    (1, 4),
    (4, 1),
    (1, 8),
    (8, 1),
    (3, 4),
    (4, 3),
    (2, 3),
    (3, 2),
    (3, 8),
    (8, 3),
    (1, 3),
    (3, 1),
    (5, 4),
    (4, 5),
    (5, 3),
    (3, 5),
)


def scaled(H, unit):
    """Round exactly normalized dyadic input probabilities down."""
    H = np.asarray(H, dtype=float)
    if (
        H.ndim != 2
        or min(H.shape) == 0
        or np.any(H < 0)
        or not np.allclose(H.sum(1), 1, atol=1e-10, rtol=0)
    ):
        raise ValueError("Expected probability rows")
    a = ExactRows(H, 0.0)
    return np.asarray([[(v * unit) // s for v in row] for row, s in zip(a.X, a.S)], dtype=np.int64)


def _cost(X, allowed, left, ratios):
    """Common mass over opposite sides of neighboring positions, by rational slope."""
    x, y = np.nonzero(allowed)
    li = X * left
    ri = X * (~left)
    tables = np.zeros((len(ratios), len(X), len(X)), dtype=np.int64)
    for i in range(len(X)):
        js = y[x == i]
        for start in range(0, len(js), 128):
            group = js[start : start + 128]
            block = li[group]
            for k, (a, b) in enumerate(ratios):
                tables[k, i, group] = np.minimum(a * ri[i], b * block).sum(axis=1)
    return tables


def _prepare(H, error, bits, ratios):
    """Bound any subset of rows of H, in the declared order.

    Every independent subset must admit the word alternating along that subset.
    The constraints here relax that word to nonnegative weights and allow a
    separate mask on each adjacent pair. Feasibility is inconclusive.
    """
    if not 0 <= error < 0.5 or not 10 <= bits <= 48 or not ratios:
        raise ValueError("Use 0 <= error < .5, 10..48 bits and one or more rational slopes")
    if any(
        type(a) is not int or type(b) is not int or min(a, b) < 1 or max(a, b) > 64
        for a, b in ratios
    ):
        raise ValueError("Use rational slopes with terms from 1 to 64")
    e, q = float(error).as_integer_ratio()
    unit = 1 << bits
    budget = (unit * e + q - 1) // q
    X = scaled(H, unit)
    n = len(X)
    # An edge is forbidden if its total overlap alone exceeds both budgets.
    ok = np.zeros((n, n), dtype=bool)
    for i in range(n):
        ok[i, i + 1 :] = np.minimum(X[i], X[i + 1 :]).sum(1) <= 2 * budget
    # A row may choose any split. Favor the side with the largest possible
    # neighboring contribution, ignoring times which already conflict.
    left = np.zeros_like(X, dtype=bool)
    for i in range(n):
        earlier = X[ok[:, i]].max(axis=0, initial=0)
        later = X[ok[i]].max(axis=0, initial=0)
        left[i] = earlier > later
    A = _cost(X, ok, left, ratios)
    num = np.array([a for a, b in ratios])[:, None]
    den = np.array([b for a, b in ratios])[:, None]
    return ok, left, A, num, den, unit, budget


def chain_bound(H, error=0.1, *, bits=32, ratios=RATIOS):
    """Safe upper bound by tracking the lowest possible error at each step."""
    ok, left, A, num, den, unit, budget = _prepare(H, error, bits, ratios)
    n = len(H)
    impossible = unit
    state = np.zeros(n, dtype=np.int64)
    lower = [0]
    traces = [state]
    for size in range(2, n + 1):
        nxt = np.full(n, impossible, dtype=np.int64)
        for j in range(size - 1, n):
            pred = np.flatnonzero((state <= budget) & ok[:, j])
            if len(pred):
                left_cost = (A[:, pred, j] - num * (budget - state[pred])) // den
                nxt[j] = left_cost.max(axis=0, initial=0).min()
        state = nxt
        traces.append(state)
        lower.append(int(state.min()))
        if state.min() > budget:
            break
    bound = len(lower) - int(lower[-1] > budget)
    return dict(
        upper=bound,
        unit=unit,
        budget=budget,
        slopes=ratios,
        minimum_forced=lower,
        pair_vetoes=int(n * (n - 1) // 2 - ok.sum()),
        side_split=np.packbits(left, axis=1).tolist(),
        states=np.array(traces),
    )


def candidates(H, length, error=0.1, *, bits=32, ratios=RATIOS, max_count=100000):
    """Enumerate sequences left after necessary tests. Fail closed on overflow."""
    ok, left, A, num, den, unit, budget = _prepare(H, error, bits, ratios)
    if type(length) is not int or not 1 <= length <= len(H) or max_count < 1:
        raise ValueError("Choose a positive target length within the supplied rows")
    n = len(H)
    # Maximum number of later entries along a pairwise eligible chain.
    after = np.zeros(n, dtype=int)
    for i in range(n - 1, -1, -1):
        after[i] = (after[ok[i]] + 1).max(initial=0)
    paths = [([i], 0) for i in range(n) if after[i] >= length - 1]
    sizes = [len(paths)]
    for size in range(2, length + 1):
        nxt = []
        for path, low in paths:
            i = path[-1]
            valid = ok[i] & (after >= length - size)
            for j in np.flatnonzero(valid):
                forced = (A[:, i, j] - num[:, 0] * (budget - low)) // den[:, 0]
                value = int(forced.max(initial=0))
                if value <= budget:
                    nxt.append((path + [int(j)], value))
                    if len(nxt) > max_count:
                        raise ValueError("Too many unresolved paths. No capacity conclusion")
        paths = nxt
        sizes.append(len(paths))
    return dict(
        unit=unit,
        budget=budget,
        counts=sizes,
        slopes=ratios,
        left=np.packbits(left, axis=1).tolist(),
        paths=[p for p, _ in paths],
    )
