"""Check a release without installing, extracting or executing it.

Run from a trusted checkout with the test dependencies and packaging.
The local source and intended product list are the reference. Never run
arbitrary scripts found in a downloaded archive.
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import re
import tomllib
from configparser import ConfigParser
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

from packaging.requirements import Requirement
from PIL import Image
from pypdf import PdfReader
from release import ROOT, VERSION, inputs

GUIDE = "Sunpost.pdf"
PAGES = {
    "Fieldbook.html": "Fieldbook.html",
    "Tour.html": "Tour.html",
    "Studio.html": "Studio.html",
    "Studio-synchronized.html": "synchronized/Studio.html",
    "Sunpost.html": "Sunpost.html",
}
WHEEL = f"sunpost_optics-{VERSION}-py3-none-any.whl"
SOURCE = f"Sunpost-{VERSION}.zip"
SUNPOST = "Sunpost/"
CHECKER = "verification/sunpost-check"


def checksum(p):
    return sha256(p.read_bytes()).hexdigest()


def valid_name(s):
    p = PurePosixPath(s)
    if (
        not s
        or p.is_absolute()
        or str(p) != s
        or ".." in p.parts
        or "\\" in s
        or ":" in s
        or any(ord(c) < 32 for c in s)
    ):
        raise ValueError(f"Invalid member path {s!r}")
    return s


def sums(raw):
    out = {}
    for row in raw.decode("utf-8").splitlines():
        key, name = row.split("  ", 1)
        valid_name(name)
        if name in out or not re.fullmatch("[0-9a-f]{64}", key):
            raise ValueError("Bad checksum list")
        out[name] = key
    return out


def members(z):
    names = z.namelist()
    if len({valid_name(name).casefold() for name in names}) != len(names):
        raise ValueError("Duplicate or colliding archive members")
    for k in z.infolist():
        typ = k.external_attr >> 28
        if typ not in [0, 8] or k.file_size > 64 * 1024 * 1024:
            raise ValueError("Unexpected member type or size")
    return set(names)


def wheel(path, files):
    pkg = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    info = f"sunpost_optics-{VERSION}.dist-info/"
    content = {n[len("src/") :]: p for n, p in files.items() if n.startswith("src/sunpost/")}
    with ZipFile(path) as archive:
        included = members(archive)
        extras = {"entry_points.txt", "top_level.txt", "WHEEL", "METADATA", "RECORD"} | {
            "licenses/" + name for name in pkg["license-files"]
        }
        assert included == set(content) | {info + k for k in extras}
        entries = list(csv.reader(io.StringIO(archive.read(info + "RECORD").decode())))
        assert len(entries) == len(included) and set(v[0] for v in entries) == included
        for name, key, length in entries:
            if name == info + "RECORD":
                assert (key, length) == ("", "")
                continue
            b = archive.read(name)
            digest = base64.urlsafe_b64encode(sha256(b).digest()).rstrip(b"=").decode("ascii")
            assert key == "sha256=" + digest and int(length) == len(b)
            if name in content:
                assert b == content[name].read_bytes(), name
        m = BytesParser().parsebytes(archive.read(info + "METADATA"))
        assert m["Name"] == pkg["name"] and m["Version"] == pkg["version"]
        assert (
            m["Requires-Python"] == pkg["requires-python"]
            and m["License-Expression"] == pkg["license"]
        )
        assert sorted(m.get_all("License-File")) == sorted(pkg["license-files"])
        for name in pkg["license-files"]:
            assert archive.read(info + "licenses/" + name) == files[name].read_bytes()
        requires = {Requirement(s) for s in pkg["dependencies"]}
        for extra, values in pkg["optional-dependencies"].items():
            for v in values:
                requires.add(Requirement(f'{v}; extra=="{extra}"'))
        assert {Requirement(s) for s in m.get_all("Requires-Dist")} == requires
        parser = ConfigParser()
        parser.read_string(archive.read(info + "entry_points.txt").decode())
        assert dict(parser["console_scripts"]) == pkg["scripts"]
        fmt = BytesParser().parsebytes(archive.read(info + "WHEEL"))
        assert fmt["Root-Is-Purelib"] == "true" and fmt["Tag"] == "py3-none-any"
        return len(entries)


def links(files):
    internal = external = 0
    dirs = {p.parent for p in files.values()}
    dirs.update(q for p in tuple(dirs) for q in p.parents if q.is_relative_to(ROOT))
    paths = {str(v) for v in (*dirs, *files.values())}
    bad = []
    for k, f in files.items():
        if f.suffix != ".md":
            continue
        for href in re.findall(r"\]\(([^)\n]+)\)", f.read_text(encoding="utf-8")):
            url = urlsplit(href)
            if url.scheme:
                assert url.scheme in ("http", "https") and url.netloc
                if url.netloc == "github.com" and url.path.startswith("/nazeeh111/Sunpost/"):
                    assert url.path in {
                        f"/nazeeh111/Sunpost/archive/refs/tags/v{VERSION}.zip",
                        f"/nazeeh111/Sunpost/releases/tag/v{VERSION}",
                    }, href
                external += 1
                continue
            target = (f.parent / unquote(url.path)).resolve() if url.path else f
            if str(target) not in paths:
                bad.append([k, href])
            internal += 1
    if bad:
        raise ValueError(f"Unresolved project links {bad}")
    return dict(internal_targets=internal, external_links_syntax=external)


def evidence(files):
    def read(name):
        return json.loads(files[name].read_bytes())

    plates = read("studies/artifact-checks.json")
    hashes = 0
    for k, f in files.items():
        if f.name != "sha256.json":
            continue
        manifest = read(k)
        actual = {
            p.relative_to(f.parent).as_posix(): checksum(p)
            for p in files.values()
            if p != f and p.is_relative_to(f.parent)
        }
        assert manifest == actual, k
        hashes += len(manifest)
    for name in ("studies/rattle-build.json", "studies/rattle-rebuild.json"):
        for src, h in read(name)["sources"].items():
            assert checksum(files["proof/" + src]) == h
    assert checksum(files[CHECKER]) == read("studies/rattle-tests.json")["sha256"]
    count = pixels = known = records = tiles = 0
    for k, entry in plates.items():
        if k == "filter":
            continue
        base = "editions/" + k + "/"
        meta = read(base + "plan.json")
        w, h = meta["job"]["size"]
        cases = len(meta["job"]["events"])
        count += cases
        tiles += entry["print"]["rear_tiles"]
        assert entry["engine"]["exposures"] == cases
        results = read("studies/coherent/" + k + ".json")
        assert len(results["events"]) == cases and results["summary"]["meets"]
        if k != "tonal":
            assert results["summary"]["wrong_pixels"] == 0
            pixels += cases * w * h
            record = read(base + "rattle.json")
            assert (
                entry["verified"]["rattle"] == record
                and record["output_sha256"] == record["expected_sha256"]
            )
            records += record["verified_records"]
            known += 1
    assert (known, count, pixels, records, tiles) == (9, 177, 213312, 4317253, 12883456)
    s = "synchronized/checks/"
    for prefix, editor in (
        ("studies/studio-check.json", "Studio.html"),
        (s + "studio.json", "synchronized/Studio.html"),
    ):
        q = read(prefix)
        assert checksum(files[editor]) == q["page_sha256"]
        for trial in ("original", "edited"):
            M = q[trial]["decisions"]
            assert M["expected_sha256"] == M["output_sha256"]
    assert read(s + "tour.json")["html_hash"] == checksum(files["Tour.html"])
    assert read(s + "tour-loop.json")["gif_sha256"] == checksum(files["docs/media/Tour.gif"])
    assert read(s + "tour-loop.json")["page_sha256"] == checksum(files["Tour.html"])
    assert read(s + "latitude-check.json")["report_sha256"] == checksum(files[s + "latitude.json"])
    assert read(s + "builds.json")["source"]["code"] == checksum(files["tools/paired_trials.py"])
    assert read(s + "builds.json")["source"]["stress"] == checksum(files["src/sunpost/stress.py"])
    assert read("studies/hood-check.json")["search_sha256"] == checksum(files["studies/hood.json"])
    assert read(s + "print.json")["rear_after"] == checksum(
        files["synchronized/plate/fabrication/rear.svg"]
    )
    for rec, curve in [
        ("studies/fade-synced.json", "studies/fade-bound.json"),
        (s + "fade.json", s + "envelope.json"),
        (s + "latitude.json", s + "envelope.json"),
    ]:
        j = read(rec)
        assert j["curves_sha256"] == checksum(files[curve])
        assert j["rattle"]["checker_sha256"] == checksum(files[CHECKER])
        assert j["rattle"]["received_sha256"] == j["rattle"]["expected_sha256"]
    # Keep the earlier optical families and their checks independent.
    records_02 = 0
    optics_checks = 0
    browser = read("routes/checks/browser.json")
    assert {v["name"] for v in browser["examples"]} == {
        "daylight",
        "solstice",
        "crossing",
        "voyage",
    }
    for item in browser["examples"]:
        name = item["name"]
        root = f"routes/{name}/"
        rec = read(root + "decisions.json")
        assert rec["executed"] and rec["negative_controls"] == 6
        assert rec["output_sha256"] == rec["expected_sha256"]
        assert rec["checker_sha256"] == checksum(files[CHECKER])
        records_02 += rec["records"]
        ref = read(f"routes/checks/{name}.json")
        assert ref["print_check"]["pdf_sha256"] == checksum(files[root + "film-pair.pdf"])
        assert item["profile"] == read(root + "layout.json")["profile"]
        assert (
            len(files[root + "schedule.csv"].read_text().splitlines()) - 1 == item["appointments"]
        )
        assert len([k for k in files if k.startswith(root) and k.endswith(".svg")]) == item["art"]
        assert rec["printed_bits"] == ref["print_check"]["decoded_bits"]
        assert all(v["aperture_support_failures"] == 0 for v in ref["sites"])
        optics_checks += sum(v["samples"] for v in ref["sites"])
    for name in ("wave", "stop", "transfer"):
        assert read(f"routes/checks/{name}.json")["pdf"] == checksum(
            files["routes/daylight/film-pair.pdf"]
        )
    assert (
        read("routes/checks/seasons.json")["daylight"]["result"]["longest_days"]
        == browser["year_window"]
    )
    assert read("routes/checks/crossing-milp.json")["best"] == [60, 175, 23]
    loop = read("routes/checks/loop.json")
    assert loop["gif_sha256"] == checksum(files["docs/media/Daylight.gif"])
    for side in ["code", "entrance"]:
        assert loop[side + "_sha256"] == checksum(files[f"routes/daylight/{side}.svg"])
    for name in ("plate", "observatory"):
        folder = "meridian/" + name + "/"
        rec = read(folder + "decisions.json")
        assert rec["checker_sha256"] == checksum(files[CHECKER])
        assert (
            rec["executed"]
            and rec["expected_sha256"] == rec["output_sha256"]
            and rec["negative_controls"] == 6
        )
        proof = read("meridian/checks/print-" + name + ".json")
        assert proof["film_sha256"] == checksum(files[folder + "film-pair.pdf"])
        assert rec["printed_bits"] == proof["decoded_bits"]
        records_02 += rec["records"]
    strip = read("meridian/readback/readback.json")
    assert strip["proof"]["checker_sha256"] == checksum(files[CHECKER])
    assert strip["proof"]["output_sha256"] == strip["proof"]["expected_sha256"]
    records_02 += strip["proof"]["records"]
    for stem, entry in strip["camera"]["tests"].items():
        assert entry["sha256"] == checksum(files["meridian/readback/" + stem + ".png"])
    theory = read("meridian/checks/counts.json")
    assert theory["source_sha256"] == checksum(files["theory/annual/Lib.antt"])
    assert not theory["holes"] and not theory["axioms"] and theory["kernels"] == "both"
    return dict(
        route_reference_minutes=optics_checks,
        additional_rattle=records_02,
        bundled_hashes=hashes,
        main_exposures=count,
        main_binary_pixels=pixels,
        main_rattle=records,
        main_rear_tiles=tiles,
    )


def media(files):
    pdf = PdfReader(files[GUIDE])
    assert len(pdf.pages) == len(pdf.outline) == 28 and all(
        "\ufffd" not in page.extract_text() for page in pdf.pages
    )
    links = [a.get_object()["/A"]["/URI"] for p in pdf.pages for a in p.get("/Annots", [])]
    assert len(links) == 12 and all(x.startswith("https://") for x in links)
    frames = {}
    for k, v in files.items():
        if v.suffix == ".gif":
            with Image.open(v) as image:
                frames[v.name] = image.n_frames
    assert frames == {
        "Lighthouse.gif": 73,
        "Sunpost.gif": 146,
        "Six-stops.gif": 65,
        "Tour.gif": 111,
        "Daylight.gif": 55,
        "sloop.gif": 3,
        "pulse.gif": 3,
        "crossing.gif": 3,
        "flight.gif": 3,
        "dive.gif": 3,
    }, frames
    return dict(guide_pages=len(pdf.pages), source_links=len(links), gif_frames=frames)


def compare_zip(reference, other):
    """Check a tagged ZIP against an already validated local release.

    Accept a different containing folder, order, timestamps, permissions and
    compression. Inspect every file in memory, without extracting anything.
    """
    with ZipFile(reference) as local, ZipFile(other) as remote:
        expected = {info.filename.removeprefix(SUNPOST): info for info in local.infolist()}
        roots, names, seen = set(), set(), set()
        directories = set()
        for name in expected:
            directories.update(str(p) for p in PurePosixPath(name).parents if str(p) != ".")
        for info in remote.infolist():
            path = valid_name(info.filename.removesuffix("/"))
            if path in names or (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"Duplicate path or symlink {path}")
            names.add(path)
            root, _, name = path.partition("/")
            roots.add(root)
            if info.is_dir():
                if name and name not in directories:
                    raise ValueError(f"Unexpected directory {name}")
                continue
            if name not in expected or name in seen or info.file_size != expected[name].file_size:
                raise ValueError(f"Unexpected, duplicated or resized file {path}")
            if remote.read(info) != local.read(expected[name]):
                raise ValueError(f"Content mismatch {name}")
            seen.add(name)
        if len(roots) != 1 or seen != set(expected):
            raise ValueError("A single complete project folder is required")
        return len(seen)


def verify(folder):
    if not __debug__:
        raise ValueError("Run Python with assertions enabled")
    hashes = sums((folder / "SHA256SUMS").read_bytes())
    assert set(hashes) == {SOURCE, WHEEL, GUIDE, *PAGES}
    files = {p.relative_to(ROOT).as_posix(): p for p in inputs()}
    for k, h in hashes.items():
        assert (folder / k).is_file() and not (folder / k).is_symlink()
        assert checksum(folder / k) == h
    for k, src in {**PAGES, GUIDE: GUIDE}.items():
        assert checksum(files[src]) == hashes[k]
    wh_count = wheel(folder / WHEEL, files)
    with ZipFile(folder / SOURCE) as z:
        items = members(z)
        actual = {k: checksum(f) for k, f in files.items()}
        actual["downloads/" + WHEEL] = hashes[WHEEL]
        listing = SUNPOST + "FILES.sha256"
        assert items == {SUNPOST + k for k in actual} | {listing}
        assert sums(z.read(listing)) == actual
        for k, h in actual.items():
            assert sha256(z.read(SUNPOST + k)).hexdigest() == h, k
            mode = (z.getinfo(SUNPOST + k).external_attr >> 16) & 0o777
            assert mode == (0o755 if k == CHECKER else 0o644)
    return dict(
        products=hashes,
        source_files=len(files),
        archive_entries=len(items),
        wheel_entries=wh_count,
        references=links(files),
        media=media(files),
        evidence=evidence(files),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--compare-zip", type=Path, help="Also compare a downloaded source ZIP")
    args = p.parse_args()
    result = verify(args.folder)
    if args.compare_zip:
        result["matching_files"] = compare_zip(args.folder / SOURCE, args.compare_zip)
    print(json.dumps(result, indent=2))
