from dataclasses import replace

import numpy as np
import pytest
from receiver import beam_shift, move_pixel
from screen import geometry, ray_check
from tolerance_check import pointing

from sunpost.bundle import save, verify
from sunpost.mixer import Mixer, center, contact, exit_map, optimize, transport, verdict
from sunpost.motion import assess, smooth, trajectory
from sunpost.optics import Tolerance, kernels
from sunpost.well_cad import make


def test_rotation_covariance(small):
    for slope in ([0.0, 0.0], [0.55, 0.0], [0.02, -0.79], [0.235, 0.15]):
        case = pointing(slope, 10)
        assert case["max_delta"] < 1e-6
    assert case["transverse_variance_factor"] > 1
    p = small.plate
    z = Tolerance(register_mm=0, gap_mm=0, roll_deg=0, aim_deg=0.3)
    q = np.array([[0.0, 0.0], [0.55, 0.0]])
    a = kernels(p, q, 0.265, tol=z)
    b = kernels(p, q, 0.265, tol=z, aim_model="mount")
    assert np.allclose(a[0], b[0])
    assert np.linalg.norm(a[1]) < np.linalg.norm(b[1])
    with pytest.raises(ValueError, match="pointing"):
        kernels(p, q, 0.265, aim_model="incorrect")


def test_after_film_parallax(small):
    p = small.plate
    q = np.array([0.25, -0.5])
    assert np.allclose(beam_shift(q, 0.7, 1), q * 0.7)
    assert np.linalg.norm(beam_shift(q, 1, 1.53)) < np.linalg.norm(q)
    T = small.H.reshape(-1, p.cells, p.cells)
    shift = np.zeros((len(T), 2))
    base = move_pixel(small, T, shift)
    assert np.allclose(base, small.mask.pixels(small.H @ small.mask.patterns.T))
    for axis in (0, 1):
        for sign in (-1, 1):
            shift[:] = 0
            shift[:, axis] = p.feature * sign
            simulated = move_pixel(small, T, shift)
            fine = small.mask.raster()
            direct = []
            for row in T:
                F = np.tile(row, small.mask.index.shape) * fine
                exact = np.roll(F, sign, axis=1 - axis)
                outside = slice(0, 1) if sign > 0 else slice(-1, None)
                if axis == 0:
                    exact[:, outside] = 0.0
                else:
                    exact[outside, :] = 0.0
                h, w = small.mask.index.shape
                direct.append(exact.reshape(h, p.cells, w, p.cells).sum((1, 3)))
            assert np.allclose(simulated, direct, atol=1e-12)


def test_lambertian_well(small):
    p = small.plate
    m = Mixer(6.3)
    K, tail = transport(p, m)
    G, _ = transport(p, m, matrix=False)
    assert np.allclose(K, K.T) and np.allclose(K.sum(0), G)
    assert np.min(K) >= 0 and np.max(G) < 1
    low, _ = transport(p, replace(m, reflectance=0.6), matrix=False)
    assert np.all(low < G)
    ref = ray_check(p, m, 0, power=16)
    assert abs(G[0] - ref.sum()) < 0.001
    assert abs(K[:, 0] - ref).sum() < 0.055
    light = small.job.light
    x, y = 3, 4
    A = contact(small, 0, (x, y))
    assert A.mean() + light.reflect * light.viewer_lux / np.pi > 0
    B = exit_map(p, m, K, A)
    inside = center(p, m, B)
    assert inside.min() / inside.max() > 0.8 and B.mean() < A.mean()
    with pytest.raises(ValueError, match="half wall"):
        verdict(small, m, G, shift=[1.0, 0.0])


def test_reject_walls_on_an_animation(small, tmp_path):
    run = optimize(small, ratios=[1.75])
    assert run["selected"] is None
    assert run["candidates"][0]["open_field"]["min_to_peak"] < 0.6
    with pytest.raises(ValueError, match="No depth"):
        make(small, run, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
    accepted = optimize(small, ratios=[1.75], continuity=0.4)
    path = tmp_path / "permissive"
    make(small, accepted, path)
    result = geometry(path, small, Mixer(6.3))
    assert result["bores"] == 192 and result["euler_characteristic"] == -382


def test_motion_profiles_and_windows(small, tmp_path):
    original = replace(
        small, job=replace(small.job, search=replace(small.job.search, hold_seconds=360))
    )
    selected = smooth(original, [90, 360], segments=8)
    assert selected.job.search.hold_seconds == 360
    assert selected.stats["motion"]["candidates"][0]["path"]["largest_common_on_loss"] > 0.25
    result = assess(selected, trajectory(selected, 8))
    assert result["largest_common_on_loss"] < 0.05
    assert verify(save(selected, tmp_path / "smooth"))["expected"]["meets"]
    with pytest.raises(ValueError, match="segments"):
        trajectory(selected, 1)
