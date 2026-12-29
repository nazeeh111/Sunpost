"""Compare training windows using actual printed geometry, including transitions."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from editions import LABELS
from sunpost.bundle import read, verify
from sunpost.motion import assess, scan, trajectory
from sunpost.project import json_text

SCANS = {
    "relay": [90, 180, 195, 210, 225, 240, 255, 270, 330, 420],
    "postcard": [90, 150, 220, 300, 330, 360, 390, 420, 450],
}


def compute(edition, key, segments):
    verify(edition, deep=False)
    d = read(edition)
    motion = assess(d, trajectory(d, segments))
    result = dict(
        segments=segments,
        plate=asdict(d.plate),
        half_window_s=d.job.search.hold_seconds,
        source=json.loads((edition / "sha256.json").read_text())["fabrication/rear.svg"],
        path=motion,
    )
    if key in SCANS:
        result["sweep_segments"] = 16
        result["sweep"] = scan(d, SCANS[key], segments=16)
    print(key, motion["mean_fade_residual"], motion["largest_common_on_loss"], flush=True)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("editions", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--segments", type=int, default=32)
    p.add_argument("--only", nargs="+", default=[k for k, _ in LABELS])
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    for key in args.only:
        out = args.out / (key + ".json")
        if out.exists():
            raise SystemExit(f"Use a new file for {key}")
        data = compute(args.editions / key, key, args.segments)
        out.write_text(json_text(data))
