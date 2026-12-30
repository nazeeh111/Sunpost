"""Independent enumeration and adversarial controls on the calendar optimizer."""

from pathlib import Path

import pytest

from sunpost import appointments, calendar_fit, placement, route, route_scan

ROOT = Path(__file__).resolve().parents[1]


def test_all_hereditary_families():
    # Enumerate every down-closed family for n<=6 using every monotone sequence
    # of last admissible endpoints. -1 marks an infeasible day.
    from itertools import combinations_with_replacement

    checked = 0
    for n in range(1, 7):
        for last in combinations_with_replacement(range(-1, n), n):
            if any(k < i - 1 for i, k in enumerate(last)):
                continue

            def feasible(a, b):
                return 0 if b <= last[a] else None

            length, chosen, cover, _ = calendar_fit.longest(n, feasible)
            accepted = [
                (b - a + 1, -a) for a in range(n) for b in range(a, n) if feasible(a, b) is not None
            ]
            expected, start = max(accepted, default=(0, 0))
            assert length == expected
            assert chosen == ((-start, 0) if length else None)
            assert [k for i, j in cover for k in range(i, j + 1)] == list(range(n - length))
            assert all(j <= i + length and feasible(j, i + length) is None for i, j in cover)
            checked += 1
    assert checked > 600


def test_independent_daylight_subrange():
    # Keep an optically nontrivial range that is small enough for a complete
    # check of every interval, including feasible and infeasible runs.
    base = appointments.load(ROOT / "examples/daylight.json")
    base["stock_mm"] = [40]
    # A recompiled shorter interval may fit earlier than the longest
    # full-year result. Do not infer its start from the frozen plate.
    all_seven, _ = calendar_fit.search(base, 2027, "2027-06-03", "2027-06-09")
    assert all_seven["longest_days"] == 7
    r, d = calendar_fit.search(base, 2027, "2027-05-16", "2027-05-22")
    assert r["longest_days"] == 3 and r["start"] == "2027-05-20"
    all_days = calendar_fit.dates(2027, r["first"], r["last"])
    ok = []
    for left, first in enumerate(all_days):
        for length in range(1, len(all_days) - left + 1):
            fixed = calendar_fit.fixed(base, first, length)
            answer = placement.choose(fixed, appointments.appointments(fixed), diagnose=False)
            if answer.profile:
                ok.append((length, -left, -answer.profile.priority))
    assert max(ok) == (r["longest_days"], -all_days.index(r["start"]), -r["profile"])
    assert calendar_fit.verify_cover(base, r)
    r["exclusions"] = r["exclusions"][1:]
    with pytest.raises(ValueError):
        calendar_fit.verify_cover(base, r)
    assert d["run_days"] == 3 and all(t["move"] == 0 for t in d["tracks"])


def test_even_duration_replay_and_calendar_edges(tmp_path):
    base = appointments.normalize(
        dict(
            size=[2, 1],
            hold=3,
            tracks=[
                dict(
                    name="Pacific",
                    lat=1.9,
                    lon=-157.4,
                    zone="Pacific/Kiritimati",
                    frames=["10"],
                    start="12:00",
                )
            ],
        )
    )
    info, job = calendar_fit.search(base, 2028, "2028-02-28", "2028-03-02")
    assert info["longest_days"] == 4 and info["start"] == "2028-02-28"
    assert info["exclusions"] == [] and calendar_fit.verify_cover(base, info)
    subset = tmp_path / "film"
    assert route.save(job, subset)["solution"]["dated_run_days"] == 4
    assert "2028-02-29" in (subset / "schedule.csv").read_text()
    assert (subset / "screenings.ics").read_text().count("BEGIN:VEVENT") == 4
    assert route.verify(subset)["finite_replay"]
    film = route_scan.read(subset)
    site = appointments.site_at(job["tracks"][0])
    for day, expected in [("2028-02-27", 0), ("2028-03-02", 1), ("2028-03-03", 0)]:
        scan, _, _ = route_scan.scan(film, site, day, step=60)
        assert scan["shown_samples"] == expected
    with pytest.raises(ValueError):
        appointments.normalize(dict(base, run_days=4, extend=1))
    with pytest.raises(ValueError):
        calendar_fit.dates(2027, "2026-12-01")
    with pytest.raises(ValueError):
        calendar_fit.fixed({"tracks": [{"clock": "local"}]}, "2027-01-01", 5)


def test_exhausted_stock_returns_no_plate():
    j = appointments.load(ROOT / "examples/daylight.json")
    j["max_mm"] = [32, 32]
    report, selected = calendar_fit.search(j, 2027, "2027-06-01", "2027-06-10")
    assert selected is None and report["status"] == "blocked"
    assert calendar_fit.verify_cover(j, report)


def test_cli_season_builds_plate_and_replays(tmp_path):
    import json

    from sunpost.cli import main

    directory = tmp_path / "request"
    assert (
        main(
            [
                "best-season",
                str(ROOT / "examples/daylight.json"),
                "--year",
                "2027",
                "--from-date",
                "2027-06-21",
                "--through",
                "2027-06-22",
                "-o",
                str(directory),
            ]
        )
        == 0
    )
    result = json.loads((directory / "calendar-fit.json").read_bytes())
    assert result["longest_days"] == 2 and result["start"] == "2027-06-21"
    assert (directory / "plate/film-pair.pdf").is_file()
    assert (
        main(["check-plan", str(directory / "plate"), "--job", str(directory / "selected.json")])
        == 0
    )
    assert (
        main(
            [
                "best-season",
                str(ROOT / "examples/daylight.json"),
                "--year",
                "2027",
                "--from-date",
                "2027-04-01",
                "--through",
                "2027-04-02",
                "-o",
                str(tmp_path / "no"),
            ]
        )
        == 3
    )
    assert not (tmp_path / "no/plate").exists()
