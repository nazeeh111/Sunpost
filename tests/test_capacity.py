from itertools import product

import numpy as np
import pytest

from sunpost.capacity import capacity, disjoint_decoders, hard_conflicts, solar_tv
from sunpost.decisions import costs, program, quantize
from sunpost.encode import Mask, binary_inverse


def test_uniform_disks():
    assert solar_tv(0, 0.25, 0.25) == 0
    assert solar_tv(0, 0.125, 0.25) == 0.75
    assert solar_tv(0.5, 0.25, 0.25) == 1.0
    values = [solar_tv(d, 0.25, 0.25) for d in np.linspace(0, 0.5, 100)]
    assert np.all(np.diff(values) > 0)


def test_equal_rays_opposite_targets():
    v = np.ones((2, 3)) / np.sqrt(3)
    conflict = hard_conflicts(v, [0.25, 0.25], np.eye(2), 0.1)
    assert conflict[0]["error_floor"] == pytest.approx(0.5)
    assert not hard_conflicts(v, [0.25, 0.25], np.ones((2, 4)), 0.1)
    result = capacity(np.full((5, 20), 0.05))
    assert result["lower"] == result["upper"] == 1 and result["numerical_rank"] == 1


def test_disjoint_partition_protects_all_images():
    H = np.eye(6) * 0.93 + 0.07 / 6
    C, owners = disjoint_decoders(H)
    for word in product([0, 1], repeat=6):
        y = np.array(word)
        assert np.allclose(C @ y, H @ y[owners])
        assert np.abs(H @ y[owners] - y).max() < 0.1
    cap = capacity(H)
    assert cap["lower"] == cap["upper"] == 6


def test_exact_binary_inverse_against_exhaustion():
    rng = np.random.default_rng(7)
    for _ in range(15):
        H = rng.dirichlet(np.ones(7), 5)
        y = rng.integers(0, 2, size=(5, 4))
        cost = 0.0042
        m = binary_inverse(H, y, cost).astype(int)
        all_bits = np.array(list(product([0, 1], repeat=7)))
        for column, desired in enumerate(y.T):
            loss = abs(all_bits @ H.T - desired).sum(1) + cost * all_bits.sum(1)
            got = abs(H @ m[column] - desired).sum() + cost * m[column].sum()
            assert got == pytest.approx(loss.min())
        best = capacity(H, targets=y)["best_mean_binary_mae"]
        assert best == pytest.approx(abs(H @ binary_inverse(H, y).T - y).mean())


def test_upper_bound_cannot_undercut_exhaustive_capacity():
    rng = np.random.default_rng(123)
    eps = 0.21
    for k in (3, 5):
        for _ in range(15):
            H = rng.dirichlet(0.2 * np.ones(6), k)
            bits = np.array(list(product([0, 1], repeat=6)))
            pred = H @ bits.T
            exact = 0
            for choose in product([False, True], repeat=k):
                sel = pred[np.array(choose)]
                n = len(sel)
                if n <= exact:
                    continue
                if all(
                    np.any(np.max(abs(sel - np.array(y)[:, None]), axis=0) <= eps + 1e-12)
                    for y in product([0, 1], repeat=n)
                ):
                    exact = n
            r = capacity(H, eps)
            assert r["lower"] <= exact <= r["upper"]


def test_quantization():
    rng = np.random.default_rng(9)
    H = rng.dirichlet(np.ones(128), 84)
    c, Q = quantize(H)
    assert np.all(c.sum(1) == Q) and np.all(c >= 0)
    assert np.max(np.abs(c - Q * H)) <= 1 + 1e-9
    assert int(Q) * len(H) * 2 < (1 << 32)
    a, b, p, c, Q = costs(H, rng.integers(0, 2, (3, 84)), 0.1)
    assert (a + b == c.sum(0)).all()


def test_rattle_records_can_reject_wrong_tiles(small):
    d = small
    raw, expected, counts = program(d.job, d.plate, d.train, d.mask)
    stream = np.frombuffer(raw, dtype="<u4").reshape(-1, 4).astype(np.int64)
    assert len(stream) == len(expected)
    mode, a, b, c = stream.T
    evaluate = np.where(mode == 0, a > b + c, (a <= b) & (b <= a + c))
    assert np.array_equal(evaluate, expected)
    bad = Mask(d.mask.patterns.copy(), d.mask.index)
    bad.patterns[0, 0] ^= True
    raw2, expect2, _ = program(d.job, d.plate, d.train, bad)
    # The downstream response questions change, the optimization inputs do not.
    end = counts["unique_tiles"]
    assert raw[: 16 * end] == raw2[: 16 * end]
    assert np.count_nonzero(expect2[:end] != evaluate[:end]) == 1
    assert raw[16 * end :] != raw2[16 * end :]


@pytest.mark.parametrize(
    "a,count",
    [(7 / 8 - 2**-35, 1), (np.nextafter(7 / 8, 0), 1), (7 / 8, 2), (np.nextafter(7 / 8, 1), 2)],
)
def test_threshold_certificates(a, count):
    H = np.array([[a, 1 - a], [1 - a, a]])
    result = capacity(H, 1 / 8)
    assert result["lower"] == result["upper"] == count
    assert len(result["incompatible_pairs"]) == 2 - count
    costs = [
        max(abs(p - y) for p, y in zip(H @ bits, [1, 0])) for bits in product([0, 1], repeat=2)
    ]
    assert min(costs) == 1 - a


def test_rational_bounds_scale_and_sparse():
    from sunpost.capacity import ExactRows

    H = np.array([[7.0, 1.0, 0.0], [1.0, 7.0, 0.0]])
    R = ExactRows(H, 1 / 8)
    assert not R.conflict(0, 1)
    assert R.accepts([0, 1], np.array([0, 1, 0]))
    assert R.dimension_limit() >= 2
    with pytest.raises(ValueError, match="stochastic"):
        capacity(H)
