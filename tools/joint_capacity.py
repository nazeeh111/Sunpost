"""Complement pairwise tests with a joint obstruction and an ownership-packing LP."""

import argparse
from datetime import timedelta
from pathlib import Path

from sunpost.bundle import read
from sunpost.joint import allocation, obstruction
from sunpost.optics import kernels
from sunpost.project import json_text
from sunpost.solar import instant, solar


def calculate(d):
    j, p = d.job, d.plate
    starts = [e for e in j.events if e.frame == 0]
    result = {}
    for step in [12, 9, 8, 6, 4]:
        frames = list(range(0, 73, step))
        dates = [(e.site, instant(e.utc) + timedelta(minutes=t)) for e in starts for t in frames]
        sun = [solar(s, x) for s, x in dates]
        q, _ = p.mount.project([s.vector for s in sun])
        H = kernels(p, q, [s.radius for s in sun], oversample=3, tol=j.tol)
        owner = allocation(H)
        # Test all relative phase choices for an alternating schedule at each site.
        trials = []
        for n in range(4):
            y = [(i + (n >> k & 1)) % 2 for k in range(3) for i in range(len(frames))]
            certificate = obstruction(H, y)
            trials.append(certificate)
        worst = max(trials, key=lambda r: r["error_floor"])
        print(step, owner["lower"], owner["upper"], worst["error_floor"], flush=True)
        result[str(step)] = dict(appointments=len(dates), partition=owner, signed_bound=worst)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.out.write_text(json_text(calculate(read(args.edition))))
