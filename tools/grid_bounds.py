"""Compare cadences on one timeline. Transfer owners only after checking row identity."""

import argparse
import json
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import numpy as np

from sunpost.bundle import read
from sunpost.capacity import ExactRows, capacity
from sunpost.optics import kernels
from sunpost.project import json_text
from sunpost.solar import instant, solar


def matrix(d, step, os=3):
    j, p = d.job, d.plate
    starts = [e for e in j.events if e.frame == 0]
    sub = [
        (e.site, instant(e.utc) + timedelta(minutes=t)) for e in starts for t in range(0, 73, step)
    ]
    suns = [solar(s, time) for s, time in sub]
    q, mu = p.mount.project([s.vector for s in suns])
    return sub, kernels(p, q, [s.radius for s in suns], oversample=os, tol=j.tol)


def compute(d, archive, baseline):
    out = []
    for step, parent in [(6, 12), (3, 9), (1, 9), (2, 12), (4, 12)]:
        whole, H = matrix(d, step)
        coarse, S = matrix(d, parent)
        indices = [whole.index(x) for x in coarse]
        if not np.array_equal(H[indices], S):
            raise ArithmeticError("Shared appointments produced different model rows")
        owner = np.asarray(archive[str(parent)]["partition"]["owners"], dtype=int)
        hit = (S * (owner[None, :] == np.arange(len(S))[:, None])).sum(axis=1)
        exact = ExactRows(H, d.job.search.error)
        if (
            not exact.accepts(indices, owner)
            or abs(hit.min() - archive[str(parent)]["partition"]["lower"]) > 1e-10
        ):
            raise ArithmeticError("The ownership certificate no longer matches")
        # Obtain a separately checked greedy partition and conflict cover for the full grid.
        greedy = capacity(H, d.job.search.error)
        prior = next(r for r in baseline["cadence"] if r["cadence_min"] == step)
        assert prior["lower"] == greedy["lower"] and prior["upper"] == greedy["upper"]
        all_hits = max(greedy["lower"], len(indices))
        result = dict(
            step_min=step,
            parent_min=parent,
            zero_based_inherited=indices,
            hits=hit,
            source_subset_sha256=sha256(S.astype("<f8").tobytes()).hexdigest(),
            greedy=greedy["lower"],
            lower=all_hits,
            upper=greedy["upper"],
        )
        print(step, all_hits, greedy["upper"], hit.min(), flush=True)
        out.append(result)
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("edition", type=Path)
    a.add_argument("witnesses", type=Path)
    a.add_argument("baseline", type=Path)
    a.add_argument("--out", type=Path, required=True)
    p = a.parse_args()
    report = compute(
        read(p.edition), json.loads(p.witnesses.read_text()), json.loads(p.baseline.read_text())
    )
    with p.out.open("x") as f:
        f.write(json_text(report))
