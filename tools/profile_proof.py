"""Does the exact minute-grid proof survive an independent solar model?

Re-use checked inequalities where possible. The finite checker reconstructs
every path and validates the resulting integer certificates. No numerical
LP exit status is accepted as a proof.
"""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
from check_frontier import check_site, comparison, leaf, quantize_down, replay
from solar_shape import grid, reference

from sunpost.bundle import read
from sunpost.chains import candidates, chain_bound, scaled
from sunpost.project import json_text


def certify_site(H, base, stored):
    # A previous proof may have a superset of the required paths.
    if stored is not None:
        group = base if stored.get("inherit") else stored["certificate"]
        stream = []
        return stored, check_site(H, group, stream), stream
    try:
        stream = []
        stats = check_site(H, base, stream)
        return dict(inherit=True), stats, stream
    except ValueError as exc:
        print("Checking which entries changed", base["site"], str(exc), flush=True)
    from frontier import eliminate

    paths = candidates(H, 10, 0.1)
    counts = scaled(H, paths["unit"])
    base_tree = {tuple(x["rows"]): x["proof"] for x in base["remaining"]}
    cuts = []
    unresolved = []
    reused = 0
    for key in paths.pop("paths"):
        proof = base_tree.get(tuple(key))
        if proof is not None:
            try:
                leaf(counts[key].tolist(), paths["budget"], proof, [], [])
                reused += 1
            except ValueError:
                proof = None
        if proof is None:
            try:
                proof = eliminate(H[key], counts[key], paths["budget"], np.arange(10) % 2)
            except ValueError:
                unresolved.append(key)
                continue
        cuts.append(dict(rows=key, proof=proof))
    print(
        base["site"],
        len(cuts),
        "covered",
        reused,
        "reused",
        len(unresolved),
        "unresolved",
        flush=True,
    )
    if unresolved:
        return (
            dict(open_paths=unresolved),
            dict(site=base["site"], upper=chain_bound(H)["upper"], remaining=len(unresolved)),
            [],
        )
    group = dict(site=base["site"], goal=10, **paths, remaining=cuts)
    stream = []
    # JSON serialization makes the types identical to the independent replay.
    group = json.loads(json_text(group))
    stats = check_site(H, group, stream)
    return dict(inherit=False, reused=reused, certificate=group), stats, stream


def run(H, src, owners, existing=None):
    selected = [73 * k + i for k in range(3) for i in range(0, 73, 9)]
    assert len(owners) == 1024 and min(owners) == 0 and max(owners) == 26
    digest = sha256(H.astype("<f8").tobytes()).hexdigest()
    if existing and existing["matrix_sha256"] != digest:
        raise ValueError("Expected exactly the same perturbed matrix")
    groups = []
    sites = []
    stream = []
    for i, base in enumerate(src["groups"]):
        keep = existing["proofs"][i] if existing else None
        if keep is not None and "open_paths" in keep:
            keep = None
        entry, stats, part = certify_site(H[73 * i : 73 * (i + 1)], base, keep)
        groups.append(entry)
        sites.append(stats)
        stream += part
        print(stats, flush=True)
    hit = []
    for k, row in enumerate(selected):
        mass = quantize_down(H[row], 2**32)
        hit.append(sum(x for x, y in zip(mass, owners) if y == k))
    admitted = all(10 * x > 9 * 2**32 for x in hit)
    if admitted:
        for x in hit:
            comparison(stream, 10 * x, 9 * 2**32)
    return dict(
        matrix_sha256=digest,
        lower=len(hit) if admitted else None,
        clock_hit_floor=min(hit) / 2**32,
        upper=sum(x["upper"] for x in sites),
        sites=sites,
        proofs=groups,
    ), stream


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("root", type=Path)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--spa", type=Path)
    a.add_argument("--replay", type=Path)
    a.add_argument("--rattle", type=Path)
    a.add_argument("--runner", type=Path)
    args = a.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    s = reference(args.spa)
    d = read(args.root / "editions/atlantic")
    orig = json.loads((args.root / "studies/frontier.json").read_text())
    owners = json.loads((args.root / "examples/owners.json").read_text())
    assert owners == read(args.root / "editions/postmarks").stats["assignment"]["owners"]
    history = json.loads(args.replay.read_text()) if args.replay else {}
    answer = dict(cutoff=4)
    for key, flag in [("uniform", False), ("limb", True)]:
        H = grid(s, d, flag)
        report, stream = run(H, orig, owners, history.get(key))
        if args.rattle:
            cmd = ([str(args.runner.resolve())] if args.runner else []) + [
                str(args.rattle.resolve())
            ]
            report["rattle"] = replay(stream, cmd)
        if history and report != {
            k: v for k, v in history[key].items() if args.rattle or k != "rattle"
        }:
            raise ValueError("Perturbed replay differs")
        answer[key] = report
        print(key, report["lower"], report["upper"], flush=True)
    with args.out.open("x") as f:
        f.write(json_text(answer))
