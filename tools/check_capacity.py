"""Replay a joint separation/ownership certificate without solving any LP.

Integer quantities sent to Rattle fit in a single input record. Each signed
witness is projected onto a rational simplex of denominator 4096. The triangle
inequality supplies a conservative correction for quantizing the channel.
"""

import argparse
import json
import subprocess
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy.spatial.distance import pdist

from sunpost.bundle import read
from sunpost.optics import kernels
from sunpost.project import json_text
from sunpost.solar import instant, solar


def apportion(prob, scale):
    x = scale * prob
    m = np.floor(x).astype(np.int64)
    off = int(scale - m.sum())
    if not 0 <= off <= len(m):
        raise ValueError("Non-unit probability vector")
    m[np.argsort(m - x, kind="stable")[:off]] += 1
    assert m.sum() == scale and np.all(m >= 0)
    return m


def verify(H, entry, stream):
    P = entry["partition"]
    S = entry["signed_bound"]
    owners = np.array(P["owners"], dtype=int)
    K, T = H.shape
    if owners.shape != (T,) or owners.min() < 0 or owners.max() >= K:
        raise ValueError("Invalid ownership map")
    used = np.arange(K)[:, None] == owners[None, :]
    weights = np.array(S["weights"])
    signs = np.array(S["signs"]) * 2 - 1
    if len(signs) != K or not np.all(abs(signs) == 1) or not np.all(signs * weights >= 0):
        raise ValueError("Bad witness signs")
    p = np.array(P["dual"])
    if np.min(p) < 0 or abs(p.sum() - 1) > 1e-10 or abs(sum(abs(weights)) - 1) > 1e-10:
        raise ValueError("Unnormalized dual")
    hit = np.array([np.sum(row[owners == i]) for i, row in enumerate(H)])
    upper = float((H * (p / p.sum())[:, None]).max(axis=0).sum())
    assert hit.min() <= upper + 1e-10
    # A different quantizer from the binary compiler. One joint request fits one u32.
    Q = 1 << 19
    D = 1 << 12
    A = np.array([apportion(row, Q) for row in H])
    u = apportion(abs(weights), D) * signs
    mass = int(abs(u @ A).sum())
    gap = D * Q - mass
    assert 0 <= gap <= D * Q
    direct_floor = gap / (2 * D * Q)
    correction = float(abs(A / Q - H).sum(1).max() / 2)
    on = (A * used).sum(1)
    # mode 1 asks whether mass plus allowed error reaches the row total.
    for h in on:
        stream.append((1, int(h), Q, Q // 10))
    # mode 0 asks if total gain deficit STRICTLY exceeds twice the tolerance.
    # 2 D Q/10 is rounded down once. This is exact for integer strict inequality.
    stream.append((0, gap, (D * Q) // 5, 0))
    return dict(
        events=K,
        minimum_tv=float(pdist(H, metric="cityblock").min() / 2),
        hit_min=float(hit.min()),
        exclusive_max=upper,
        analytic_signed_floor=max(0, (1 - float(abs(weights @ H).sum() / abs(weights).sum())) / 2),
        Q=Q,
        D=D,
        max_tv_correction=correction,
        owner_integer_hits=on,
        passing_integer_hits=int(sum(on + Q // 10 >= Q)),
        owner_lower_corrected=float(on.min() / Q - correction),
        signed_integer_weights=u,
        signed_deficit=gap,
        signed_floor_corrected=max(0, direct_floor - correction),
        rejects_ten_percent_integer=bool(gap > D * Q // 5),
    )


def calculate(d, archive, command):
    j, p = d.job, d.plate
    starts = [e for e in j.events if e.frame == 0]
    stream = []
    tests = []
    for step in [9, 8]:
        entry = archive[str(step)]
        stamps = [
            solar(e.site, instant(e.utc) + timedelta(minutes=t))
            for e in starts
            for t in range(0, 73, step)
        ]
        q = p.mount.project([s.vector for s in stamps])[0]
        for cutoff in [3, 4, 6, 8, 10]:
            H = kernels(p, q, [s.radius for s in stamps], oversample=cutoff, tol=j.tol)
            row = verify(H, entry, stream)
            # Rattle checks the raw integer ten-percent decisions. Check the
            # stronger corrected bounds independently here.
            if step == 9 and not row["owner_lower_corrected"] > 0.9011:
                raise ArithmeticError("Nine-minute ownership lost the corrected 90.11% margin")
            if step == 8 and not (
                row["signed_floor_corrected"] > 0.1271 and row["minimum_tv"] > 0.8
            ):
                raise ArithmeticError("Eight-minute witness or separation no longer holds")
            if cutoff == 3:
                assert (
                    abs(row["analytic_signed_floor"] - entry["signed_bound"]["error_floor"]) < 1e-10
                )
                assert abs(row["hit_min"] - entry["partition"]["lower"]) < 1e-10
            print(
                step,
                cutoff,
                row["owner_lower_corrected"],
                row["signed_floor_corrected"],
                flush=True,
            )
            tests.append(dict(spacing_minutes=step, cutoff=cutoff, **row))
    if any(min(rec) < 0 or max(rec) > 2**32 - 1 for rec in stream):
        raise ArithmeticError("Question too large for verifier")
    data = np.array(stream, dtype="<u4").tobytes()
    expected = np.array(
        [(x > y + z if mode == 0 else x + z >= y) for mode, x, y, z in stream], dtype="<u8"
    )
    out = dict(
        tests=tests,
        records=len(stream),
        inputs_sha256=sha256(data).hexdigest(),
        expected_sha256=sha256(expected.tobytes()).hexdigest(),
        rattle=False,
    )
    if command:
        v = subprocess.run(command, input=data, check=True, timeout=900, capture_output=True)
        if v.stdout != expected.tobytes():
            raise ValueError("Rattle disagrees on an integer comparison")
        out.update(rattle=True, received_sha256=sha256(v.stdout).hexdigest())
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("edition", type=Path)
    a.add_argument("witnesses", type=Path)
    a.add_argument("--out", required=True, type=Path)
    a.add_argument("--rattle", type=Path)
    a.add_argument("--runner", type=Path)
    args = a.parse_args()
    cmd = None
    if args.rattle:
        cmd = ([str(args.runner.resolve())] if args.runner else []) + [str(args.rattle.resolve())]
    checked = calculate(read(args.edition), json.loads(args.witnesses.read_text()), cmd)
    with args.out.open("x") as f:
        f.write(json_text(checked))
