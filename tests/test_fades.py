"""Independent checks for the direct, continuous crossfade result."""

from itertools import combinations_with_replacement, product
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from check_fade import fit, records, validate
from fade_bound import ACCEL, RADIUS_RATE, grid, lower_curves, projected
from fade_witness import CASES, group_minima
from path_speed import study
from registration import full_cutoff

from sunpost.bundle import read
from sunpost.optics import Plate, kernels
from sunpost.solar import Mount

ROOT = Path(__file__).resolve().parents[1]


def test_path_bounds():
    d = read(ROOT / "editions/duplex")
    result = study(d, step=60)
    assert len(result["arcs"]) == 18
    assert result["maximum_acceleration_bound"] < ACCEL
    assert result["radius"]["first"] < RADIUS_RATE
    with pytest.raises(ValueError):
        projected(d.job, d.plate, 7, 120)  # crossing a site
    with pytest.raises(ValueError):
        projected(d.job, d.plate, 1, 13)  # not an integral number of microseconds


def test_unsigned_and_signed_envelopes():
    rng = np.random.default_rng(28470)
    Q = 8
    paths = np.array([[0, *p, Q] for p in combinations_with_replacement(range(Q + 1), 3)])
    for trial in range(60):
        curves = rng.integers(-2, Q + 1, size=(2, 5, 3))
        curves[:, :, 2] = rng.integers(0, Q + 1, size=(2, 5))
        curves[:, 0, 0] = curves[:, -1, 1] = Q
        a, b, c = curves.min(axis=0).T
        # Exhaust all monotone paths including plateaus.
        error = np.maximum.reduce([Q - c + 0 * paths, Q - a - paths, paths - b]).max(axis=1)
        best = fit(curves, Q)
        assert best["error"] == error.min()
        assert len(records(curves, Q, best)) == 2 + 4 + 3 * 2 * 5
        with pytest.raises(ValueError):
            records(curves, Q, dict(best, error=best["error"] - 1))
    g = [[[8, -4, 8], [4, 4, 8], [-3, 8, 8]]]
    assert fit(g, Q)["error"] == 4
    with pytest.raises(ValueError):
        validate(np.array(g) / Q, Q)
    with pytest.raises(ValueError):
        validate(g, 2**31)
    with pytest.raises(ValueError):
        records(g, Q, dict(error=4, fade=[0, 4, 7]))
    with pytest.raises(ValueError):
        records([[[8, 8, 8]] * 4], Q, dict(error=1, fade=[0, 5, 4, 8]))


def test_paired_worst_cases():
    labels = np.array([0, -1, 1, 3, 2, -3, -2, 0, 1, -1])
    d = SimpleNamespace(stats={"duplex": {"mapping": labels}}, job=SimpleNamespace(events=[0] * 3))
    h = np.array([[2, 12, 1, 10, 13, 17, 2, 3, 15, 4]]) / 79
    for i in [1, 2]:
        found = group_minima(d, h, [i])[0]
        for (a, b), response in zip(CASES, found, strict=True):
            levels = []
            for word in product((0, 1), repeat=4):
                if word[i : i + 2] != (a, b):
                    continue
                mask = np.logical_xor(np.array(word)[abs(labels)], labels < 0)
                levels.append(h[0, mask].sum())
            assert response == pytest.approx(min(levels))
    with pytest.raises(ValueError):
        group_minima(d, h, [0])


@pytest.mark.parametrize("retain", [60, 100000])
def test_between_knots_at_full_bandwidth(retain):
    plate = Plate(0.68, 8, 9, 0.053, Mount(180, 60), (0.01, -0.085))

    # A smooth path with curvature and a varying solar radius. The linear
    # interpolation target must be below the untruncated optical calculation.
    def trace(t):
        x = 0.03 + 6e-5 * t
        y = -0.08 - 5e-5 * t + 3e-8 * t**2
        return np.column_stack((x, y)), np.radians(0.265) + t * 7e-11

    dt = 8.0
    q, r = trace(np.arange(6) * dt)
    b = dict(q_max=0.10, speed=0.000080, r_min=0.0045, r_max=0.0048)
    # Uneven groups excite enough harmonics to exercise the omitted tail.
    partition = np.random.default_rng(1932).integers(0, 4, size=64)
    shapes = [partition == i for i in (0, 2)]
    curves, diag = lower_curves(plate, shapes, grid(plate), dt, q, r, b, retain)
    assert (diag["tail"] > 0).all() if retain == 60 else (diag["tail"] == 0).all()
    if retain > 1000:
        q2, r2 = trace(np.arange(11) * dt / 2)
        refined, _ = lower_curves(plate, shapes, grid(plate), dt / 2, q2, r2, b, retain)
    t = np.linspace(0, 5 * dt, 81)
    qs, rs = trace(t)
    h = kernels(plate, qs, np.degrees(rs), oversample=full_cutoff(plate))
    for j, region in enumerate([shapes[0], shapes[1], shapes[0] | shapes[1]]):
        direct = h[:, region].sum(1)
        lower = np.interp(t / dt, np.arange(6), curves[:, j])
        assert np.all(lower <= direct)
        if retain > 1000:
            fine = np.interp(t / (dt / 2), np.arange(11), refined[:, j])
            assert (fine <= direct).all()
            assert (direct - fine).max() < 0.6 * (direct - lower).max()
            assert (direct - fine).max() < 0.003


