"""Frozen-print inverse queries and offline project round trips."""

import json
import shutil
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

from sunpost import (
    annual_print,
    appointments,
    fieldbook,
    route,
    route_scan,
    season_scan,
)
from sunpost.solar import Site

ROOT = Path(__file__).resolve().parents[1]


def test_find_dates_preserves_media_and_uses_existing_stop():
    d = route_scan.read(ROOT / "routes/daylight")
    before = d.layout()
    station = Site("Austin", 30.2672, -97.7431, "America/Chicago")
    report, events = season_scan.find(d, station, 2027)
    assert [s["dates"] for s in report["tracks"]] == [12, 0]
    assert (
        len(events) == 36
        and events[0]["date"] == "2027-05-25"
        and events[-1]["date"] == "2027-07-18"
    )
    assert all(
        datetime.fromisoformat(r["center_local"]).utcoffset().total_seconds() == -18000
        for r in events
    )
    assert d.layout() == before
    with pytest.raises(ValueError, match="45"):
        season_scan.find(d, Site("Outside", 46, 2), 2027)
    with pytest.raises(ValueError, match="half-duration"):
        season_scan.find(d, station, 2027, hold=7)


def test_frozen_transfer_observations_are_traceable():
    receipt = json.loads((ROOT / "routes/checks/transfer.json").read_bytes())
    assert receipt["declared_days"] == 134 and receipt["minutes"] == 15142
    assert len(receipt["sites"]) == 10 and receipt["exposures"] == 2010
    assert sum(s["exposures"] for s in receipt["sites"][2:]) == 1080
    # Zero is a substantive observation. A false positive would have caused
    # the independently evaluated readback to fail.
    assert {s["name"] for s in receipt["sites"] if s["minutes"] == 0} == {
        "Singapore",
        "Mexico City",
    }


def test_fieldbook_source_roundtrip(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Install Node for offline JavaScript controls")
    d = annual_print.read(ROOT / "meridian/observatory")
    page = tmp_path / "fieldbook.html"
    html = fieldbook.page(d)
    assert all(
        s not in html for s in ("%%INPUT%%", "%%FONT%%", "%%MODEL%%", "%%CONTROLS%%", "%%LICENSE%%")
    )
    assert len(html.split("<script>")) == 3
    page.write_text(html, encoding="utf8")
    done = subprocess.run(
        [node, str(ROOT / "tools/field_controls.cjs"), str(page), str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
        timeout=900,
    )
    assert "checks passed" in done.stdout
    job, kit = route.from_kit(tmp_path / "daylight.zip")
    assert job == appointments.load(ROOT / "examples/daylight.json")
    assert len(kit[1]) == 7
    for name, raw in kit[1].items():
        assert raw == (ROOT / "routes/daylight" / name).read_bytes()
    folder = tmp_path / "annual"
    folder.mkdir()
    with zipfile.ZipFile(tmp_path / "annual.zip") as z:
        for name in ("entrance.svg", "code.svg"):
            assert z.read(name) == (ROOT / "meridian/observatory" / name).read_bytes()
        data = json.loads(z.read("job.json"))
        assert data["strip"] is True
        (folder / "images").mkdir()
        for name in ["job.json", *data["north"], *data["south"]]:
            target = folder / name
            assert target.resolve().is_relative_to(folder)
            target.write_bytes(z.read(name))
    d2 = annual_print.design(folder / "job.json")
    assert (d.frames == d2.frames).all()
    assert d2.cell == d.cell


def test_portable_assignment_and_geometry_are_both_checked(tmp_path):
    job = appointments.normalize(
        dict(size=[2, 1], tracks=[dict(name="One", lat=5, start="12:00", frames=["10"])])
    )
    info, d, _ = route.plan(job)
    drawings = route.films(d)
    kit = dict(
        format="sunpost-offline/1",
        profile=d.p.priority,
        days=0,
        moves=[0],
        scope="simulated",
        executed_rattle=False,
    )
    art = {k: v for k, v in drawings.items() if k.endswith(".svg")}
    root = tmp_path / "checked"
    assert route.save(job, root, kit=(kit, art))["portable_svgs_matched"] == 4
    with pytest.raises(ValueError, match="assignment"):
        route.save(job, tmp_path / "failed", kit=({**kit, "moves": [10]}, art))
    with pytest.raises(ValueError, match="geometry"):
        route.save(job, tmp_path / "failed", kit=(kit, {**art, "code.svg": art["code.svg"] + b" "}))
    assert not (tmp_path / "failed").exists()


def test_template_slots_in_titles_stay_data():
    d = annual_print.read(ROOT / "meridian/plate")
    d.title = "</script><script>alert(3)</script> %%INPUT%%"
    page = fieldbook.page(d)
    assert "<script>alert(3)" not in page and "\\u003c/script>" in page
