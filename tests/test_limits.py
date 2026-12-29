from dataclasses import replace
from itertools import product

import numpy as np
import pytest

from sunpost.bundle import quota, save, verify
from sunpost.cloud import cloud, irradiance, quota_code, quota_matrix, sky_screen
from sunpost.decisions import costs, program
from sunpost.encode import Mask
from sunpost.optics import Tolerance
from sunpost.stress import _knots, biased_area, stress


def test_bias_matches_exact_integer_raster():
    from scipy.ndimage import maximum_filter, minimum_filter

    a = np.random.default_rng(1).integers(0, 2, (8, 12))
    hi = np.kron(a, np.ones((10, 10)))
    m = Mask.from_raster(a, 4)
    for bias, op in [(0.2, maximum_filter), (-0.2, minimum_filter)]:
        expected = op(hi, size=5, mode="constant", cval=0).reshape(8, 10, 12, 10).mean((1, 3))
        assert np.allclose(biased_area(m, bias), expected, atol=1e-6)
    with pytest.raises(ValueError):
        biased_area(m, -0.5)


def test_perfect_build_matches_nominal(small):
    z = Tolerance(**dict.fromkeys(vars(small.job.tol), 0))
    exact = replace(small, job=replace(small.job, tol=z))
    result = stress(exact, 1, grid=3, oversample=4)
    assert result["trials"][0]["mean_mae"] == pytest.approx(
        small.stats["nominal"]["mean_mae"], abs=1e-6
    )
    offsets, weights = _knots(small.job, small.plate, 0.01, 0.001, 3)
    assert np.allclose(weights.sum(0), 1)
    assert (weights >= 0).all()


def test_replay_stress(small):
    r = stress(small, 3, seed=5)
    matched = stress(small, 3, seed=5)
    assert r["passed"] == matched["passed"]
    for a, b in zip(r["trials"], matched["trials"]):
        assert a["mean_mae"] == b["mean_mae"]
        assert np.array_equal(a["sample"], b["sample"])


def test_quota_optimality(small):
    # Check all admissible fixed-area bitmaps on a tiny synthetic pupil partition.
    rng = np.random.default_rng(4)
    h = rng.dirichlet(np.ones(9), 6)
    j = small.job
    target = j.targets[0]
    result = quota_code(j, h, target, 1 / 3, 2 / 3)
    bits = result.raster().reshape(12, 3, 16, 3).transpose(0, 2, 1, 3).reshape(-1, 9)
    allbits = np.array(list(product([0, 1], repeat=9)))
    lit, dark, _, _, _ = costs(h, j.y.T, 0)
    assert np.array_equal(bits.sum(1), np.where(target.ravel(), 6, 3))
    for i in range(0, len(bits), 9):
        candidates = allbits[allbits.sum(1) == bits[i].sum()]
        cost = dark[i] - lit[i]
        assert cost @ bits[i] == (candidates @ cost).min()


def test_cloud_code_can_be_verified(tmp_path, small):
    d = cloud(small, small.job.targets[4], limit=0.1)
    assert max(r["max_error"] for r in d.stats["training_frames"]) <= 0.1
    assert d.stats["cloud"]["overcast"]["contrast"] > 1
    assert np.array_equal(d.mask.raster().sum(), quota(d).sum())
    raw, expected, detail = program(d.job, d.plate, d.train, d.mask, quota=quota(d))
    mode, a, b, c = np.frombuffer(raw, dtype="<u4").reshape(-1, 4).astype(np.int64).T
    assert np.array_equal(expected, np.where(mode == 0, a > b + c, (a <= b) & (b <= a + c)))
    assert verify(save(d, tmp_path / "alt"))["questions"]["optimization"] == "fixed area"
    with pytest.raises(ValueError, match="0 <="):
        quota_matrix(d.job.targets[0], 0.7, 0.2, d.plate.cells)


def test_sky_projection_convergence(small):
    coarse = sky_screen(small, 18000, 25, samples=4)
    fine = sky_screen(small, 18000, 25, samples=9, pupil_order=3)
    assert np.max(abs(coarse - fine)) < 0.15
    assert np.min(irradiance(small, "uniform")) > 0
    assert np.max(irradiance(small, "uniform")) < small.job.light.clear


def test_full_comparison_sweep(small):
    from sunpost.stress import lighting_sweep

    report = lighting_sweep(small)
    assert len(report["cases"]) == 63
    assert report["max_viewer_lux"] > small.job.light.viewer_lux
    assert report["cases"][0]["contrast"] > report["cases"][18]["contrast"]
