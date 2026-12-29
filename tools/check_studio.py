"""Re-import original and edited Studio print kits. Test serialized film, light and commands."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from sunpost.bundle import digest, read, save
from sunpost.design import design
from sunpost.duplex import duplex, questions
from sunpost.encode import readback
from sunpost.fabricate import art_svg, from_svg, layout
from sunpost.optics import kernels
from sunpost.project import json_text, load
from sunpost.solar import instant, solar


def compare_levels(d, data):
    j, p = d.job, d.plate
    L = readback(d.H, d.mask, p, j.light, p.mount.project(j.vectors)[1])[1]
    observed = {(r["site"], r["utc"]): r["pixels"] for r in data["readings"]}
    worst = max(
        abs(np.array(observed[e.site.name, e.utc]) - L[k].ravel()).max()
        for k, e in enumerate(j.events)
    )
    actual = {(e.site.name, e.utc) for e in j.events}
    off = [key for key in observed if key not in actual]
    diff = 0.0
    if off:
        sites = {e.site.name: e.site for e in j.events}
        dates = [solar(sites[key[0]], instant(key[1])) for key in off]
        q, mu = p.mount.project([s.vector for s in dates])
        H = kernels(p, q, [s.radius for s in dates], oversample=3)
        expected = readback(H, d.mask, p, j.light, mu)[1].reshape(len(off), -1)
        diff = abs(expected - np.array([observed[key] for key in off])).max()
    sky_error = abs(np.ravel(d.stats["cloud"]["luminance"]) - data["sky"]).max()
    assert max(worst, diff, sky_error) < 1.0e-8
    return dict(
        exposures=len(observed),
        centers=len(actual),
        max_center_cd=worst,
        max_midpoint_cd=diff,
        max_overcast_cd=sky_error,
    )


def check(key, path, reference, cmd):
    src = read(reference)
    zipfile = path / (key + ".zip")
    expected = {
        "README.txt",
        "mapping.json",
        "artwork.json",
        "job.json",
        "overcast.pgm",
        "schedule.csv",
    }
    expected |= {"frames/" + str(i + 1) + ".pgm" for i in range(len(src.H))}
    expected |= {
        "fabrication/" + k
        for k in [
            "BUILD.md",
            "base.svg",
            "seats.csv",
            "spacer.stl",
            "spacer.dxf",
            "front.svg",
            "rear.svg",
        ]
    }
    work = path / key
    work.mkdir()
    with ZipFile(zipfile) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(expected) and set(z.namelist()) == expected
        for name in sorted(expected):
            z.extract(name, work)
            if name.startswith("fabrication/") and (
                key == "original" or not name.endswith("rear.svg")
            ):
                assert digest(work / name) == digest(reference / name)
    with (reference / "schedule.csv").open() as f:
        expected_rows = [r[:14] for r in csv.reader(f)]
    with (work / "schedule.csv").open() as f:
        assert list(csv.reader(f)) == expected_rows
    print("Read", key, "kit", flush=True)
    mapping = json.loads((work / "mapping.json").read_text())
    assert mapping == src.stats["duplex"]["mapping"]
    c = src.stats["cloud"]
    j = load(work / "job.json")
    assert np.array_equal(j.vectors, src.job.vectors)
    if key == "edited":
        # Run the documented full recipe from scratch on changed artwork.
        first = design(j)
        assert first.plate == src.plate
        d = duplex(
            first,
            work / "overcast.pgm",
            labels=mapping,
            minimum=src.stats["duplex"]["minimum"],
            diffuse=c["diffuse_lux"],
            viewer=c["viewer_lux"],
        )
        assert not np.array_equal(d.mask.raster(), src.mask.raster())
    else:
        d = src
        assert np.array_equal(j.targets, d.job.targets)
    rows = json.loads((work / "artwork.json").read_text())["frames"]
    A = np.array([list(t) for t in rows], int)
    assert np.array_equal(A[1:], d.job.y)
    assert np.array_equal(A[0], np.ravel(d.stats["cloud"]["target"]))
    plate = from_svg(work / "fabrication", d)
    assert np.array_equal(plate.raster(), d.mask.raster())
    if key == "edited":
        assert art_svg(layout(d), False).encode() == (work / "fabrication/rear.svg").read_bytes()
    output = dict(
        files=len(expected),
        archive_sha256=digest(zipfile),
        pixels_per_frame=d.job.y.shape[1],
        changed_source_bits=int((src.job.y != d.job.y).sum())
        + int((np.array(c["target"]) != np.array(d.stats["cloud"]["target"])).sum()),
        rear_sha256=digest(work / "fabrication/rear.svg"),
        changed_tiles=int((src.mask.raster() != plate.raster()).sum()),
        readings=compare_levels(d, json.loads((path / (key + ".json")).read_text())),
        decisions=questions(d, plate, cmd),
    )
    if key == "edited":
        # The read-back above and the independent save must produce identical rectangles.
        pdf = save(d, path / "fresh", viewer=False)
        assert digest(pdf / "fabrication/rear.svg") == output["rear_sha256"]
    print("Matched", key, output["changed_tiles"], output["readings"], flush=True)
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("page", type=Path)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rattle", type=Path)
    p.add_argument("--runner", type=Path)
    p.add_argument(
        "--reuse", action="store_true", help="use trusted archives generated by studio_check.cjs"
    )
    args = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    if args.out.exists():
        raise FileExistsError("Output exists")
    cmd = (
        ([str(args.runner.resolve())] if args.runner else []) + [str(args.rattle.resolve())]
        if args.rattle
        else None
    )
    if not args.reuse:
        subprocess.run(
            ["node", str(Path(__file__).with_name("studio_check.cjs")), args.page, args.work],
            check=True,
        )
    result = {key: check(key, args.work, args.edition, cmd) for key in ["original", "edited"]}
    result.update(
        press_sha256=digest(Path(__file__).parents[1] / "src/sunpost/press.js"),
        page_sha256=digest(args.page),
    )
    with args.out.open("x") as out:
        out.write(json_text(result))
