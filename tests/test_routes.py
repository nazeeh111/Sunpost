"""Checks spanning input movies, exact time search, aperture address mapping and files."""

import json
import shutil
import zipfile
from dataclasses import replace
from itertools import product
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from route_study import decode as read_pdf

from sunpost import (
    appointments,
    envelope,
    fins,
    placement,
    route,
    route_print,
    route_scan,
)
from sunpost.bundle import fingerprints
from sunpost.cli import main
from sunpost.project import json_text
from sunpost.solar import Site, solar

ROOT = Path(__file__).resolve().parents[1]
ROUTES = ROOT / "routes"
EX = ROOT / "examples"


def track(lat, word="01", **updates):
    base = dict(name="Visitor", lat=lat, start="12:00", frames=[word])
    return {**base, **updates}


def request(*tracks, **params):
    return appointments.normalize(dict(size=[2, 1], tracks=list(tracks), **params))


@pytest.mark.parametrize("name", ["daylight", "solstice", "voyage", "crossing"])
def test_delivered_inputs_and_pdf(name):
    folder = ROUTES / name
    d = route_scan.read(folder)
    info = json.loads((folder / "report.json").read_bytes())
    assert d.job == appointments.load(EX / (name + ".json"))
    assert json.loads(json_text(d.layout())) == json.loads((folder / "layout.json").read_bytes())
    bits = route_print.replay(d, (folder / "code.svg").read_bytes())
    receipt = json.loads((folder / "decisions.json").read_bytes())
    assert receipt["executed"] and not bits["executed"] and bits["negative_controls"] == 6
    assert receipt["input_sha256"] == bits["input_sha256"]
    assert receipt["output_sha256"] == bits["expected_sha256"]
    assert read_pdf(folder)[3]["decoded_bits"] == bits["printed_bits"]
    assert min(row["solar_minute"] for row in info["schedule"]) >= 600
    model = route_scan.pattern(d.p, d.job["size"], d.cells)
    stop = fins.certificate(d)
    vv = [
        solar(appointments.site_at(d.job["tracks"][f.track]), o.utc)
        for f, o in zip(d.frames, d.choices)
    ]
    hit, flux = model.direct([v.vector for v in vv], [v.radius for v in vv], stop=stop)
    np.testing.assert_allclose(hit.sum(1), 1, atol=1e-11)
    for row, f in zip(hit, d.frames):
        np.testing.assert_allclose(row @ model.words, np.array(list(f.word), int), atol=1e-10)
    assert np.all(flux > 0)
    bodies = json.loads((ROOT / "src/sunpost/routes.json").read_bytes())
    assert bodies[name] == d.job


def test_special_cases():
    j = request(track(31.95, "01"), track(37.23, "10"), step=5)
    report, d, proposal = route.plan(j)
    assert d is None and proposal is not None
    assert report["irreducible_slots"] == [1, 2]
    assert len(report["deletions"]) == 2
    assert (
        report["code"] == "common ray"
        and report["annual_equal_directions"][0]["contradicts_current_art"]
    )
    ideal = report["annual_uniform_disk_lower_bound"]
    assert ideal["continuous_strict_min"] == 3.5 and ideal["grid_min"] == 5
    fixed, film, _ = route.plan(proposal)
    assert fixed["status"] == "retimed" and film is not None
    assert fixed["solution"]["max_move_min"] >= ideal["grid_min"]
    assert j["tracks"][0]["move"] == 0


def test_equal_images_legal_only_when_explicitly_linked():
    both = [track(0, "10"), track(0, "10")]
    blocked, _, _ = route.plan(request(*both), suggest=False)
    assert blocked["status"] == "blocked"
    result, film, _ = route.plan(request(*both, share=True))
    assert result["status"] == "as requested"
    assert film.masks[0] == film.masks[1]
    assert not result["annual_equal_directions"]


def test_print_place_resolution_and_day_errors(tmp_path):
    j = request(track(0), max_mm=[32, 32])
    data, _, proposal = route.plan(j)
    assert data["code"] == "sheet" and proposal is not None
    p = tmp_path / "polar.json"
    p.write_text(json_text(request(track(85, date="2028-12-21"))))
    dest = tmp_path / "no-light"
    assert main(["plan", str(p), "-o", str(dest), "--no-suggestions"]) == 3
    assert set(z.name for z in dest.iterdir()) == {"request.json", "report.json", "sha256.json"}
    assert route.verify(dest)["status"] == "blocked"
    assert main(["plan", str(p), "-o", str(dest)]) == 2
    dim = request(track(34), light=[0, 20, 10, 3])
    assert route.plan(dim, suggest=False)[0]["code"] == "light"
    for light in (["0", 0, 0, 3], [0, 0, 0, 1], [-1, 0, 0, 3]):
        with pytest.raises(ValueError):
            request(track(12), light=light)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(guard=["11:00", "13:15"], fins=True),
        dict(guard=["11:00", "09:00"]),
        dict(season=1),
        dict(hold=0),
        dict(step=0),
        dict(move=250, step=1),
        dict(stock_mm=[16, 16]),
        dict(family="unknown"),
        dict(share=1),
        dict(fins=True),
    ],
)
def test_invalid_limits(kwargs):
    with pytest.raises(ValueError):
        request(track(0), **kwargs)


