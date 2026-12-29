"""Adversarial three-pixel test for a monotone fade on a paired film.

The first pass chooses a place to look. Every retained counterexample is
then evaluated afresh using the entire support disk, the actual signed labels
and a binary mask. Output includes all input words, in display order.
"""

import argparse
from pathlib import Path

import numpy as np
from fade_bound import projected
from registration import full_cutoff

from sunpost.bundle import check_manifest, read
from sunpost.optics import kernels
from sunpost.project import json_text

CASES = ((1, 0), (0, 1), (1, 1))


def group_minima(d, H, events):
    events = np.asarray(events)
    if (
        events.shape != (len(H),)
        or events.dtype.kind not in "iu"
        or events.min() < 1
        or events.max() >= len(d.job.events)
    ):
        raise ValueError("One valid adjacent event number is required per optical row")
    roles = np.asarray(d.stats["duplex"]["mapping"])
    # Build the affine response with explicit per-label tile sums. The zero
    # label takes the first bit. All other labels appear with either sign.
    labels = np.arange(len(d.job.events) + 1)
    plus = np.column_stack([H[:, roles == k].sum(1) for k in labels])
    minus = np.column_stack([H[:, roles == -k].sum(1) if k else np.zeros(len(H)) for k in labels])
    values = []
    for left, right in CASES:
        word = plus < minus
        word[np.arange(len(H)), events] = left
        word[np.arange(len(H)), events + 1] = right
        values.append(np.where(word, plus, minus).sum(1))
    return np.array(values).T


def individual(d, event, k, N, case):
    p = d.plate
    h, q, r, _ = projected(d.job, p, event, N)
    ov = full_cutoff(p)
    row = kernels(p, q[k], np.degrees(r[k]), oversample=ov)[0]
    roles = np.asarray(d.stats["duplex"]["mapping"])
    # No comparison to a supplied history or fitted animation occurs here.
    word = [0]
    for j in range(1, len(d.job.events) + 1):
        word.append(int(row[roles == j].sum() < row[roles == -j].sum()))
    word[event : event + 2] = CASES[case]
    opened = np.logical_xor(np.array(word, dtype=bool)[abs(roles)], roles < 0)
    measured = row[opened].sum()
    aggregate = group_minima(d, row[None, :], [event])[0, case]
    if abs(aggregate - measured) > 1e-12:
        raise ValueError("The proposed witness does not realize the group minimum")
    return dict(
        event=event,
        knot=k,
        elapsed_seconds=h * k,
        adjacent=CASES[case],
        word=word,
        physical_open_tiles=int(opened.sum()),
        power=measured,
        full_side=ov * p.cells,
    )


def witness(d, N=48):
    p = d.plate
    pairs = [i for i, e in enumerate(d.job.events[:-1], 1) if e.track == d.job.events[i].track]
    blocks = [projected(d.job, p, i, N) for i in pairs]
    q = np.concatenate([b[1] for b in blocks])
    r = np.concatenate([b[2] for b in blocks])
    ids = np.repeat(np.asarray(pairs), N + 1)
    scan = kernels(p, q, np.degrees(r), oversample=3)
    L, R, U = group_minima(d, scan, ids).reshape(len(pairs), N + 1, 3).transpose(2, 0, 1)
    # Maximize (1-left(t)-right(t))/2 at a common phase.
    ix = int(np.argmin(L.min(0) + R.min(0)))
    a, b = int(np.argmin(L[:, ix])), int(np.argmin(R[:, ix]))
    j, k = np.unravel_index(np.argmin(U), U.shape)
    left = individual(d, pairs[a], ix, N, 0)
    right = individual(d, pairs[b], ix, N, 1)
    stable = individual(d, pairs[j], int(k), N, 2)
    # Two lower bounds on any ideal monotone, or even nonmonotone,
    # replacement fade that is shared by all pixels at that phase.
    return dict(
        divisions=N,
        search_cutoff=3,
        common_floor=(1 - left["power"] - right["power"]) / 2,
        separate_floor=1 - stable["power"],
        white_to_black=left,
        black_to_white=right,
        both_white=stable,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("--divisions", type=int, default=48)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    hashes = check_manifest(args.edition)
    result = witness(read(args.edition), args.divisions)
    result["model_sha256"] = hashes["plate.npz"]
    result["report_sha256"] = hashes["report.json"]
    with args.out.open("x") as out:
        out.write(json_text(result))
    print(result)
