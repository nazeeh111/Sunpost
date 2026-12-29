"""Solve and check the monotone fade problem on supplied lower envelopes.

No optical evaluation or optimizer is needed to check integer feasibility.
For the optical input see fade_bound.py. Knot values are signed so that a
negative guard at one endpoint never invalidates a secant.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from hashlib import sha256
from pathlib import Path

import numpy as np

from sunpost.bundle import check_manifest, read
from sunpost.project import json_text
from sunpost.solar import instant


def validate(curves, unit):
    raw = np.asarray(curves)
    if type(unit) is not int or not 1 <= unit <= 2**29:
        raise ValueError("Unit outside record format")
    if (
        raw.ndim != 3
        or raw.shape[0] == 0
        or raw.shape[1] < 2
        or raw.shape[2] != 3
        or raw.dtype.kind not in "iu"
        or int(raw.min()) < -unit
        or int(raw.max()) > unit
    ):
        raise ValueError("Expected a nonempty signed integer array with triples at the knots")
    return raw.astype(np.int64)


def fit(curves, unit):
    """Smallest integer error sufficient for these piecewise lower envelopes."""
    a, b, c = validate(curves, unit).min(axis=0).T
    x = unit - np.minimum.accumulate(a)
    y = np.minimum.accumulate(b[::-1])[::-1]
    eps = int(
        max(0, unit - c.min(), -a.min(), -b.min(), unit - a[0], unit - b[-1], (max(x - y) + 1) // 2)
    )
    if eps > unit:
        raise ValueError("Intervals too loose to certify a path")
    lo = np.maximum(0, x - eps)
    hi = np.minimum(unit, y + eps)
    # The middle of the feasible strip is monotone. Enforce exact endpoints.
    alpha = (lo + hi) // 2
    alpha[0], alpha[-1] = 0, unit
    return dict(error=eps, fade=alpha.tolist())


def records(curves, unit, candidate):
    """Translate the piecewise-linear conditions, adding an offset for signed inputs."""
    C = validate(curves, unit)
    fade = candidate["fade"]
    err = candidate["error"]
    if (
        type(err) is not int
        or not 0 <= err <= unit
        or len(fade) != C.shape[1]
        or any(type(x) is not int or not 0 <= x <= unit for x in fade)
    ):
        raise ValueError("Bad fade or error budget")
    stream = [(1, 0, fade[0], 0), (1, unit, fade[-1], 0)]
    for u, v in zip(fade[:-1], fade[1:]):
        stream.append((1, u, v, unit - u))
    # With a white left and black right bit, the residual above ideal is
    # bounded by the mirrored case with the two bits interchanged.
    for knots in C.tolist():
        for (a, b, c), u in zip(knots, fade, strict=True):
            for v in [c, a + u, b + unit - u]:
                # v >= unit-error, represented by an unsigned interval.
                stream.append((1, 2 * unit - err, unit + v, unit + err))
    if any(not lo <= x <= lo + w for op, lo, x, w in stream):
        raise ValueError(
            "At least one endpoint, ordering, persistency or transition inequality fails"
        )
    return stream


def replay(stream, cmd):
    if any(type(u) is not int or not 0 <= u < 2**32 for row in stream for u in row):
        raise ValueError("Record overflow")
    program = np.asarray(stream, dtype="<u4").tobytes()
    wanted = np.ones(len(stream), dtype="<u8").tobytes()
    result = dict(
        records=len(stream),
        program_sha256=sha256(program).hexdigest(),
        expected_sha256=sha256(wanted).hexdigest(),
    )
    if cmd:
        answer = subprocess.run(cmd, input=program, capture_output=True, check=True, timeout=600)
        if answer.stdout != wanted:
            raise ArithmeticError("Rattle returned a different result")
        result.update(
            checker_sha256=sha256(Path(cmd[-1]).read_bytes()).hexdigest(),
            received_sha256=sha256(answer.stdout).hexdigest(),
        )
    return result


def join_bounds(C, events, artifact, fine):
    """Keep all coarse knots, adding subintervals only where refined.

    The arrays have lower bounds for cases 10, 01 and 11. A change of
    bounding method at a shared knot uses the smaller *adjacent* bound.
    Taking a maximum before interpolating can be unsafe.
    """
    base = artifact["divisions"]
    if not fine:
        return C, base, list(range(base + 1))
    if artifact.get("box_mm", 0):
        raise ValueError("Cannot mix fixed-register refinements with a registration square")
    N = fine[0]["divisions"]
    if type(N) is not int or not base <= N <= 1000000 or N % base:
        raise ValueError("A nested fine grid is required")
    step = N // base
    times = set(range(0, N + 1, step))
    seen = set()
    for row in fine:
        i, a, b = row["event"], row["start"], row["end"]
        if i not in events or i in seen or not 0 <= a < b <= N or (a % step or b % step):
            raise ValueError("Invalid, duplicate or nonnested refinement interval")
        seen.add(i)
        coarse = artifact["transitions"][events.index(i)]
        if not (
            row["divisions"] == N
            and row["unit"] == artifact["unit"]
            and row["step_s"] * step == coarse["step_s"]
            and row["report_sha256"] == artifact["hashes"]["report.json"]
            and row["plan_sha256"] == artifact["hashes"]["plan.json"]
            and row["model_sha256"] == artifact["model_sha256"]
            and row["acceleration"] == artifact["acceleration"]
            and row["radius_rate"] == artifact["radius_rate"]
            and len(row["knots"]) == b - a + 1
        ):
            raise ValueError("Inconsistent fine bounds or physical model")
        times.update(range(a, b + 1))
    t = sorted(times)
    k = np.asarray(t) // step
    w = (np.asarray(t) % step)[None, :, None]
    # Integer interpolation rounded down, including for negative inputs.
    Z = ((step - w) * C[:, k, :] + w * C[:, np.minimum(k + 1, base), :]) // step
    for row in fine:
        z = validate([row["knots"]], artifact["unit"])[0]
        a, b = t.index(row["start"]), t.index(row["end"])
        i = events.index(row["event"])
        if row["start"] > 0:
            z[0] = np.minimum(z[0], Z[i, a])
        if row["end"] < N:
            z[-1] = np.minimum(z[-1], Z[i, b])
        # One valid bound per entire subinterval. Leave the original union
        # bound intact where it applies. Only the single-bit cases need help.
        Z[i, a : b + 1, :2] = z[:, :2]
    return Z, N, t


def complete(d, artifact, manifest, cmd=None, fine=None):
    required = ["plan.json", "report.json", "fabrication/front.svg", "fabrication/rear.svg"]
    if (
        artifact["hashes"] != {k: manifest[k] for k in required}
        or artifact["model_sha256"] != manifest["plate.npz"]
    ):
        raise ValueError("The curves are for a different print or model")
    expected = [i for i, e in enumerate(d.job.events[:-1], 1) if e.track == d.job.events[i].track]
    rows = artifact["transitions"]
    if [r["event"] for r in rows] != expected or len(expected) == 0:
        raise ValueError("Missing, duplicate or out-of-order transition")
    unit = artifact["unit"]
    C = validate([r["knots"] for r in rows], unit)
    if C.shape[1] != artifact["divisions"] + 1:
        raise ValueError("Knot grid mismatch")
    for number, row in zip(expected, rows, strict=True):
        a, b = d.job.events[number - 1 : number + 1]
        elapsed = (instant(b.utc) - instant(a.utc)).total_seconds()
        if a.site != b.site or elapsed <= 0 or row["step_s"] * (C.shape[1] - 1) != elapsed:
            raise ValueError("Knot duration or location does not match the supplied schedule")
    C, N, t = join_bounds(C, expected, artifact, fine)
    joint = fit(C, unit)
    stream = records(C, unit, joint)
    individual = []
    for event, curves in zip(expected, C, strict=True):
        local = fit([curves], unit)
        stream.extend(records([curves], unit, local))
        individual.append(dict(event=event, **local))
    k, i = np.unravel_index(np.argmin(C[:, :, 2]), C.shape[:2])
    return dict(
        unit=unit,
        phase_denominator=N,
        phase_numerators=t,
        worst_union=dict(event=expected[k], knot=t[i], power=int(C[k, i, 2])),
        separate_error=max(m["error"] for m in individual),
        common_error=joint["error"],
        common_fade=joint["fade"],
        individual=individual,
        rattle=replay(stream, cmd),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("curves", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rattle", type=Path)
    p.add_argument("--runner", type=Path)
    p.add_argument("--refine", type=Path, help="Additional signed bounds for selected transitions")
    args = p.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    cmd = (
        ([str(args.runner.resolve())] if args.runner else []) + [str(args.rattle.resolve())]
        if args.rattle
        else None
    )
    manifest = check_manifest(args.edition)
    paths = sorted(args.refine.glob("event-*.json")) if args.refine else []
    if args.refine and not paths:
        raise FileNotFoundError("Missing refined curves")
    result = complete(
        read(args.edition),
        json.loads(args.curves.read_bytes()),
        manifest,
        cmd,
        [json.loads(p.read_bytes()) for p in paths],
    )
    result["refined_sha256"] = {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}
    result["curves_sha256"] = sha256(args.curves.read_bytes()).hexdigest()
    with args.out.open("x") as w:
        w.write(json_text(result))
    print(result["separate_error"], result["common_error"], result["rattle"])
