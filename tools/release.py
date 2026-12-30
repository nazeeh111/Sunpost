"""Build a portable Python wheel and a deterministic source-and-design archive.

No publishing, dependency installation or network access. Supply a fresh
working directory and output directory, either outside the portable tree or
in downloads. Only listed inputs enter the archive.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tomllib
import zipfile
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOP = (
    "README.md",
    "Fieldbook.html",
    "LICENSE",
    "NOTICE.md",
    "pyproject.toml",
    ".gitignore",
    "Studio.html",
    "Sunpost.html",
    "Tour.html",
    "Sunpost.pdf",
    "reviews/dispositions.md",
    ".gitattributes",
)
DIRS = (
    "src",
    "routes",
    "meridian",
    "tests",
    "tools",
    "examples",
    "docs",
    "editions",
    "alignment",
    "synchronized",
    "hood",
    "proof",
    "theory",
    "verification",
    "calibration",
    "studies",
)
IGNORE = {".DS_Store", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist", ".git"}
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def inputs():
    for name in TOP:
        q = ROOT / name
        if q.is_symlink() or not q.is_file():
            raise FileNotFoundError(name)
        yield q
    for dirname in DIRS:
        root = ROOT / dirname
        if not root.is_dir() or root.is_symlink():
            raise FileNotFoundError(root)
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(ROOT)
            if rel.as_posix() in {
                "docs/brief.md",
                "studies/relay-hold.json",
                "tools/hood-build.md",
            }:
                continue
            if any(x in IGNORE or x.endswith(".egg-info") for x in rel.parts):
                continue
            if path.is_symlink():
                raise ValueError(f"Symlink in portable inputs {rel}")
            if not path.is_file() or path.suffix in [".pyc", ".pyo"]:
                continue
            if any(part.startswith(".") and part != ".bazelversion" for part in rel.parts):
                raise ValueError(f"Unexpected hidden input {rel}")
            yield path


def make_wheel(work, out):
    site = work / "wheel"
    site.mkdir()
    for path in ("LICENSE", "NOTICE.md", "README.md", "pyproject.toml"):
        shutil.copyfile(ROOT / path, site / path)
    for p in inputs():
        if p.is_relative_to(ROOT / "src"):
            dest = site / p.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest)
    # This distribution has one flat, pure Python package. Write wheel
    # metadata directly from pyproject, without adding or deleting staging
    # directories inside the checkout. WheelFile writes the integrity RECORD.
    from packaging.requirements import Requirement
    from wheel.wheelfile import WheelFile

    manifest = work / "metadata"
    info = manifest / f"sunpost_optics-{VERSION}.dist-info"
    info.mkdir(parents=True)
    meta = tomllib.loads((site / "pyproject.toml").read_text())["project"]
    fields = [
        "Metadata-Version: 2.4",
        f"Name: {meta['name']}",
        f"Version: {meta['version']}",
        f"Summary: {meta['description']}",
        f"License-Expression: {meta['license']}",
        f"Requires-Python: {meta['requires-python']}",
        "Description-Content-Type: text/markdown",
    ]
    (info / "licenses").mkdir()
    for path in meta["license-files"]:
        fields.append("License-File: " + path)
        shutil.copyfile(site / path, info / "licenses" / path)
    for dep in meta["dependencies"]:
        fields.append("Requires-Dist: " + str(Requirement(dep)))
    for label, deps in meta["optional-dependencies"].items():
        fields.append("Provides-Extra: " + label)
        for dep in deps:
            req = Requirement(dep)
            if req.marker is not None:
                raise ValueError("An extra marker needs explicit grouping")
            fields.append(f'Requires-Dist: {req}; extra == "{label}"')
    if any("\n" in line or "\r" in line for line in fields):
        raise ValueError("Multiline metadata field")
    description = (site / meta["readme"]).read_text(encoding="utf-8")
    (info / "METADATA").write_text("\n".join(fields) + "\n\n" + description, encoding="utf-8")
    commands = "".join(f"{k} = {v}\n" for k, v in meta["scripts"].items())
    (info / "entry_points.txt").write_text("[console_scripts]\n" + commands, encoding="utf-8")
    (info / "top_level.txt").write_text("sunpost\n", encoding="ascii")
    (info / "WHEEL").write_text(
        "Wheel-Version: 1.0\nGenerator: sunpost-release\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        encoding="ascii",
    )
    wheel = out / f"sunpost_optics-{VERSION}-py3-none-any.whl"
    if wheel.exists():
        raise FileExistsError(wheel)
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    try:
        os.environ["SOURCE_DATE_EPOCH"] = "1767225600"
        with WheelFile(str(wheel), "w") as writer:
            for source, base in [(site / "src" / "sunpost", site / "src"), (info, manifest)]:
                for item in sorted(source.rglob("*")):
                    if item.is_file():
                        writer.writestr(item.relative_to(base).as_posix(), item.read_bytes())
    finally:
        if epoch is None:
            os.environ.pop("SOURCE_DATE_EPOCH", None)
        else:
            os.environ["SOURCE_DATE_EPOCH"] = epoch
    with zipfile.ZipFile(wheel) as z:
        assert z.testzip() is None
        for f in (ROOT / "src/sunpost").iterdir():
            if f.is_file() and f.name not in IGNORE:
                assert z.read("sunpost/" + f.name) == f.read_bytes()
        if any(s.startswith(("verification/", "proof/", "studies/")) for s in z.namelist()):
            raise ValueError("Unexpected wheel data")
    return wheel


def archive(wheel, out):
    arc = out / ("Sunpost-" + VERSION + ".zip")
    records = {}

    def add(z, name, raw, mode=0o644):
        if name in records:
            raise ValueError(f"Duplicate archive name {name}")
        item = zipfile.ZipInfo("Sunpost/" + name, (2026, 1, 1, 0, 0, 0))
        item.create_system = 3
        item.external_attr = (0o100000 | mode) << 16
        z.writestr(item, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=7)
        records[name] = sha256(raw).hexdigest()

    with zipfile.ZipFile(arc, "x") as z:
        for src in inputs():
            name = src.relative_to(ROOT).as_posix()
            mode = 0o755 if name == "verification/sunpost-check" else 0o644
            add(z, name, src.read_bytes(), mode)
        add(z, "downloads/" + wheel.name, wheel.read_bytes())
        add(z, "FILES.sha256", "".join(f"{v}  {k}\n" for k, v in sorted(records.items())).encode())
    with zipfile.ZipFile(arc) as z:
        if len(z.infolist()) != len(records):
            raise ValueError("Unlisted archive entries")
        for k, v in records.items():
            if sha256(z.read("Sunpost/" + k)).hexdigest() != v:
                raise ValueError(f"Mismatch at {k}")
    return arc, len(records)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--wheel-only", action="store_true")
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    work, out = a.work.resolve(), a.out.resolve()
    for folder in (work, out):
        if any(folder.is_relative_to(ROOT / part) for part in DIRS):
            raise ValueError(
                "Keep build directories outside the included source and design subtrees"
            )
        if folder.exists():
            raise FileExistsError("Choose fresh build and output directories")
    if work.is_relative_to(out) or out.is_relative_to(work):
        raise ValueError("Use separate working and output directories")
    work.mkdir(parents=True)
    out.mkdir(parents=True)
    wheel = make_wheel(work, out)
    products = [wheel]
    count = 0
    if not a.wheel_only:
        archive_path, count = archive(wheel, out)
        products.append(archive_path)
        for name, src in {
            "Sunpost.pdf": "Sunpost.pdf",
            "Fieldbook.html": "Fieldbook.html",
            "Sunpost.html": "Sunpost.html",
            "Tour.html": "Tour.html",
            "Studio.html": "Studio.html",
            "Studio-synchronized.html": "synchronized/Studio.html",
        }.items():
            shutil.copyfile(ROOT / src, out / name)
            products.append(out / name)
    hashes = {path.name: sha256(path.read_bytes()).hexdigest() for path in products}
    (out / "SHA256SUMS").write_text(
        "".join(f"{v}  {k}\n" for k, v in hashes.items()), encoding="ascii"
    )
    print(json.dumps(dict(archive_entries=count, products=hashes)))


if __name__ == "__main__":
    main()
