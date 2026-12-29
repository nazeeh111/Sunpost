from itertools import product

import numpy as np
import pytest

from sunpost.joint import allocation, obstruction


def test_joint_obstruction_when_all_pairs_pass():
    H = np.array([[1, 1, 0], [0, 1, 1], [1, 0, 1]]) / 2
    floor = obstruction(H, [1, 1, 0])
    assert floor["error_floor"] == pytest.approx(1 / 3)
    for i, j in [(0, 1), (1, 2), (2, 0)]:
        assert obstruction(H[[i, j]], [1, 0])["error_floor"] == pytest.approx(0.25)
    assert np.max(abs(H @ np.array([1 / 3, 1, 1 / 3]) - [1, 1, 0])) == pytest.approx(1 / 3)


def test_ownership_bounds_by_full_enumeration():
    rng = np.random.default_rng(12)
    for rows in (2, 3, 4):
        H = rng.dirichlet(np.ones(5), rows)
        test = allocation(H)
        best = max(
            min(sum(H[i, x] for x in range(5) if labels[x] == i) for i in range(rows))
            for labels in product(range(rows), repeat=5)
        )
        assert test["lower"] - 1e-10 <= best <= test["upper"] + 1e-10