def test_annual_exclusion_failure_and_unsafe_latitude():
    two = request(track(35.1, "01"), track(34.9, "10"), move=15, guard=["11:00", "13:00"])
    info, d, _ = route.plan(two, suggest=False)
    assert not d and info["code"] == "common ray"
    with pytest.raises(ValueError, match="45"):
        request(track(47), fins=True, guard=["11:00", "13:00"])


def test_civil_time_date_line_and_clock_gap():
    j = request(
        track(
            1.8721,
            lon=-157.4278,
            zone="Pacific/Kiritimati",
            date="2028-02-29",
            clock="local",
            start="13:20",
        )
    )
    p = route.plan(j, suggest=False)[0]["schedule"][0]
    assert p["center_local"].startswith("2028-02-29T13:20:00+14")
    assert p["center_utc"].startswith("2028-02-28")
    for day, t in [("2027-03-14", "02:30"), ("2027-11-07", "01:30")]:
        v = request(
            track(40.74, lon=-73.99, zone="America/New_York", date=day, clock="local", start=t)
        )
        assert not appointments.appointments(v)[0].options
    with pytest.raises(ValueError):
        request(track(25, date="2027-01-01", clock="local"))
    with pytest.raises(ValueError):
        request(track(0, start="24:00"))


def test_binary_movie_import_dither_and_bounds(tmp_path):
    src = tmp_path / "job.json"
    img = Image.new("RGB", (2, 1))
    img.putpixel((0, 0), (255, 255, 255))
    img.save(tmp_path / "asset.png")
    src.write_text(
        json_text(dict(size=[2, 1], tracks=[track(20, frames=["asset.png"])], mode="dither"))
    )
    assert appointments.load(src)["tracks"][0]["frames"] == ["10"]
    for value in ("/invalid.jpg", "../asset.png", "00X", "0", []):
        src.write_text(json_text(dict(size=[2, 1], tracks=[track(20, frames=value)])))
        with pytest.raises(ValueError):
            appointments.load(src)


