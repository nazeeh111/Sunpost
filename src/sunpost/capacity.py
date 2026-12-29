"""Finite source distinguishability, affine dimension and constructive certificates."""

from math import acos, isqrt, pi, sqrt

import numpy as np

from .solar import separation


def solar_tv(sep, a, b):
    """Total variation of two normalized uniform circular disks in a tangent plane.

    All three input lengths are angular distances in the same units. For a and b
    unequal, their common probability is the intersection divided by the larger
    area. Use only for small angles. The returned value is in [0,1].
    """
    if sep < 0 or min(a, b) <= 0:
        raise ValueError("Expected nonnegative separation and positive disk radii")
    if sep >= a + b:
        return 1.0
    if sep <= abs(a - b):
        return 1 - (min(a, b) / max(a, b)) ** 2
    x = (sep * sep + a * a - b * b) / (2 * sep)
    y = sep - x
    overlap = (
        a * a * acos(np.clip(x / a, -1, 1))
        + b * b * acos(np.clip(y / b, -1, 1))
        - sep * sqrt(max(0, a * a - x * x))
    )
    return float(np.clip(1 - overlap / (pi * max(a, b) ** 2), 0, 1))


def hard_conflicts(vectors, radii, targets, error):
    """Necessary test for normalized, independent direct-channel demands."""
    failures = []
    for i in range(len(vectors)):
        for j in range(i):
            demand = float(np.max(np.abs(targets[i] - targets[j])))
            if demand <= 2 * error:
                continue
            angle = separation(vectors[i], vectors[j])
            tv = solar_tv(angle, radii[i], radii[j])
            if demand > tv + 2 * error + 1e-8:
                failures.append(
                    dict(
                        i=j,
                        j=i,
                        angle_deg=angle,
                        tv=tv,
                        demand=demand,
                        error_floor=(demand - tv) / 2,
                    )
                )
    return failures


def disjoint_decoders(H):
    """Max-likelihood address partition for uniform use. Rows sum to one."""
    owners = np.argmax(H, axis=0)
    select = owners[:, None] == np.arange(len(H))
    return H @ select, owners


class ExactRows:
    """Exact comparisons on normalized dyadic input weights.

    A row of binary64 values has a common power-of-two denominator. Discard
    that common factor and divide by the integer row sum. Approximate search
    may omit candidates. Each bound we retain has a separate integer check.
    """

    def __init__(self, H, error):
        self.e, self.den = float(error).as_integer_ratio()
        self.X = []
        self.S = []
        for row in H.tolist():
            fractions = [x.as_integer_ratio() for x in row]
            bits = max(b.bit_length() for _, b in fractions)
            masses = [a << (bits - b.bit_length()) for a, b in fractions]
            self.X.append(masses)
            self.S.append(sum(masses))

    def accepts(self, subset, owners):
        for n, i in enumerate(subset):
            mass = sum(self.X[i][t] for t in np.flatnonzero(owners == n))
            if (self.S[i] - mass) * self.den > self.e * self.S[i]:
                return False
        return True

    def conflict(self, i, j):
        a, b = self.S[i], self.S[j]
        overlap = sum(min(x * b, y * a) for x, y in zip(self.X[i], self.X[j]))
        return self.den * overlap > 2 * self.e * a * b

    def dimension_limit(self):
        # Round each probability and Euclidean norm upward in integer units.
        unit = 1 << 40
        squares = [0] * len(self.X[0])
        for masses, s in zip(self.X, self.S):
            for t, v in enumerate(masses):
                z = (unit * v + s - 1) // s
                squares[t] += z * z
        numerator = sum(isqrt(x - 1) + 1 for x in squares if x)
        return self.den * numerator // (unit * (self.den - 2 * self.e))


def capacity(H, error=0.1, targets=None):
    """Bounds on arbitrary independent binary frames at a single pixel.

    They apply to these normalized point-spread functions alone, before room
    light and after any specified marginalization. See the derivations.
    """
    if not 0 <= error < 0.5:
        raise ValueError("Error must be in [0,0.5)")
    H = np.asarray(H, dtype=float)
    if (
        H.ndim != 2
        or min(H.shape) < 1
        or np.any(H < 0)
        or not np.allclose(H.sum(1), 1, atol=1e-10, rtol=0)
    ):
        raise ValueError("A row-stochastic matrix is required")
    k, n = H.shape
    check = ExactRows(H, error)
    singular = np.linalg.svd(H, compute_uv=False)
    confusion, _ = disjoint_decoders(H)
    rank = int(np.linalg.matrix_rank(H))
    # Greedy, feasible lower bound. Adding a state only shrinks existing regions.
    # Try several starting points for modest lists.
    best = []
    for seed in range(min(k, 12)):
        group = [seed]
        remaining = set(range(k)) - {seed}
        covered = H[seed].copy()
        while remaining:
            idx = min(remaining, key=lambda j: (np.minimum(covered, H[j]).sum(), j))
            remaining.remove(idx)
            nxt = group + [idx]
            cm, owners = disjoint_decoders(H[nxt])
            margin = np.diag(cm).min() - (1 - error)
            if margin > 1e-8 or (margin >= -1e-8 and check.accepts(nxt, owners)):
                group = nxt
                covered = np.maximum(covered, H[idx])
        if len(group) > len(best):
            best = group
        if len(best) == k:
            break
    # The search is approximate. Only an exactly checked set earns a lower bound.
    if not check.accepts(best, disjoint_decoders(H[best])[1]):
        best = [best[0]]
    pairs = []
    tv_min = 1.0
    for i in range(k):
        for j in range(i):
            tv = float(np.abs(H[i] - H[j]).sum() / 2)
            tv_min = min(tv_min, tv)
            if tv <= 1 - 2 * error + 1.0e-8 and check.conflict(j, i):
                pairs.append((j, i, tv))
    # A clique of mutually confusable states contributes at most one member.
    # Partition into cliques to get an upper bound without an NP-hard solve.
    incompatible = [set() for _ in range(k)]
    for i, j, _ in pairs:
        incompatible[i].add(j)
        incompatible[j].add(i)
    blocks = []
    for i in sorted(range(k), key=lambda i: -len(incompatible[i])):
        for group in blocks:
            if group.issubset(incompatible[i]):
                group.add(i)
                break
        else:
            blocks.append({i})
    # Rademacher bound: K*(1-2e) <= sum_t ||H_:t||_2. Valid for any subset.
    rad = float(np.linalg.norm(H, axis=0).sum())
    upper = min(k, n, len(blocks), check.dimension_limit())
    if upper < len(best):
        raise ArithmeticError("A constructive lower bound exceeds the computed upper bound")
    out = dict(
        states=k,
        addresses=n,
        error=error,
        singular=singular.tolist(),
        numerical_rank=rank,
        min_tv=tv_min if k > 1 else None,
        incompatible_pairs=pairs,
        min_partition_success=float(np.diag(confusion).min()),
        mean_partition_success=float(np.trace(confusion) / k),
        rademacher_numerator=rad,
        constructive_indices=best,
        lower=len(best),
        upper=upper,
    )
    if targets is not None:
        # Balanced binary priors over states. Exact minimum average absolute error.
        y = np.asarray(targets)
        if ((y == 0) | (y == 1)).all():
            ones = H.T @ y
            out["best_mean_binary_mae"] = float(
                np.minimum(ones, H.sum(0)[:, None] - ones).sum() / y.size
            )
    return out
