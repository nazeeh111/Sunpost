"""Conditional geometry, negative controls, solar-time and instrument checks."""

import json
import sys
from dataclasses import replace
from datetime import datetime, timezone
from math import cos, radians, sin
from pathlib import Path

import numpy as np
import pytest
from meridian_print import masks
from pypdf import PdfReader, PdfWriter

from sunpost import (
    annual_print,
    climate,
    daylight,
    fieldcard,
    meridian,
    shadows,
    slab,
    witness,
)
from sunpost.bundle import fingerprints
from sunpost.daily import simulate
from sunpost.project import json_text
from sunpost.solar import Site, instant, solar

ROOT = Path(__file__).resolve().parents[1]
PLATE = ROOT / "meridian/plate"
OBS = ROOT / "meridian/observatory"
AMMAN = Site("Amman", 31.95, 35.93, "Asia/Amman")
CAPE = Site("Cape Town", -33.9249, 18.4241, "Africa/Johannesburg")


@pytest.fixture(scope="module")
def plate():
    return annual_print.read(PLATE)


@pytest.fixture(scope="module")
def obs():
    return annual_print.read(OBS)


def test_closed_boxes_and_symmetric_projection(plate):
    cfg = plate.cfg
    rays = meridian.boxes(cfg, plate.step)
    assert len(rays) == 4230 and not rays.flags.writeable
    assert np.all(rays[:, 5] > 1e9 * sin(radians(20)))
    for angle in (-89321, -38000, -1, 0, 765, 71999, 89999, 90000):
        lo, hi = meridian._sin(angle)
        assert lo <= sin(radians(angle / 1000)) * 1e9 <= hi
    rng = np.random.default_rng(202701)
    for j, t in enumerate(cfg.minutes):
        a = rays[rays[:, 0] == j]
        for _ in range(20):
            p, d, h = np.radians(
                [rng.uniform(31.5, 37.5), rng.uniform(-23.5, 23.5), (t + rng.uniform(-5, 5)) / 4]
            )
            n = rng.uniform(1.480, 1.505)
            mu = cos(p) * cos(d) * cos(h) + sin(p) * sin(d)
            scale = rng.uniform(9920, 10080) / (n * n - 1 + mu * mu) ** 0.5
            x = scale * cos(d) * sin(h)
            y = scale * (sin(p) * cos(d) * cos(h) - cos(p) * sin(d))
            assert np.any((a[:, 1] <= x) & (a[:, 2] >= x) & (a[:, 3] <= y) & (a[:, 4] >= y))
            hit = slab.footprints(plate.cell, np.array([[x, y], [x, -y]]))
            np.testing.assert_allclose(hit, np.eye(10)[[j, j + 5]], atol=1e-11)
    assert not daylight.track_at(cfg, 31.4999)
    assert daylight.track_at(cfg, -37.5) == "south"


def test_proof_budgets_and_regeneration(plate):
    cell, info = meridian.optimize(plate.cfg)
    assert cell == plate.cell
    assert min(info["minimum_excess_nm"]) > 0
    assert all(v > 0 for v in info["nearest_foreign_ray_margin_um"])
    wave = meridian.spill_bound(plate.cfg, cell)
    assert wave["miss_ppb"] == 85598309

    def passes(level):
        return slab.contrast_budget(
            plate.cfg, cell, info, wave, replace(slab.SUNNY, diffuse_lux=2000, viewer_lux=level)
        )["passes"]

    assert passes(3.40) and not passes(3.41)
    for key in ("plate", "observatory"):
        path = ROOT / "meridian" / key
        job = ROOT / ("examples/meridian.json" if key == "plate" else "examples/observatory.json")
        check = annual_print.audit(path, job=job)
        assert check["pdf_match"] and check["input_match"] and check["recorded_checker"]
        assert not check["decisions"]["executed"]
        assert masks(path)["decoded_bits"] == check["printed"]


def test_reject_unsupported_extremes(plate):
    with pytest.raises(ValueError, match="low Sun"):
        meridian.boxes(replace(plate.cfg, latitude_mdeg=(50000, 50000)))
    with pytest.raises(ValueError):
        meridian.optimize(replace(plate.cfg, latitude_mdeg=(20000, 25000)))
    with pytest.raises(ValueError):
        meridian.certificate(plate.cfg, replace(plate.cell, half_um=(900, 350)))
    with pytest.raises(ValueError):
        meridian.Annual(minutes=(0, 10), hold_minutes=5)
    with pytest.raises(ValueError):
        meridian.Annual(shift_um=-1)
    with pytest.raises(ValueError):
        meridian.Annual(cone_mdeg=299)
    with pytest.raises(ValueError):
        meridian.Annual(isolated=True, index_ppm=(1000000, 1000000))


