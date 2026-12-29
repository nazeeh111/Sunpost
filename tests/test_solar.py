import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from sunpost.solar import Mount, Site, direction, instant, separation, solar


def test_colorado_reference():
    """NREL SPA example, 2003-10-17, atmospheric correction included."""
    site = Site("SPA", 39.742476, -105.1786, pressure=820, temperature=11)
    actual = solar(site, "2003-10-17T12:30:30-07:00", 67)
    assert separation(actual.vector, direction(194.340241, 39.888378)) < 0.005
    assert actual.geometric_el < actual.el


def test_independent_pvlib_positions():
    samples = json.loads((Path(__file__).parents[1] / "studies/solar.json").read_text())[
        "demo_reference"
    ]
    assert len(samples) >= 36
    for row in samples:
        v = solar(Site("s", row["lat"], row["lon"]), row["utc"]).vector
        assert separation(v, direction(row["ref_az"], row["ref_el"])) < 0.007


def test_zones():
    assert instant("2027-06-21T13:25:00", "Europe/Lisbon") == instant("2027-06-21T12:25:00Z")
    assert instant("2027-06-21T13:25:00+01:00", "UTC") == instant("2027-06-21T12:25Z")
    with pytest.raises(ValueError, match="IANA"):
        instant(datetime.now().replace(tzinfo=None))
    for stamp in ("2027-03-14T02:15", "2027-11-07T01:15"):
        with pytest.raises(ValueError, match="ambiguous"):
            instant(stamp, "America/New_York")
    assert instant("2027-11-07T01:15-05:00") != instant("2027-11-07T01:15-04:00")


def test_seasonal_size_and_daylight():
    site = Site("Prime", 0.0, 0.0)
    a = solar(site, "2027-01-03T12:00Z")
    b = solar(site, "2027-07-04T12:00Z")
    assert 0.261 < b.radius < a.radius < 0.272
    assert solar(site, "2027-03-20T00:00Z").el < 0
    assert solar(Site("polar", 90, 0), "2027-06-21T00:00Z").el > 23
    with pytest.raises(ValueError):
        solar(site, "2101-01-01T12:00Z")


@pytest.mark.parametrize("az,el,roll", [(0, 0, 0), (180, 90, 12), (321, 49, -70), (0, 89, 30)])
def test_basis(az, el, roll):
    mount = Mount(az, el, roll)
    B = mount.basis()
    assert np.allclose(B @ B.T, np.eye(3))
    assert np.linalg.det(B) == pytest.approx(1.0)
    q, mu = mount.project(B[2])
    assert abs(q).max() < 1e-12 and mu == pytest.approx(1)
    with pytest.raises(ValueError, match="behind"):
        mount.project(-B[2])
    # A source on the observer's right must send rays toward screen left.
    q, _ = mount.project(B[2] + 0.01 * B[0])
    assert np.allclose(q, [-0.01, 0])


def test_equinox_projection_from_earth_frame():
    for phi in (31.95, 37.23, -20):
        for h in (-15, 0, 15):
            a, p = np.deg2rad([h, phi])
            v = np.array([-np.sin(a), -np.sin(p) * np.cos(a), np.cos(p) * np.cos(a)])
            # For a horizontal sheet viewed from below, screen right is west.
            mount = Mount(180, 90)
            q, _ = mount.project(v)
            assert np.allclose(q, [-np.tan(a) / np.cos(p), -np.tan(p)])