def test_parseval_refinement_on_every_short_word():
    from dataclasses import replace

    from fade_refine import certificate_radius, refine

    d = read(ROOT / "editions/duplex")
    plate = Plate(0.68, 8, 9, 0.053, d.plate.mount, (0.02, -0.015))
    roles = np.zeros(64, dtype=int)
    roles[:42] = np.tile([1, -1, 2, -2, 3, -3], 7)
    np.random.default_rng(61037).shuffle(roles)
    d = replace(
        d,
        plate=plate,
        job=replace(d.job, events=d.job.events[:3], targets=d.job.targets[:3]),
        stats={"duplex": {"mapping": roles}},
    )
    radius = certificate_radius(roles, 3, 8)
    damaged = roles.copy()
    damaged[damaged == 1] = 2
    with pytest.raises(ValueError):
        certificate_radius(damaged, 3, 8)
    f = refine(d, 1, 120, 56, 63)
    assert f["side_check_L1"] < 1e-12
    _, q, r, _ = projected(d.job, plate, 1, 1200)
    H = kernels(plate, q[560:631], np.degrees(r[560:631]), oversample=full_cutoff(plate))
    from fade_bound import UNIT

    for word in product((0, 1), repeat=4):
        bits = np.logical_xor(np.array(word)[abs(roles)], roles < 0)
        ac = np.fft.ifft2(bits.reshape(8, 8))
        ac[0, 0] = 0
        assert np.linalg.norm(ac) == pytest.approx(radius)
        if word[1:3] == (0, 0):
            continue
        group = CASES.index(word[1:3])
        lower = np.interp(np.arange(71) / 10, np.arange(8), f["knots"][:, group] / UNIT)
        assert np.all(H[:, bits].sum(1) >= lower)


def test_subdivision_has_no_upward_jump():
    from check_fade import join_bounds

    d = dict(
        divisions=4,
        transitions=[dict(step_s=2)],
        unit=100,
        hashes={"plan.json": "a", "report.json": "b"},
        model_sha256="c",
        acceleration=1,
        radius_rate=2,
    )
    C = np.array([[[100, -1, 99], [67, 31, 96], [49, 50, 99], [20, 79, 98], [0, 98, 98]]])
    row = dict(
        event=4,
        divisions=8,
        start=2,
        end=6,
        unit=100,
        step_s=1,
        plan_sha256="a",
        report_sha256="b",
        model_sha256="c",
        acceleration=1,
        radius_rate=2,
        knots=[[76, 23, 98], [60, 35, 99], [48, 50, 99], [41, 60, 99], [26, 73, 99]],
    )
    Z, N, t = join_bounds(C, [4], d, [row])
    assert N == 8 and t == [0, 2, 3, 4, 5, 6, 8]
    assert Z[0, 1].tolist() == [67, 23, 96] and Z[0, 5].tolist() == [20, 73, 98]
    assert Z[0, 2].tolist() == [60, 35, 97]
    with pytest.raises(ValueError):
        join_bounds(C, [4], d, [dict(row, model_sha256="fake")])
    with pytest.raises(ValueError):
        join_bounds(C, [4], d, [row, row])


def test_compact_curve_both_roundings():
    from fade_recipe import check, exact, search

    t = [0, 1, 2, 3, 4, 5, 6]
    S = np.array([[[100 - i * 16 - 1, 1 + 16 * i, 98] for i in t]])
    recipe = search(S, 100, t, 6)
    verify = check(S, 100, t, 6, recipe)
    assert verify["records"] == 2 * (2 + 6 + 3 * 7)
    with pytest.raises(ValueError):
        check(S, 100, t, 6, dict(recipe, error=0))
    with pytest.raises(ValueError):
        exact(S, 100, t, 6, [0, 2, 1], 1)
    error, lo, hi = exact(S, 100, t, 6, [0, 1], 1)
    assert error <= 5 and lo[1] == 16 and hi[1] == 17
