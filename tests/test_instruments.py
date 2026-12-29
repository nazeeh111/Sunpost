"""Cross-check optical calibration, complementary exposure and photon claims."""

import csv
from itertools import product
from math import exp, factorial, log
from pathlib import Path

import numpy as np
import pytest
from gauge_trials import independent
from solar_shape import disk, sensitivity

from sunpost.bundle import check_manifest, read
from sunpost.cli import main
from sunpost.gauge import fit, positions, readout, response
from sunpost.mixture import limits, margins
from sunpost.noise import capacity, errors, required_gain, single

ROOT = Path(__file__).parents[1]


def test_source_profile():
    assert disk(0.0, 550) == pytest.approx(1.0)
    report = sensitivity()
    assert report["separation"][2]["sep_deg"] == pytest.approx(0.34436, abs=0.00001)
    assert max(k["max_quad_delta"] for k in report["bands"]) < 1e-9
    with pytest.raises(ValueError):
        disk(1.0, 800.0)


def test_mixture_exhaustive():
    rows = np.array([[-0.1, 3.1, -0.04, 0.4], [-0.3, 0.1, 3.2, 0.5]])
    sky = np.array([[3.0, 0.1, -0.05, 0.6], [2.75, -0.1, 0.15, 0.8]])
    words = np.array(list(product([0, 1], repeat=3)))
    for weight in [0.0, 0.5, 0.843, 1.0]:
        results = margins(rows, sky, weight)
        for j, s in enumerate(rows):
            values = (
                np.array([weight * s + (1 - weight) * r for r in sky])
                @ np.column_stack([words, np.ones(8)]).T
            )
            for channel, i in enumerate([j + 1, 0]):
                assert results[j, channel, 0] == pytest.approx(values[:, words[:, i] == 1].min())
                assert results[j, channel, 1] == pytest.approx(values[:, words[:, i] == 0].max())
    out = limits(rows, sky, [2, 2])
    a = out["minimum_sun_weight"]
    b = out["maximum_cloud_mode_sun_weight"]
    assert 0 < b < a < 1
    for vi, s, direction in [(0, a, -1), (1, b, 1)]:

        def check(f):
            return min(margins(rows, sky, f)[:, vi, 0] - 2 * margins(rows, sky, f)[:, vi, 1])

        assert check(s) >= 0 and check(s + 0.000002 * direction) < 0


def test_radiance_fit_and_corrections(tmp_path):
    d = read(ROOT / "editions/duplex")
    marks, extent = positions(d)
    assert len(marks) == 16 and extent.tolist() == pytest.approx([272.6, 184.4])
    point = [0.05, -0.033]
    offsets = [v.sign * point[v.axis] for v in marks]
    y = response(d.plate, d.job.light, offsets)
    assert np.all(y > 0)
    recovered = fit(d, y)
    assert recovered["front_translation_mm"] == pytest.approx([-x for x in point], abs=1e-5)
    assert recovered["front_rotation_deg"] == pytest.approx(0, abs=1.0e-7)
    alternative = independent(d.plate, d.job.light, offsets, 0.25, 0)
    assert fit(d, alternative)["center_mm"] == pytest.approx(point, abs=1e-4)
    pairs = tmp_path / "readings.csv"
    with pairs.open("x", newline="") as f:
        table = csv.writer(f)
        table.writerow(["mark", "illuminated", "background"])
        for m, value in reversed(list(zip(marks, y))):
            table.writerow([m.name, value + 0.3, 0.3])
    assert readout(d, pairs)["center_mm"] == pytest.approx(point, abs=1e-5)
    with pytest.raises(ValueError):
        fit(d, [0] * 16)
    with pytest.raises(ValueError):
        fit(d, [1, 0] * 8)
    with pytest.raises(ValueError):
        fit(d, [1] * 15)
    with pytest.raises(ValueError):
        positions(read(ROOT / "editions/postcard"))


def test_gauge_header_and_count_failure(tmp_path):
    d = read(ROOT / "editions/duplex")
    m, _ = positions(d)
    sample = tmp_path / "bad.csv"
    sample.write_text("mark,illuminated,background\n" + (m[0].name + ",1,0\n") * 16)
    with pytest.raises(ValueError):
        readout(d, sample)
    with pytest.raises(ValueError):
        readout(d, ROOT / "alignment/readings.csv")
    with pytest.raises(ValueError):
        response(d.plate, d.job.light, [1], radius=-1)


def test_poisson_thresholds():
    def cumulative(n, mean):
        return sum(exp(-mean) * mean**j / factorial(j) for j in range(n))

    for threshold in [1, 2, 5, 15]:
        assert errors(threshold, 1.5, 6.2) == pytest.approx(
            [1 - cumulative(threshold, 1.5), cumulative(threshold, 6.2)]
        )
    for a, b in [(2.0, 8.0), (0.0, 4.0), (0.01, 1.0)]:
        v = single(a, b)
        err = min(sum(errors(k, a, b)) / 2 for k in range(1, 32))
        assert v["equal_prior_error"] == pytest.approx(err)
    # An exhaustive scan over thresholds at slightly less gain fails.
    for dark in [0.0, 2.0]:
        result = required_gain(2.0, 5.0, dark, 0.01)
        assert max(result["false_black"], result["false_white"]) <= 0.01000001
        gain = 0.999999 * result["gain"]
        assert all(max(errors(k, 2 * gain + dark, 5 * gain + dark)) > 0.01 for k in range(1, 300))


def test_poisson_information_radius():
    assert capacity(0.0, 2.0) == pytest.approx(2 / exp(1) / log(2.0))
    assert capacity(2.0, 2.0) == 0
    with pytest.raises(ValueError):
        capacity(2.0, 1.0)
    with pytest.raises(ValueError):
        required_gain(2.0, 1.0, 0.0, 0.1)
    for a, b in [(1.2, 1.21), (0.5, 12.0), (20.0, 25.0)]:
        # Lower bound from explicit input distributions. Group all counts >=80.
        mus = np.linspace(a, b, 5)
        k = np.arange(80)
        p = np.array([[exp(-m) * m ** int(j) / factorial(int(j)) for j in k] for m in mus])
        p = np.c_[p, np.maximum(0, 1 - p.sum(1))]
        p = p / p.sum(1, keepdims=True)
        for w in [np.ones(5) / 5, np.array([0.5, 0, 0, 0, 0.5])]:
            marginal = w @ p
            valid = (p > 0) & (marginal[None, :] > 0)
            info = (p * w[:, None])[valid] @ np.log2((p / np.maximum(marginal, 1e-200))[valid])
            assert 0 <= info <= capacity(a, b) + 1e-9


def test_reading_a_model_requires_valid_hashes(tmp_path):
    import shutil

    case = tmp_path / "card"
    shutil.copytree(ROOT / "editions/postcard", case)
    check_manifest(case)
    (case / "report.json").write_text("{}")
    with pytest.raises(ValueError):
        check_manifest(case)
    assert main(["simulate", str(case), "-o", str(tmp_path / "bad")]) == 2
    assert not (tmp_path / "bad").exists()