def test_spherical_cone_support_all_profiles():
    rng = np.random.default_rng(120514)
    for p in (*envelope.catalogue(), *envelope.periodic()):
        assert p.isolation > 200 and p.miss <= 10**8
        assert p.threshold(None) == p.floor
        assert p.threshold((0, 0, 0, 3)) > 10**6
        for lit in (envelope.LIGHTS["hood"], envelope.LIGHTS["outdoor"]):
            threshold = p.threshold(lit)
            if threshold <= 10**6:
                assert p.headroom(lit, threshold) >= 0
            if threshold > p.floor:
                assert p.headroom(lit, threshold - 1) < 0
        lat = int(rng.integers(-480, 480))
        dec = int(rng.integers(-430, 430))
        t = int(rng.integers(-400, 400))
        rays = envelope.rays((lat, lat + 2), (dec, dec + 8), (t, t + 18))
        if not rays.boxes:
            continue
        mask, _ = envelope.coverage(p, rays)
        for n in (1.480, 1.505):
            phi, delta, angle = np.radians([lat / 20, dec / 20, (t + 18) / 20])
            ca, sa = np.cos(angle), np.sin(angle)
            cp, sp = np.cos(phi), np.sin(phi)
            cd, sd = np.cos(delta), np.sin(delta)
            u, v, w = cd * sa, sp * cd * ca - cp * sd, cp * cd * ca + sp * sd
            for axis, sign in product(range(2), (-1, 1)):
                a = np.array([u, v, w])
                b = np.eye(3)[axis] - a[axis] * a
                b /= np.linalg.norm(b)
                q = a * np.cos(np.radians(0.72)) + sign * b * np.sin(np.radians(0.72))
                assert q[2] * 1e6 >= rays.cosine
                z = (p.z + sign * 80) / np.sqrt(n * n - 1 + q[2] * q[2])
                xy = z * q[:2] + [0, p.phase] + np.array([p.half + 79, p.hy + 79]) * sign
                x, y = ((np.floor(xy / 200).astype(int) + p.side // 2) % p.side).tolist()
                assert mask >> (y * p.side + x) & 1


def test_folded_seam_and_stop_calibration():
    d = route_scan.read(ROUTES / "daylight")
    assert d.p.origin == (0, 1800)
    assert d.season == 15
    n = d.p.side
    assert envelope.readout(d.p, (1 << (n * n)) - 1) is None
    for word in d.masks:
        a = np.array(list(f"{word:0{n * n}b}"), np.uint8).reshape(n, n)
        assert not a[[0, -1], :].any() and not a[:, [0, -1]].any()
    control = fins.certificate(d)
    assert control["height_um"] == 35400
    assert (control["min_side_excess_um"], control["cutoff_excess_um"]) == (89, 95)
    assert min(fins.margins(d.p, d.choices[0], 1000000)) < 0
    for name, raw in fins.templates(d).items():
        assert (ROUTES / "daylight" / name).read_bytes() == raw
    frames = appointments.appointments(d.job, d.season + 1)
    assert not placement.choose(d.job, frames, diagnose=False).profile
    assert len((ROUTES / "daylight" / "schedule.csv").read_text().splitlines()) == 187


def test_energy_scan_and_foreign_control():
    day = route_scan.read(ROUTES / "daylight")
    model = route_scan.pattern(day.p, day.job["size"], day.cells)
    beam = solar(appointments.site_at(day.job["tracks"][0]), day.choices[1].utc)
    hit, energy = model.direct([beam.vector], beam.radius)
    assert hit.sum() == pytest.approx(1)
    sky = model.sky(1)
    assert 0.90 < sky.sum() < 0.94
    original = model.square(0.0, 0.0)
    np.testing.assert_allclose(original, model.square(day.p.pitch, -day.p.pitch), atol=1e-10)
    assert energy[0] > 0
    light = Site("Amman", 31.95, 35.93, "Asia/Amman")
    report, _, _ = route_scan.scan(day, light, "2027-06-06", step=3)
    assert report["shown_samples"] == 3 and not report["foreign_samples"]
    p = route_scan.read(ROUTES / "crossing")
    report, _, _ = route_scan.scan(p, light, "2027-03-20", step=5)
    assert report["foreign_samples"] > 12
    assert report["extra_samples"] > report["shown_samples"]
    polar = Site("Arctic", 89, 0)
    h, rows, _ = route_scan.scan(day, polar, "2027-12-21", step=5)
    assert not rows and h["daylight_samples"] == 0


def test_replay_refuses_geometry_edits_even_after_refingerprinting(tmp_path):
    base = ROUTES / "voyage"
    d = tmp_path / "bad"
    shutil.copytree(base, d)
    src = d / "code.svg"
    src.write_bytes(src.read_bytes().replace(b"fff", b"000", 1))
    (d / "sha256.json").write_text(json_text(fingerprints(d)))
    with pytest.raises(ValueError, match="code.svg"):
        route.verify(d)
    with pytest.raises(ValueError):
        route_scan.read(d)


def test_portable_archive_never_extracts_untrusted_files(tmp_path):
    p = tmp_path / "kit.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("../danger", "test")
    with pytest.raises(ValueError):
        route.from_kit(p)
    assert not (tmp_path.parent / "danger").exists()


def brute(job, frames, p):
    # Independent direct enumeration with no arc consistency, branching
    # heuristic, costs or pair tables shared with the production solver.
    options = [
        [
            (v, envelope.coverage(p, v.bundle)[0])
            for v in f.options
            if v.bundle.cosine >= p.threshold(placement.illumination(job))
        ]
        for f in frames
    ]
    best = None
    for group in product(*options):
        ok = True
        for i, (v, m) in enumerate(group):
            for j, (u, b) in enumerate(group[:i]):
                if m & b and not (job["share"] and frames[i].word == frames[j].word):
                    ok = False
                if frames[i].track == frames[j].track:
                    if v.at - u.at <= 2 * job["hold"] or (frames[i].rigid and v.shift != u.shift):
                        ok = False
        if ok:
            cost = [abs(v.shift) for v, m in group]
            key = max(cost), sum(cost), p.priority
            best = key if best is None or key < best else best
    return best


def test_search_matches_exhaustive_small_domains():
    rng = np.random.default_rng(27314)
    success = blocked = changed = 0
    for case in range(20):
        base = float(rng.uniform(-36, 38))
        step = int(rng.choice([10, 20, 30]))
        a = track(
            base,
            date="2028-03-15",
            start="11:30",
            every=int(rng.integers(35, 100)),
            frames=["01", "10"],
            rigid=bool(case % 2),
        )
        b = track(
            base + float(rng.uniform(-8, 8)),
            "11",
            date="2028-03-15",
            start=appointments.clock(int(rng.integers(678, 722))),
        )
        j = request(a, b, step=step, move=step, stock_mm=[6], hold=2)
        frames = appointments.appointments(j)
        costs = [brute(j, frames, p) for p in placement.available(j)]
        optimal = min((c for c in costs if c is not None), default=())
        answer = placement.choose(j, frames)
        assert answer.objective == optimal
        if optimal:
            success += 1
            changed += int(optimal[0] > 0)
        else:
            blocked += 1
    assert success and blocked and changed


def test_true_polar_day_and_trig_extrema():
    j = request(
        track(89.5, start="05:50", date="2027-06-21"), step=5, hold=2, light="optics", move=15
    )
    report, film, _ = route.plan(j)
    assert report["status"] == "as requested" and film.choices[0].at == 350
    assert film.choices[0].bundle.cosine > 380000
    for k in (-3605, -3598, -2232, -1809, -1800, 1799, 1800, 2189, 3596, 3617):
        a, b = envelope.trig(k, k + 20)
        ts = np.radians(np.linspace(k / 20, k / 20 + 1, 41))
        for limits, values in zip((a, b), (np.sin(ts), np.cos(ts))):
            assert values.min() * 1e6 >= limits[0] - 1e-8 and values.max() * 1e6 <= limits[1] + 1e-8
    j = request(track(-89.5, start="22:10", date="2027-12-21"), light="optics")
    assert route.plan(j)[0]["status"] == "as requested"


def test_skipped_transit_limits_but_does_not_destroy_contiguous_run():
    from sunpost.season_scan import find

    t = track(-13.83, lon=-171.75, zone="Pacific/Apia", date="2011-12-28")
    j = request(t, extend=4)
    summary, d, _ = route.plan(j)
    assert summary["solution"]["season_radius_days"] == 1
    assert "2011-12-30" in summary["calendar_limits"][0]
    data, entries = find(d, appointments.site_at(j["tracks"][0]), 2011)
    assert data["unavailable_dates"] == ["2011-12-30"]
    assert "2011-12-28" in [v["date"] for v in entries]
    assert "2011-12-30" not in [v["date"] for v in entries]
    with pytest.raises(ValueError, match="2011-12-30"):
        route.plan(request(t, season=2))
    for stamp in ("1902-01-02", "2098-12-30"):
        data = route.plan(request(track(0, date=stamp), extend=4))[0]
        assert data["solution"]["season_radius_days"] == 1 and data["calendar_limits"]


def test_single_guard_diagnoses_light_before_season():
    spec = request(
        track(0, date="2027-06-21"), guard=["11:00", "13:00"], season=1, light=[0, 20, 10, 3]
    )
    report, film, option = route.plan(spec)
    assert not film and report["code"] == "light"
    assert report["alternatives"][0]["status"] == "fits" and option["light"] == "hood"
    assert spec["light"] == [0, 20, 10, 3]


def test_edge_wrap_and_booth_contract():
    from xml.etree import ElementTree as ET

    d = route_scan.read(ROUTES / "daylight")
    for name, z in zip(["north-south", "east-west"], d.dimensions_nm):
        file = ROUTES / "daylight" / f"wrap-{name}.svg"
        svg = ET.fromstring(file.read_bytes())
        assert int(svg[0].attrib["width"]) == z // 1000 + 10000
        assert int(svg[0].attrib["height"]) == d.p.z + 10000
        assert svg[0].attrib["fill"] == "#000"
    text = route_print.instructions(d)
    assert (
        "all four slab edges" in text
        and "85000 lux" in text
        and "6000 lux" in text
        and "5 lux" in text
    )
    assert "Optics only" in route_print.instructions(replace(d, job=dict(d.job, light="optics")))
    # Direct side entry for this unwrapped control refracts through the WEST
    # vertical face. Tangential direction covectors are unchanged.
    h, phi, dec = np.radians([60, 31.95, 23.4])
    mu = np.cos(phi) * np.cos(dec) * np.cos(h) + np.sin(phi) * np.sin(dec)
    u = np.cos(dec) * np.sin(h)
    travel = 40 * np.sqrt(1.480**2 - 1 + u * u) / mu
    assert travel == pytest.approx(90.06, abs=0.03)
    assert 0 < 47.2 / travel < 59.6 / travel < 1
