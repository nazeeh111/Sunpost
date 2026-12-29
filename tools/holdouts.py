"""Simulate entire misaligned assemblies at fixed frame centers. Save every draw."""

import argparse
import json
from pathlib import Path

from sunpost.bundle import read, verify
from sunpost.project import json_text
from sunpost.stress import lighting_sweep, stress

COUNTS = {
    "atlantic": 512,
    "bright": 512,
    "gallery": 512,
    "postmarks": 256,
    "letter": 512,
    "relay": 256,
    "postcard": 256,
    "calendar": 256,
    "duplex": 256,
}


def record(key, folder, out, *, draws=None):
    verify(folder, deep=False)
    d = read(folder)
    n = COUNTS[key]
    print(key, n, flush=True)
    if draws is None:
        draws = stress(
            d,
            n,
            seed=71603,
            grid=3,
            oversample=3,
            progress=lambda i, total, r: (
                print(f"{key} {i}/{total}", flush=True) if i % 64 == 0 else None
            ),
        )
    assert draws["count"] == len(draws["trials"]) == n
    assert draws["passed"] == sum(t["meets"] for t in draws["trials"])
    assert draws["seed"] == 71603 and draws["grid"] == draws["oversample"] == 3
    manifest = json.loads((folder / "sha256.json").read_text())
    source = {p: manifest[p] for p in ("plan.json", "plate.npz", "fabrication/rear.svg")}
    if draws.get("source", source) != source:
        raise ValueError("Assembly draw source does not match current plate")
    if any((out / k / (key + ".json")).exists() for k in ("assembly", "lighting")):
        raise FileExistsError("One or more result paths exist")
    for category, result in [("assembly", draws), ("lighting", lighting_sweep(d))]:
        (out / category).mkdir(exist_ok=True, parents=True)
        text = json_text({**result, "source": source})
        with (out / category / (key + ".json")).open("x", encoding="utf-8") as dst:
            dst.write(text)
    print(key, draws["passed"], "passed", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("editions", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--only", nargs="+", choices=COUNTS, default=list(COUNTS))
    a = p.parse_args()
    for key in a.only:
        record(key, a.editions / key, a.out)
