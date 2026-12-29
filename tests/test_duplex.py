"""Adversarial checks for complementary groups, photometry and capacity witnesses."""

from dataclasses import replace
from itertools import product
from pathlib import Path

import numpy as np
import pytest

from sunpost.bundle import read, save, verify
from sunpost.cloud import cloud
from sunpost.design import Incompatible, design
from sunpost.duplex import (
    UNIT,
    compile_mask,
    duplex,
    exact_floor,
    extremes,
    layout,
    questions,
    recheck,
    validate,
)
from sunpost.optics import Mount, Plate, kernels

ROOT = Path(__file__).parents[1]


def test_extrema_are_exact():
    labels = validate([1, -1, 0, -2, 2, 3, -3, 0, 1, -1, 4, -4], 4, 12)
    rng = np.random.default_rng(421)
    H = rng.random((4, 12))
    H /= H.sum(1, keepdims=True)
    words = np.array(list(product([0, 1], repeat=5)))
    printed = np.logical_xor(words[:, np.abs(labels)], labels < 0)
    assert np.array_equal(printed.sum(1), 5 + 2 * words[:, 0])
    values = printed @ H.T
    for idx in [np.arange(1, 5), np.zeros(4, dtype=int)]:
        lower, upper = extremes(H, labels, 4, idx)
        for i, row in enumerate(idx):
            assert lower[i] == pytest.approx(values[words[:, row] == 1, i].min())
            assert upper[i] == pytest.approx(values[words[:, row] == 0, i].max())
    T = exact_floor(H, labels)
    a, _ = extremes(H, labels, 4, np.arange(1, 5))
    assert np.max(abs(T / UNIT - a)) <= 1 / UNIT


def test_unequal_or_missing_groups_fail():
    for roles in [
        [1, 1, -1, 0],
        [-1, 1, -1, 1],
        [1, -1, 0, 2],
        [0.5, 1, -1, 0],
        [99, 1, -1, 0],
        [],
    ]:
        with pytest.raises(ValueError):
            validate(roles, 1, 4)
    assert validate([1, -1, 0, 0], 1, 4).tolist() == [1, -1, 0, 0]


def test_paired_tile_count_and_complete_roundtrip(small, tmp_path):
    j = replace(
        small.job,
        search=replace(small.job.search, hold_seconds=0, contrast=2.0),
        light=replace(small.job.light, viewer_lux=20, diffuse_lux=4000),
    )
    parent = design(j)
    sky = j.targets[2]
    d = duplex(parent, sky, minimum=1.01)
    props = d.stats["duplex"]
    label = np.asarray(props["mapping"])
    assert props["bounds"]["sources_per_pixel"] == len(j.events) + 1
    assert props["bounds"]["nominal"]["min_hit"] >= 1 - j.search.error
    assert np.array_equal(recheck(d).raster(), d.mask.raster())
    full = save(d, tmp_path / "x", viewer=False)
    assert verify(full)["questions"]["optimization"] == "duplex"
    assert questions(d, d.mask)["direct_tests"] == 2 * len(j.events)
    assert np.array_equal(
        duplex(parent, sky, labels=label, minimum=1.01).mask.raster(), d.mask.raster()
    )
    with pytest.raises(Incompatible):
        duplex(parent, sky, labels=label, minimum=500.0)
    with pytest.raises(ValueError):
        duplex(parent, sky, labels=label, limit=0.1)
    with pytest.raises(ValueError):
        cloud(d, sky)
    with pytest.raises(ValueError):
        duplex(d, sky)
    with pytest.raises(ValueError):
        layout(parent, float("nan"))
    with pytest.raises(ValueError):
        compile_mask(j, label, np.ones((1, 1)))
    props["bounds"]["nominal"]["min_hit"] = 0.0
    with pytest.raises(ValueError, match="Stored"):
        recheck(d)


def test_registration_interpolation_is_conservative():
    from registration import curve, full_cutoff

    p = Plate(1.2, 12, 10.0, 0.2, Mount(165, 60), (0.05, -0.13))
    a = np.zeros((12, 12), bool)
    a[4:9, 4:8] = True
    q = np.array([0.131, 0.022])
    grid, report = curve(p, q, 0.265, a, 0.004, 3)
    f = full_cutoff(p)
    rng = np.random.default_rng(7910)
    for dx, dy in rng.uniform(-0.012, 0.012, (13, 2)):
        mass = kernels(p, q, 0.265, registration=[dx, dy], oversample=f)[0]
        actual = mass @ a.ravel()
        x, y = np.array([dx, dy]) / 0.004 + 3
        ix, iy = int(x), int(y)
        block = grid[iy : iy + 2, ix : ix + 2]
        interp = np.array([1 + iy - y, y - iy]) @ block @ np.array([1 + ix - x, x - ix])
        assert abs(actual - interp) < report["residual"] + 1e-11


def test_dual_bound_by_exhaustion():
    from duplex_limit import certified, propose, setup

    H = np.array([[0.6, 0.1, 0.25, 0.05], [0.1, 0.6, 0.25, 0.05]])
    weight = np.array([0.3, 0.1, 0.25, 0.35])
    Y, required = setup(H, 0.2)
    w = propose(H, 0.2, weight)
    v = certified(Y, required, weight, w, [])
    candidates = [np.array(b) for b in product([0, 1], repeat=4) if (H @ b >= 0.8).all()]
    assert 0 < v["lower_fraction"] <= min(weight @ b for b in candidates)
    assert v["lower_fraction"] <= 1


def test_critical_counterexample_is_replayable():
    import json

    d = read(ROOT / "editions/duplex")
    data = json.loads((ROOT / "studies/registration.json").read_text())
    assert data["joint_box_mm"] > 0.05
    witness = data["counterexample"]
    word = np.array(witness["word_including_sky"])
    labels = np.array(d.stats["duplex"]["mapping"])
    mask = np.logical_xor(word[abs(labels)], labels < 0)
    q, _ = d.plate.mount.project(d.job.vectors)
    i = witness["event"] - 1
    assert word[i + 1] == 1
    full = data["full_harmonic_side"] // d.plate.cells
    H = kernels(
        d.plate, q[i], d.job.radii[i], registration=witness["registration"], oversample=full
    )
    assert H[0] @ mask == pytest.approx(witness["response"])
    assert 1 - H[0] @ mask > d.job.search.error


def test_threshold_is_conservative_at_one_quantum():
    h = np.array([[1 - 2**-20, 2**-20, 0.0]])
    assert exact_floor(h, np.array([1, -1, 0]))[0] == UNIT - (UNIT >> 20)
    a = np.nextafter(0.875, 0)
    assert exact_floor(np.array([[a, 1 - a, 0.0]]), np.array([1, -1, 0]))[0] == 7 * UNIT // 8 - 1
