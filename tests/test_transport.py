from dataclasses import replace

import numpy as np
import pytest
from wave_reference import angular, geometric

from sunpost.encode import Mask, readback, simulate
from sunpost.optics import Lighting, Mount, Plate, Tolerance, kernels, wrapped

P = Plate(3.2, 32, 10, 0.32, Mount(180, 75))


def test_normalization_and_spectral_superposition():
    q = np.array([[0.02, 0.1], [-0.31, 0.25], [0.0, 0.0]])
    H = kernels(P, q, [0.261, 0.271, 0.265], spectral=((0.00046, 0.2), (0.00062, 0.8)))
    first, second = [
        kernels(P, q, [0.261, 0.271, 0.265], spectral=((w, 1),)) for w in [0.00046, 0.00062]
    ]
    assert np.allclose(H.sum(1), 1) and np.all(H >= 0)
    assert np.abs(H - 0.2 * first - 0.8 * second).max() < 1e-5


def test_projected_square_overlap():
    for q in ([0, 0], [0.027, -0.13], [0.26, 0.32]):
        wave = kernels(P, q, 0.266, spectral=((0, 1),), oversample=8)[0]
        exact = geometric(P, q, 0.266, 16)
        assert abs(exact.sum() - 1) < 1e-10
        assert np.linalg.norm(exact - wave, 1) < 0.0015


def test_independent_scalar_field():
    q = [0.13, -0.23]
    # Limited grid reference. A much finer independent study is shipped separately.
    a, energy = angular(P, q, 0.265, res=7, order=2)
    b = kernels(P, q, 0.265, oversample=5)[0]
    assert 0.96 < energy < 1
    assert np.abs(a - b).sum() / 2 < 0.03


def test_wide_beam_sun_and_tolerance():
    beam = kernels(P, [0.05, 0.03], 0, oversample=7)
    disc = kernels(P, [0.05, 0.03], 0.27, oversample=7)
    blur = kernels(P, [0.05, 0.03], 0.27, oversample=7, tol=Tolerance(register_mm=0.22))
    assert np.linalg.norm(blur) < np.linalg.norm(disc) < np.linalg.norm(beam)
    narrow = kernels(replace(P, aperture=0.075), [0, 0], 0)
    geo = kernels(replace(P, aperture=0.075), [0, 0], 0, spectral=((0, 1),))
    assert np.abs(narrow - geo).sum() > 0.05


def test_angular_folding():
    q = [-0.08, 0.03]
    a = kernels(P, q, 0.26)
    b = kernels(P, q, 0.26, registration=(P.pitch, -2 * P.pitch))
    assert np.allclose(a, b)
    c = kernels(P, q, 0.26, registration=(P.feature, 0))
    assert np.allclose(np.roll(a.reshape(32, 32), 1, axis=1), c.reshape(32, 32))
    assert np.allclose(wrapped(np.array([3, -3]), P.pitch), [-0.2, 0.2])


def test_light_conservation_and_sky():
    light = Lighting()
    m = Mask(np.array([[0] * 1024, [1] * 1024], dtype=bool), np.array([[0, 1]]))
    for mu in [0.6, 1.0]:
        H = kernels(P, [0, 0], 0.266)
        t, L = readback(H, m, P, light, np.array([mu]))
        assert np.allclose(t, [[[0, 1]]])
        unit = (light.direct_lux * mu + light.diffuse_lux) * (
            P.fill * light.clear + (1 - P.fill) * light.black
        )
        expected = (
            unit * np.array([light.black, light.clear]) * light.transmit
            + light.reflect * light.viewer_lux
        ) / np.pi
        assert np.allclose(L[0, 0], expected)
    with pytest.raises(ValueError):
        Lighting(transmit=0.95, reflect=0.2)
    with pytest.raises(ValueError):
        kernels(P, [0, 0], -1)


def test_ambient_lowers_contrast(small):
    d = small
    q, mu = d.plate.mount.project(d.job.vectors)
    ratios = []
    for room in (1, 200, 3000):
        light = replace(d.job.light, viewer_lux=room)
        T, L = readback(d.H, d.mask, d.plate, light, mu)
        y = d.job.targets > 0
        ratios.append(L[y].mean() / L[~y].mean())
    assert ratios[0] > ratios[1] > ratios[2] > 1


def test_outside_field_not_silently_tiled(small):
    e = small.job.events[0]
    t = [e.utc, "2027-03-20T00:00:00+03:00", "2027-03-20T08:30+03:00"]
    _, status, T, L = simulate(small.job, small.plate, small.mask, e.site, t)
    assert status[0] == "modeled" and status[1] == "night"
    assert status[2] in ("outside", "grazing")
    assert np.isnan(T[2]).all()
    assert np.allclose(T[1], 0.0) and np.ptp(L[1]) == 0.0