def test_rattle_controls_detect_constant_checker(plate, tmp_path):
    bad = tmp_path / "constant.py"
    bad.write_text(
        "import sys\nn=len(sys.stdin.buffer.read())//16\nsys.stdout.buffer.write((1).to_bytes(8,'little')*n)\n"
    )
    with pytest.raises(ValueError, match="Rattle output"):
        annual_print.replay(plate, plate.frames, [sys.executable, str(bad)])
    record = annual_print.replay(plate, plate.frames)
    assert record["negative_controls"] == 6 and record["records"] == 27191
    assert "output_sha256" not in record and not record["executed"]


def test_refuse_rescaled_pages_after_refingerprinting(plate, tmp_path):
    d = tmp_path / "film"
    annual_print.save(plate, d)
    src = d / "film-pair.pdf"
    pdf = PdfReader(src)
    writer = PdfWriter()
    for p in pdf.pages:
        writer.add_page(p)
        writer.pages[-1].scale_by(0.99)
    writer.write(src)
    (d / "sha256.json").write_text(json_text(fingerprints(d)))
    with pytest.raises(ValueError, match="PDF"):
        annual_print.audit(d)
    with pytest.raises((ValueError, AssertionError)):
        masks(d)


def test_sky_energy(plate):
    a, t = slab.sky(plate.cfg, plate.cell)
    assert 0 < a.sum() < t < 1
    np.testing.assert_allclose(a[:5], a[5:])
    light = replace(slab.SUNNY, direct_lux=0)
    levels = slab.screen(plate.cfg, plate.cell, plate.frames, np.eye(10), np.ones(10), light=light)
    assert np.ptp(levels, axis=0).max() == 0


def test_signed_noon_and_capacity():
    assert daylight.latitude_limit(0)["site_limit"] == 2
    assert daylight.latitude_limit(-2)["minimum_spacing_strict_deg"] == pytest.approx(
        53.32, abs=0.002
    )
    assert daylight.collision(31.95, -33.92) is None
    for h in (-120, 0, 120):
        witness = daylight.collision(31.95, 37.23, h)
        for phi, decl in zip([31.95, 37.23], witness["declinations_deg"]):
            p, d, q = np.radians([phi, decl, h / 4])
            v = [
                -cos(d) * sin(q),
                cos(p) * sin(d) - sin(p) * cos(d) * cos(q),
                cos(p) * cos(d) * cos(q) + sin(p) * sin(d),
            ]
            np.testing.assert_allclose(v, witness["common_enu"], atol=5e-15)


def test_solar_dates_offsets_and_leap(plate):
    sites = [
        Site("Line", 1.87, -157.4278, "Pacific/Kiritimati"),
        Site("Spring", 34.05, -118.2, "America/Los_Angeles"),
    ]
    assert daylight.transit(sites[0], "2028-02-29").date().isoformat() == "2028-02-28"
    with pytest.raises(ValueError, match="no unique solar noon"):
        daylight.transit(Site("Apia", -13.8, -171.7, "Pacific/Apia"), "2011-12-30")
    rows = daylight.timetable(plate.cfg, sites[1], "2027-03-13", 3)
    assert len(rows) == 15
    assert rows[0]["start_local"].endswith("-08:00") and rows[-1]["start_local"].endswith("-07:00")
    for r in rows:
        t = r["solar_minute"] - 720
        a, b = [daylight.minute(instant(r[k]), sites[1].lon) for k in ("start_utc", "end_utc")]
        assert t - 5 <= a < t - 4.97 and t + 4.97 < b <= t + 5
    created = datetime(2026, 12, 1, tzinfo=timezone.utc)
    events = daylight.calendar_text(rows, created)
    assert events.count("BEGIN:VEVENT\r\n") == 15
    assert "ATTENDEE" not in events and "VALARM" not in events
    one = daylight.windows(replace(plate.cfg, hold_minutes=0), AMMAN, "2027-06-21")
    with pytest.raises(ValueError, match="positive hold"):
        daylight.calendar_text(one, created)


