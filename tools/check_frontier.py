"""Rebuild and exhaust the one-minute grid using only the stored inequalities.

No optimization, path-search implementation, floating feasibility tolerances
or LP status participates in checking an upper or lower certificate.
"""

import argparse
import json
import subprocess
from datetime import timedelta
from hashlib import sha256
from itertools import combinations
from math import comb
from pathlib import Path

import numpy as np

from sunpost.bundle import read
from sunpost.optics import kernels
from sunpost.project import json_text
from sunpost.solar import instant, solar


def quantize_down(row, unit):
    # Use the least representable binary64 unit as common denominator. Integer
    # sums and integer division normalize a row without any floating slack.
    scale = 1 << 1074
    exact = [a * (scale // b) for a, b in (v.as_integer_ratio() for v in row.tolist())]
    denom = sum(exact)
    assert denom > 0 and min(exact) >= 0
    return [(v * unit) // denom for v in exact]


def comparison(stream, a, b):
    """Strict a>b split into two unsigned words for the Rattle stream."""
    a, b = int(a), int(b)
    assert 0 <= a < 2**64 and 0 <= b < 2**64
    hi, lo = divmod(a, 2**32)
    other, rest = divmod(b, 2**32)
    stream.extend([(0, hi, other, 0), (1, hi, other, 0), (0, lo, rest, 0)])
    if a <= b:
        raise ValueError("The recorded strict inequality no longer holds")


def leaf(X, cap, proof, stream, observations, fix=None):
    """Compute a lower bound on total weighted error in one cylinder of masks."""
    if fix is None:
        fix = {}
    if set(proof) == {"tile", "branches"}:
        t = proof["tile"]
        assert (
            type(t) is int and 0 <= t < len(X[0]) and t not in fix and len(proof["branches"]) == 2
        )
        for bit, child in enumerate(proof["branches"]):
            leaf(X, cap, child, stream, observations, {**fix, t: bit})
        return
    assert set(proof) == {"weights"}
    w = proof["weights"]
    assert (
        len(w) == len(X) == 10 and all(type(v) is int and v >= 0 for v in w) and 0 < sum(w) < 2**21
    )
    # For alternating 0,1,0,1,... in row order, a clear tile costs
    # the even-indexed masses and an opaque tile the odd-indexed ones.
    total = 0
    for t, col in enumerate(zip(*X)):
        dark = sum(i * j for i, j in zip(w[1::2], col[1::2]))
        bright = sum(i * j for i, j in zip(w[::2], col[::2]))
        total += (bright if fix[t] else dark) if t in fix else min(bright, dark)
    comparison(stream, total, cap * sum(w))
    observations.append((total / sum(w), len(fix)))


def check_site(raw, group, stream):
    q = group["unit"]
    cap = group["budget"]
    assert q == 2**32 and cap == (q + 9) // 10 and group["goal"] == 10 and raw.shape == (73, 1024)
    X = [quantize_down(x, q) for x in raw]
    A = np.array(X, dtype=np.int64)
    # Reject all gaps below 7 minutes. Enumerate *every* remaining ten-set
    # independently by subtracting a staircase of six indices.
    edges = 0
    for i in range(73):
        for j in range(i + 1, min(73, i + 7)):
            overlap = np.minimum(A[i], A[j]).sum()
            comparison(stream, overlap, 2 * cap)
            edges += 1
    paths = np.array(list(combinations(range(73 - 6 * 9), 10))) + 6 * np.arange(10)
    n = len(paths)
    assert n == comb(19, 10)
    split = np.unpackbits(np.array(group["left"], dtype=np.uint8), axis=1)
    assert split.shape == (73, 1024)
    # A bit says that tile is charged to the preceding edge, else to the next.
    prev = A * split
    following = A * (1 - split)
    ratios = group["slopes"]
    assert all(type(v) is int and 1 <= v <= 64 for z in ratios for v in z)
    minimum = np.zeros(n, dtype=np.int64)
    staged = []
    for k in range(9):
        if not len(paths):
            break
        edges_used, which = np.unique(paths[:, k : k + 2], axis=0, return_inverse=True)
        which = which.ravel()
        i, j = edges_used.T
        new = np.zeros(len(paths), dtype=np.int64)
        for a, b in ratios:
            table = np.minimum(a * following[i], b * prev[j]).sum(axis=1)
            req = (table[which] - a * (cap - minimum)) // b
            new = np.maximum(new, req)
        sel = new <= cap
        paths = paths[sel]
        minimum = new[sel]
        staged.append(len(paths))
    proof_by_path = {tuple(x["rows"]): x["proof"] for x in group["remaining"]}
    assert len(proof_by_path) == len(group["remaining"])
    survivors = set(map(tuple, paths.tolist()))
    if survivors - set(proof_by_path):
        raise ValueError("A surviving path is missing its certificate")
    obs = []
    branched = 0
    for path in sorted(survivors):
        tree = proof_by_path[path]
        branched += int("branches" in tree)
        leaf([X[i] for i in path], cap, tree, stream, obs)
    return dict(
        site=group["site"],
        pair_comparisons=edges,
        ten_subsets=comb(73, 10),
        after_minimum_spacing=n,
        after_each_edge=staged,
        remaining=len(paths),
        branched=branched,
        leaves=len(obs),
        max_pivots=max((v[1] for v in obs), default=0),
        min_leaf_floor=min((v[0] / q for v in obs), default=None),
        upper=9,
    )


def check_clock(edition, clock, owner_file, joint):
    import csv

    from sunpost.bundle import verify

    d = read(edition)
    c = read(clock)
    verify(clock, deep=False)
    labels = json.loads(owner_file.read_text())
    assert labels == joint["9"]["partition"]["owners"] == c.stats["assignment"]["owners"]
    assert d.plate == c.plate and d.job.tol == c.job.tol
    assert c.job.search.hold_seconds == 0 and c.job.search.error == 0.1
    requested = [
        (e.site, instant(e.utc) + timedelta(minutes=i))
        for e in d.job.events
        if e.frame == 0
        for i in range(0, 73, 9)
    ]
    delivered = [(e.site, instant(e.utc)) for e in c.job.events]
    assert len(requested) == 27 and delivered == requested
    with (clock / "schedule.csv").open() as reader:
        schedule = list(csv.DictReader(reader))
    assert len(schedule) == len(requested)
    for (site, t), row in zip(requested, schedule):
        assert row["site"] == site.name and instant(row["utc"]) == t
        assert (float(row["latitude_deg"]), float(row["longitude_deg"])) == (site.lat, site.lon)
    # Compare every disjoint tile choice to the actual pixels in the binary film.
    assert np.array_equal(c.mask.patterns[c.mask.index.ravel()], c.job.y.T[:, labels])
    front = (clock / "fabrication/front.svg").read_bytes()
    assert front == (edition / "fabrication/front.svg").read_bytes()
    return dict(
        appointments=len(schedule),
        owners=len(labels),
        owner_file_sha256=sha256(owner_file.read_bytes()).hexdigest(),
        clock_schedule_sha256=sha256((clock / "schedule.csv").read_bytes()).hexdigest(),
        front_sha256=sha256(front).hexdigest(),
        rear_sha256=sha256((clock / "fabrication/rear.svg").read_bytes()).hexdigest(),
    )


def certify(d, archive, joint, cutoffs):
    j, p = d.job, d.plate
    starts = [e for e in j.events if e.frame == 0]
    assert len(starts) == 3 and len(archive["groups"]) == 3
    suns = [solar(e.site, instant(e.utc) + timedelta(minutes=i)) for e in starts for i in range(73)]
    q, _ = p.mount.project([s.vector for s in suns])
    owners = joint["9"]["partition"]["owners"]
    assert len(owners) == 1024 and all(type(i) is int and 0 <= i < 27 for i in owners)
    indices = [i + k * 73 for k in range(3) for i in range(0, 73, 9)]
    stream = []
    result = []
    for cutoff in cutoffs:
        H = kernels(p, q, [s.radius for s in suns], oversample=cutoff, tol=j.tol)
        digest = sha256(H.astype("<f8").tobytes()).hexdigest()
        sites = []
        for k, group in enumerate(archive["groups"]):
            assert starts[k].site.name == group["site"]
            r = check_site(H[k * 73 : (k + 1) * 73], group, stream)
            print(cutoff, r, flush=True)
            sites.append(r)
        # Lower bound. Downward rounding on the retained mass, compare to
        # 9/10 of a unit by integer arithmetic, strictly in this example.
        hits = []
        for row, i in enumerate(indices):
            mass = quantize_down(H[i], 2**32)
            h = sum(x for x, owner in zip(mass, owners) if row == owner)
            comparison(stream, 10 * h, 9 * 2**32)
            hits.append(h / 2**32)
        result.append(
            dict(
                cutoff=cutoff,
                locations=sites,
                owner_hit_lower=min(hits),
                upper=sum(s["upper"] for s in sites),
                lower=len(indices),
                matrix_sha256=digest,
                bitwise_input_match=digest == archive["unrounded_rows_sha256"],
            )
        )
    return dict(cases=result, strict_checks=len(stream) // 3), stream


def replay(stream, cmd):
    data = np.array(stream, dtype="<u4").tobytes()
    proc = subprocess.run(cmd, input=data, check=True, capture_output=True, timeout=900)
    answers = np.frombuffer(proc.stdout, dtype="<u8")
    assert len(answers) == len(stream)
    good = np.array(
        [a > b + c if op == 0 else a <= b <= a + c for op, a, b, c in stream], dtype="<u8"
    )
    assert np.array_equal(answers, good)
    hi, same, lo = answers.reshape(-1, 3).T
    assert np.all((hi == 1) | ((same == 1) & (lo == 1)))
    return dict(
        records=len(answers),
        checker_sha256=sha256(Path(cmd[-1]).read_bytes()).hexdigest(),
        input_sha256=sha256(data).hexdigest(),
        expected_sha256=sha256(good.tobytes()).hexdigest(),
        received_sha256=sha256(proc.stdout).hexdigest(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("joint", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cutoffs", type=int, nargs="+", default=[3, 4, 6])
    p.add_argument("--rattle", type=Path)
    p.add_argument("--runner", type=Path)
    p.add_argument(
        "--clock", type=Path, default=Path(__file__).resolve().parents[1] / "editions/postmarks"
    )
    p.add_argument(
        "--owners", type=Path, default=Path(__file__).resolve().parents[1] / "examples/owners.json"
    )
    p.add_argument(
        "--require-source-match", action="store_true", help="Require exact 3x source matrix bytes"
    )
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    result, stream = certify(
        read(a.edition),
        json.loads(a.archive.read_text()),
        json.loads(a.joint.read_text()),
        a.cutoffs,
    )
    result["clock"] = check_clock(a.edition, a.clock, a.owners, json.loads(a.joint.read_text()))
    if a.require_source_match and not any(
        r["cutoff"] == 3 and r["bitwise_input_match"] for r in result["cases"]
    ):
        raise ValueError("The 3x matrix does not match the archived matrix bit for bit")
    if a.rattle:
        cmd = ([str(a.runner.resolve())] if a.runner else []) + [str(a.rattle.resolve())]
        result["rattle"] = replay(stream, cmd)
    with a.out.open("x") as f:
        f.write(json_text(result))
