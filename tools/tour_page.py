"""Create a self-contained geographic playback experiment for the synchronized film."""

import argparse
import base64
import json
from pathlib import Path

from sunpost.bundle import check_manifest, read
from sunpost.viewer import data

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "src/sunpost"


def page(folder):
    hashes = check_manifest(folder)
    expected = json.loads((ROOT / "synchronized/checks/print.json").read_bytes())
    if hashes["fabrication/rear.svg"] != expected["rear_after"] or any(
        hashes[k] != v for k, v in expected["unchanged"].items()
    ):
        raise ValueError("The latitude result is tied to the synchronized film and schedule")
    d = read(folder)
    model = data(d)
    for k in ["cloud", "repeats", "capacity", "summary"]:
        model.pop(k)

    def file(name):
        return (CODE / name).read_text(encoding="utf8")

    inputs = dict(
        model=model,
        land=json.loads(file("land.json"))["polygons"],
        print=hashes["fabrication/rear.svg"],
    )
    text = json.dumps(inputs, separators=(",", ":"), ensure_ascii=True, allow_nan=False).replace(
        "<", "\\u003c"
    )
    font = base64.b64encode((CODE / "InterVariable.woff2").read_bytes()).decode("ascii")
    return (
        file("tour.html")
        .replace("%%OFL%%", file("Inter-OFL.txt"))
        .replace("%%FONT%%", font)
        .replace("%%ENGINE%%", file("engine.js"))
        .replace("%%TOUR%%", file("tour.js"))
        .replace("%%DATA%%", text)
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plate", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    with a.out.open("x", encoding="utf8") as stream:
        stream.write(page(a.plate))
