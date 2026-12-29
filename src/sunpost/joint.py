"""Multi-frame bounds for a nonnegative row-normalized optical response.

The two LPs return independently evaluable witnesses. No binary capacity
claim is inferred from solver success alone.
"""

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix, eye, hstack, vstack


def _check(H):
    a = np.asarray(H, dtype=float)
    if (
        a.ndim != 2
        or not a.size
        or (a < 0).any()
        or not np.allclose(a.sum(1), 1, rtol=1e-10, atol=1e-10)
    ):
        raise ValueError("Expected rows of probabilities")
    return a


def obstruction(H, word):
    """Find a linear witness against one desired word, allowing gray transmission.

    For every choice of bits or transmissions, worst error at these appointments
    must be at least the returned number. A zero bound is inconclusive.
    """
    H = _check(H)
    k, n = H.shape
    word = np.asarray(word)
    if word.shape != (k,) or not np.all((word == 0) | (word == 1)):
        raise ValueError("Provide one binary target per event")
    s = 2 * word.astype(float) - 1
    A = csr_matrix(H.T * s)
    identity = eye(n)
    problem = vstack([hstack([A, -identity]), hstack([-A, -identity])])
    opt = linprog(
        np.r_[np.zeros(k), np.ones(n)],
        A_ub=problem,
        b_ub=np.zeros(2 * n),
        A_eq=np.r_[np.ones(k), np.zeros(n)][None, :],
        b_eq=[1],
        bounds=(0, None),
        method="highs",
    )
    if not opt.success:
        raise ValueError(opt.message)
    p = np.maximum(opt.x[:k], 0)
    u = s * p / p.sum()
    # The inequality holds for any signed unit vector, including an approximate optimizer.
    ratio = float(np.linalg.norm(u @ H, 1) / np.linalg.norm(u, 1))
    return dict(
        signs=word.astype(int), weights=u, gain=ratio, error_floor=max(0, (1 - ratio) * 0.5)
    )


def allocation(H):
    """Worst success for an exclusive partition, with an upper and lower witness.

    The dual upper bound applies to the address-ownership construction only.
    It allows fractional ownership. The reported lower bound uses binary assignment.
    """
    H = _check(H)
    k, n = H.shape
    row = np.arange(H.size, dtype=int)
    problem = coo_matrix(
        (np.r_[H.ravel(), -np.ones(H.size)], (np.tile(row, 2), np.r_[row // n, k + row % n])),
        shape=(H.size, k + n),
    ).tocsr()
    opt = linprog(
        np.r_[np.zeros(k), np.ones(n)],
        A_ub=problem,
        b_ub=np.zeros(k * n),
        A_eq=np.r_[np.ones(k), np.zeros(n)][None, :],
        b_eq=[1],
        bounds=(0, None),
        method="highs",
    )
    if not opt.success:
        raise ValueError(opt.message)
    prob = np.maximum(opt.x[:k], 0)
    prob /= prob.sum()
    upper = float((H * prob[:, None]).max(axis=0).sum())
    initial = H.argmax(axis=0)

    # Try several weighted decisions. The hit-rate bound is directly recomputed.
    def hits(sel):
        return (H * (sel[None, :] == np.arange(k)[:, None])).sum(axis=1)

    best = initial
    score = hits(best).min()
    for eta in [0.25, 0.5, 0.75, 0.9, 0.96, 0.99, 0.995, 0.999, 1.0]:
        candidate = (H * ((1 - eta) / k + eta * prob[:, None])).argmax(axis=0)
        measured = hits(candidate)
        if measured.min() > score:
            best, score = candidate, measured.min()
    cur = hits(best)
    # Move one address at a time to improve the least-served event.
    for _ in range(min(n * 2, 2000)):
        i = int(cur.argmin())
        old = cur[best] - H[best, np.arange(n)]
        gain = np.minimum(old - cur[i], H[i])
        t = int(gain.argmax())
        if gain[t] <= 1e-12:
            break
        cur[best[t]] -= H[best[t], t]
        cur[i] += H[i, t]
        best[t] = i
    cur = hits(best)
    lower = float(cur.min())
    if lower > upper + 1.0e-8:
        raise ArithmeticError("Partition witnesses contradict each other")
    return dict(lower=lower, upper=upper, owners=best, success=cur, dual=prob)