def test_field_cards(plate, tmp_path):
    for name, s in [
        ("amman", AMMAN),
        ("cape", CAPE),
        ("other", Site("Tokyo Bay", 43, 141, "Asia/Tokyo")),
    ]:
        folder = tmp_path / name
        result = fieldcard.kit(
            plate.cfg, s, "2027-03-20", 2, folder, created="2026-12-01T00:00:00Z"
        )
        assert result["appointments"] == (0 if name == "other" else 10)
        assert (folder / "solar.ics").exists() == (name != "other")
        assert len(PdfReader(folder / "field.pdf").pages) == 2


def test_survey_geometry_and_aim():
    obs = json.loads((ROOT / "examples/shadows.json").read_bytes())
    v = shadows.survey(**obs)
    assert v["valid_orientation"] and v["north_clockwise_from_top_deg"] == pytest.approx(
        28.24772, abs=0.0001
    )
    assert v["latitude_interval_deg"][0] < -34 < v["latitude_interval_deg"][1]
    for mark, want in zip(v["solar_minutes"], range(540, 901, 60)):
        assert abs(mark - want) < 2
    stamp = "2027-03-20T12:00:00+03:00"
    x, y = shadows.shadow(solar(AMMAN, stamp).vector, north_deg=37)
    assert shadows.aim(AMMAN, stamp, x, y)["north_clockwise_from_top_deg"] == pytest.approx(37)
    with pytest.raises(ValueError):
        shadows.survey(points=[[1, 1], [1, 1], [2, 2]])
    with pytest.raises(ValueError):
        shadows.aim(AMMAN, stamp, 0, 0)


def test_witness_fault_and_holdout(obs):
    movie = obs.frames[:, :-1]
    assert witness.has_strip(obs)
    code = witness.STRIP
    assert code.shape == (10, 18)
    pairs = np.count_nonzero(code[:, None] != code[None, :], axis=2)
    assert np.array_equal(pairs, 8 * (1 - np.eye(10)))
    assert np.all(code[:, 1:-1].sum(1) == 8)
    rng = np.random.default_rng(3419)
    for k in range(10):
        weights = np.ones(10) * 0.004
        weights[k] = 0.5
        values = 0.08 + weights @ code
        picture = 0.08 + np.einsum("i,ijk->jk", weights, movie)
        for j in (0, 7, 17):
            y = values + rng.uniform(-0.002, 0.002, len(values))
            y[j] = 0.86
            result = witness.decode(y, 0.002, movie, observed=picture)
            assert result["slot"] == k + 1
            assert np.all(result["gain_min"] <= weights) and np.all(weights <= result["gain_max"])
        vals = values.copy()
        vals[1:4] = 1 - vals[1:4]
        assert witness.decode(vals, 0.002, movie)["nearest_binary_slot"] == k + 1
    assert witness.decode(np.ones(18), 0.01, movie)["slot"] is None
    wrong = picture.copy()
    wrong[0, 0] += 1
    assert witness.decode(values, 0.001, movie, observed=wrong)["status"] == "spatial mismatch"
    assert simulate(obs, AMMAN, "2027-06-21T12:38:00+03:00")["reference"]["slot"] == 3


@pytest.mark.parametrize(
    "name,expected",
    [
        ("intact", "separated"),
        ("one_bad_cell", "separated"),
        ("held_out_mismatch", "spatial mismatch"),
        ("no_sun", "unresolved"),
        ("clipped", "clipping risk"),
    ],
)
def test_rectified_measurements(obs, name, expected):
    result = witness.read_image(
        obs,
        ROOT / "meridian/readback" / (name + ".png"),
        0.02,
        [[44, 40], [951, 67], [908, 665], [69, 610]],
    )
    assert result["status"] == expected
    assert result["slot"] == (3 if expected == "separated" else None)


def test_weather_data_checks(tmp_path):
    path = tmp_path / "climate.epw"
    header = (
        "LOCATION,Test,City,Country,none,none,31.95,35.93,3,45\n" + "\n" * 6 + "DATA PERIODS,1,1\n"
    )
    row = "2027,1,1,1,60," + "0," * 12
    for body, error in [
        (row + "-1,0\n", "Negative lux"),
        ((row + "1000,200\n") * 2, "Repeated"),
        (row + "999999,999999\n", "8760"),
    ]:
        path.write_text(header + body)
        with pytest.raises(ValueError, match=error):
            climate.load_epw(path)
