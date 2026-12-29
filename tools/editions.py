"""Build all sample outputs and the all-in-one viewer. Use a new output directory."""

import argparse
import json
from pathlib import Path

from sunpost.bundle import read, save, verify
from sunpost.cloud import cloud
from sunpost.design import design
from sunpost.project import json_text, load
from sunpost.viewer import html

ROOT = Path(__file__).resolve().parents[1]
LABELS = [
    ("letter", "Atlantic · Sun and cloud"),
    ("relay", "Six cities · Level card"),
    ("postmarks", "27 postmarks · Local clocks"),
    ("atlantic", "Atlantic · Clear sun"),
    ("bright", "Atlantic · Brighter screen"),
    ("gallery", "Atlantic · Mirror cells"),
    ("postcard", "Amman and Blacksburg"),
    ("calendar", "Lisbon · Two seasons"),
    ("tonal", "Grayscale study"),
    ("duplex", "Atlantic · The lighthouse"),
]


def build(root, command=None):
    root.mkdir(parents=True, exist_ok=False)
    for key in [
        "atlantic",
        "letter",
        "relay",
        "postmarks",
        "bright",
        "gallery",
        "postcard",
        "calendar",
        "tonal",
        "duplex",
    ]:
        one(key, root, command)


def one(key, root, command=None):
    if key not in dict(LABELS):
        raise ValueError("Unknown edition")
    print("Compiling", key, flush=True)
    if key == "letter":
        parent = read(root / "atlantic")
        d = cloud(parent, ROOT / "examples/frames/letter.png")
    elif key == "duplex":
        from sunpost.duplex import duplex

        base = design(load(ROOT / "examples/duplex.json"))
        d = duplex(
            base,
            ROOT / "examples/frames/beacon.png",
            limit=0.084,
            bridge=0.092,
            segments=8,
            minimum=1.85,
        )
    elif key == "postmarks":
        from sunpost.ownership import assign

        d = assign(
            load(ROOT / "examples/postmarks.json"),
            read(root / "atlantic"),
            json.loads((ROOT / "examples/owners.json").read_text()),
        )
    else:
        d = design(load(ROOT / "examples" / (key + ".json")))
    path = root / key
    save(d, path, command=command if d.job.binary else None)
    if key == "gallery":
        from sunpost.bundle import fingerprints
        from sunpost.mixer import optimize
        from sunpost.well_cad import make

        insert = root / "screen"
        make(d, optimize(d), insert)
        (path / "viewer.html").write_text(html(d, path, inserts={path: insert}), encoding="utf-8")
        (path / "sha256.json").write_text(json_text(fingerprints(path)), encoding="utf-8")
    direct = verify(path)
    print(key, d.plate, direct["nominal"], direct["expected"], flush=True)
    if not d.stats["meets"]:
        raise ValueError(f"Example {key} missed its declared goals")


def book(root, path):
    library = []
    for key, label in LABELS:
        verify(root / key, deep=False)
        library.append((read(root / key), root / key, label))
    d, first, name = library[0]
    rendered = html(
        d, first, more=library[1:], label=name, inserts={root / "gallery": root / "screen"}
    )
    with path.open("x", encoding="utf-8") as file:
        file.write(rendered)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--viewer", type=Path, help="write combined offline viewer")
    p.add_argument("--rattle", type=Path)
    p.add_argument("--runner", type=Path)
    p.add_argument("--viewer-only", action="store_true")
    a = p.parse_args()
    if not a.viewer_only:
        command = None
        if a.rattle:
            command = ([str(a.runner.resolve())] if a.runner else []) + [str(a.rattle.resolve())]
        build(a.folder, command)
    if a.viewer:
        book(a.folder, a.viewer)
