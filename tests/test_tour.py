"""Clock wrapping, spectral perturbations and all-word geographic bounds."""

import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest

from sunpost.bundle import read
from sunpost.solar import instant
from sunpost.tour import equatorial, itinerary, transport, wrap

ROOT = Path(__file__).resolve().parents[1]
CENTER = instant("2027-06-21T13:01Z")


def test_longitude_seam_and_apparent_midpoint():
    for lon in [-180.0, -174.42, -21.9426, -9.1393, -17.4677, 0.0, 119.252, 179.44, 180.0]:
        for angle in [-180, 180, -179.99999, 179.99999, 0.0, 23.6]:
            target = (lon + angle + 180) % 360 - 180
            delta = transport(CENTER, lon, target)
            moved = CENTER + timedelta(seconds=delta)
            assert (
                abs(wrap(equatorial(moved)[0] - equatorial(CENTER)[0] + np.radians(target - lon)))
                < 1e-9
            )
            if abs(angle) == 180:
                assert 43200 < delta < 43216
            elif angle == 0.0:
                assert abs(delta) < 0.000002
            else:
                assert delta * angle < 0
        plus = transport(CENTER, lon, lon, 1)
        minus = transport(CENTER, lon, lon, -1)
        assert 86400 < plus < 86460 and -86460 < minus < -86400


def test_track_unmoved_day_change_and_bad_arguments():
    d = read(ROOT / "editions/postcard")
    e = d.job.events[0]
    report = itinerary(d, 1, e.site.lon, zone=e.site.zone)
    assert report["centers"]["meets"] and not report["centers"]["wrong_pixels"]
    assert report["schedule"][0]["local"] == e.local
    assert report["schedule"][0]["utc"] == e.utc
    assert len(report["schedule"]) == 3
    later = itinerary(d, 1, e.site.lon, days=91)
    assert not later["centers"]["meets"]
    for args in [(7, 0), (0, 155), (1, 367)]:
        with pytest.raises(ValueError):
            itinerary(d, *args)
    with pytest.raises(ValueError):
        itinerary(d, 1, 0, offset=np.nan)


def test_tour_cli_writes_one_schedule(tmp_path):
    from sunpost.cli import main

    out = tmp_path / "timing.json"
    command = [
        "tour",
        str(ROOT / "editions/postcard"),
        "--track",
        "1",
        "--longitude",
        "140",
        "--zone",
        "Asia/Tokyo",
        "--out",
        str(out),
    ]
    assert main(command) == 0
    raw = out.read_bytes()
    j = json.loads(raw)
    assert j["centers"]["wrong_pixels"] == 0
    assert j["schedule"][0]["local"].endswith("+09:00")
    assert main(command) == 2 and out.read_bytes() == raw


def test_linear_season_bounds_at_antimeridian():
    from latitude import rotation, window

    rates = rotation()
    bounds = window(CENTER, 2160.0, rates, 0, 1.0)
    base = equatorial(CENTER)
    assert rates["min_rate"] < 2 * np.pi / 86400 < rates["max_rate"]
    for dt in [-43200, 12000, 43200]:
        k = CENTER + timedelta(seconds=dt)
        for offset in [-2160, 2160]:
            x, y = (
                equatorial(CENTER + timedelta(seconds=offset)),
                equatorial(k + timedelta(seconds=offset + 1)),
            )
            A = equatorial(k)
            assert abs(wrap((y[0] - A[0]) - (x[0] - base[0]))) < bounds["deviation_hour"]
            assert abs(x[1] - y[1]) < bounds["deviation_dec"]
            assert abs(x[2] - y[2]) < bounds["deviation_radius"]


def test_continuous_registration_and_spectral_change():
    from fade_bound import grid, limits, lower_curves
    from registration import full_cutoff

    from sunpost.optics import Plate, kernels
    from sunpost.solar import Mount

    p = Plate(0.71, 8, 9, 0.053, Mount(180, 60), (0.01, -0.085))
    b = dict(q_max=0.1, speed=0.00007, r_min=0.0045, r_max=0.0048)
    rng = np.random.default_rng(472)
    partition = rng.integers(0, 4, 64)
    groups = [partition == 1, partition == 2]
    t = np.arange(5) * 4.0
    q = np.column_stack([0.01 + t * 6.0e-5, 0.08 + t * 2.0e-5])
    r = 0.0047 + t * 7.0e-11
    mesh = grid(p)
    z, _ = lower_curves(p, groups, mesh, 4.0, q, r, b, 100000, box_mm=0.003)
    x, y, f, v, u, tile = mesh
    # An additional angular and solar-size change after matching phase.
    dq = np.array([0.00013, -0.0001])
    dr = 0.00000012
    rate = limits(
        p, x, y, f, b["q_max"], np.linalg.norm(dq), b["r_min"], b["r_max"], radius_rate=dr
    )[1]
    times = rng.uniform(0, 16, 53)
    path = np.column_stack([0.01 + times * 6.0e-5, 0.08 + times * 2.0e-5])
    sizes = 0.0047 + times * 7.0e-11
    offsets = rng.uniform(-0.003, 0.003, (len(times), 2))
    actual = kernels(
        p,
        path + dq,
        np.degrees(sizes + dr),
        registration=offsets - p.gap * dq,
        oversample=full_cutoff(p),
    )
    for k, mask in enumerate(groups + [groups[0] | groups[1]]):
        cost = np.sum(abs(np.fft.ifft2(mask.reshape(8, 8))[v, u] * tile) * rate)
        assert 0.0 < cost < 0.005
        lo = np.interp(times, t, z[:, k]) - cost
        assert (actual[:, mask].sum(1) >= lo).all()
