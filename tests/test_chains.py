from itertools import combinations, product

import numpy as np
import pytest
from check_frontier import comparison, leaf

from sunpost.capacity import ExactRows
from sunpost.chains import candidates, chain_bound, scaled


def test_chain_exclusions_cover_no_binary_solution():
    """Exhaustively check the alternating path test against every mask on toy grids."""
    rng = np.random.default_rng(2027)
    for k in [3, 4, 6]:
        words = np.array(list(product([0, 1], repeat=7)))
        for _ in range(18):
            H = rng.dirichlet(0.145 * np.ones(7), k)
            exact = 0
            e = 0.21
            for size in range(1, k + 1):
                survivor = candidates(H, size, error=e, bits=20)
                for path in combinations(range(k), size):
                    select = H[list(path)]
                    answers = words @ select.T
                    y = np.arange(size) % 2
                    if np.any(np.max(abs(answers - y), axis=1) <= e):
                        assert list(path) in survivor["paths"]
                    if all(
                        np.any(np.max(abs(answers - y), axis=1) <= e + 1e-12)
                        for y in product([0, 1], repeat=size)
                    ):
                        exact = max(exact, size)
            assert chain_bound(H, e, bits=20)["upper"] >= exact


def test_near_zero_and_equal_rows():
    a = np.eye(6)
    assert chain_bound(a, error=0)["upper"] == 6
    assert candidates(a, 6, error=0)["paths"] == [list(range(6))]
    assert chain_bound(np.ones((15, 8)) / 8, error=0.25)["upper"] == 1
    with pytest.raises(ValueError):
        chain_bound(a, bits=54)
    with pytest.raises(ValueError):
        candidates(a, 0)
    with pytest.raises(ValueError, match="unresolved"):
        candidates(a, 3, max_count=4)


def test_binary_branch_covers_both_choices():
    # Five rows of each class. One tile must receive contradictory values.
    group = [[32]] * 10
    stream = []
    visited = []
    base = dict(weights=[1] * 10)
    leaf(group, 3, dict(tile=0, branches=[base, base]), stream, visited)
    assert len(visited) == 2 and len(stream) == 6
    with pytest.raises(AssertionError):
        leaf(group, 3, dict(tile=0, branches=[base]), [], [])
    with pytest.raises(ValueError):
        leaf(group, 3, dict(weights=[1, 0] * 5), [], [])
    with pytest.raises(ValueError):
        comparison([], 2**43, 2**43)


def test_directed_rounding():
    X = np.array([[0.17, 0.28, 0.55], [0.1, 0.8, 0.1]])
    fixed = scaled(X, 2**32)
    exact = ExactRows(X, 0.1)
    for i in range(2):
        for t in range(3):
            z = int(fixed[i, t])
            assert z * exact.S[i] <= 2**32 * exact.X[i][t] < (z + 1) * exact.S[i]
