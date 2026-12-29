"""Report a sampled trajectory or a fixed-geometry timing sweep."""

import argparse
from pathlib import Path

from sunpost.bundle import read
from sunpost.motion import assess, scan, trajectory
from sunpost.project import json_text

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("--scan", nargs="+", type=int)
    p.add_argument("--segments", type=int, default=16)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    d = read(a.edition)
    data = scan(d, a.scan, a.segments) if a.scan else assess(d, trajectory(d, a.segments))
    a.out.write_text(json_text(data))
