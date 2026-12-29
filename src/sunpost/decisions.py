"""Exact fixed-point objective and optional Rattle proof-program replay."""

import subprocess
from hashlib import sha256
from itertools import combinations

import numpy as np


def price(job, plate):
    """Dimensionless regularization for unneeded clear area."""
    light = job.light
    veil = (light.diffuse_lux + light.direct_lux * light.black / (plate.fill * light.clear)) / max(
        light.direct_lux, 1
    )
    return float(np.clip(0.04 + veil * 0.4, 0.04, 0.24))


def quantize(H):
    """Balanced rounding. Each row sums to Q. Aggregate masses fit a u32."""
    n, t = H.shape
    Q = min(1 << 26, ((1 << 32) - 1) // (2 * n))
    if Q <= 0 or not np.allclose(H.sum(1), 1) or np.any(H < 0):
        raise ValueError("Need a normalized angular response matrix")
    x = (H / H.sum(1, keepdims=True)) * Q
    counts = np.floor(x).astype(np.int64)
    for row, r in zip(counts, x):
        missing = Q - int(row.sum())
        if missing:
            idx = np.argsort(-(r - row), kind="stable")
            row[idx[:missing]] += 1
    if np.any(counts.sum(1) != Q) or np.any(counts < 0):
        raise ArithmeticError("Fixed point normalization failed")
    return counts, Q


def costs(H, histories, open_penalty):
    counts, Q = quantize(H)
    # All terms are binary * integer and all partial sums fit 32 bits.
    # Binary64 BLAS is exact here, including rounding the final result to integers.
    lit = (histories.astype(np.float64) @ counts.astype(np.float64)).astype(np.int64)
    dark = counts.sum(0) - lit
    cost = round(open_penalty * len(H) / H.shape[1] * Q)
    if not 0 <= cost < (1 << 32):
        raise ValueError("Price out of range")
    return lit, dark, cost, counts, Q


def program(job, plate, H, mask, *, quota=None, owners=None):
    """Build questions from the decoded rear mask, recomputing costs independently."""
    if not job.binary:
        raise ValueError("Rattle replay applies to binary or dithered targets")
    raw = job.y.T if quota is None else np.column_stack([job.y.T, np.ravel(quota)])
    words, inv = np.unique(raw, axis=0, return_inverse=True)
    histories = words[:, : H.shape[0]]
    inv = inv.reshape(-1)
    k = len(H)
    counts, Q = quantize(H)
    cap = int(np.floor(job.search.error * Q))
    p = price(job, plate)
    charge = round(p * k * Q / H.shape[1])
    printed = mask.raster()
    h, w = mask.index.shape
    m = plate.cells
    table = printed.reshape(h, m, w, m).transpose(0, 2, 1, 3).reshape(-1, m * m)
    _, first = np.unique(inv, return_index=True)
    bits = table[first]
    if not np.array_equal(bits[inv], table):
        raise ValueError("Different printed masks for equal target histories")
    # This replay intentionally sums subsets in integers instead of using encode's dot product.
    records = np.zeros((bits.size, 4), dtype="<u4")
    for i, v in enumerate(histories):
        block = records[i * m * m : (i + 1) * m * m]
        block[:, 1] = counts[v == 1].sum(axis=0)
        block[:, 2] = counts[v == 0].sum(axis=0)
        block[:, 3] = charge
    expected_tiles = bits.ravel()
    if owners is not None:
        if quota is not None:
            raise ValueError("A fixed-area and an exclusive code cannot share a replay")
        from .ownership import partition

        owners = partition(job, H, owners)
        # Ask Rattle to copy the designated source bit through its strict
        # integer test. The answer must equal the bit recovered from the SVG.
        records.fill(0)
        records[:, 1] = histories[:, owners].ravel()
    if quota is not None:
        # If the largest rejected benefit exceeds the smallest included one,
        # exchanging them is cheaper. The Rattle inequality must return zero.
        block = records.reshape(len(bits), -1, 4).astype(np.int64)
        margin = block[:, :, 1] - block[:, :, 2]
        records = np.zeros((len(bits) * 2, 4), dtype="<u4")
        for i, assigned in enumerate(bits):
            records[2 * i] = [1, int(assigned.sum()), int(words[i, -1]), 0]
            if assigned.any() and not assigned.all():
                lhs = int(margin[i, ~assigned].max()) + k * Q
                rhs = int(margin[i, assigned].min()) + k * Q
                records[2 * i + 1] = [0, lhs, rhs, 0]
        expected_tiles = np.tile([1, 0], len(bits))
    overlaps = np.array(
        [np.minimum(counts[j], counts[i]).sum() for j, i in combinations(range(k), 2)],
        dtype=np.int64,
    )
    owned = np.argmax(counts, axis=0) if owners is None else owners
    hit = np.array([row[owned == i].sum() for i, row in enumerate(counts)])
    # Also check the finite per-history prediction for every event against its requested bit.
    missed = np.abs(histories.T.astype(np.int64) * Q - counts @ bits.T.astype(np.int64))
    accepted = (Q - missed).ravel()
    appendix = np.array(
        [(0, x, cap, cap) for x in overlaps] + [(1, x, Q, cap) for x in np.r_[hit, accepted]],
        dtype="<u4",
    )
    stream = records.tobytes() + appendix.tobytes()
    expected = np.r_[
        expected_tiles, overlaps > 2 * cap, hit >= Q - cap, accepted >= Q - cap
    ].astype("<u8")
    detail = dict(
        quantum=Q,
        budget=cap,
        price=charge if quota is None else None,
        unique_tiles=bits.size,
        optimization="independent" if quota is None else "fixed area",
        printed_tiles=printed.size,
        pair_tests=len(overlaps),
        pair_obstructions=int((overlaps > 2 * cap).sum()),
        partition_passes=int((hit >= Q - cap).sum()),
        partition_tests=k,
        response_passes=int((accepted >= Q - cap).sum()),
        response_tests=len(accepted),
        program_sha256=sha256(stream).hexdigest(),
        expected_sha256=sha256(expected).hexdigest(),
        max_quantization_tv=float(np.abs(H - counts / Q).sum(1).max() / 2),
    )
    if owners is not None:
        detail.update(optimization="ownership", price=None)
    return stream, expected, detail


def replay(job, plate, H, mask, command, *, quota=None, owners=None):
    data, expected, receipt = program(job, plate, H, mask, quota=quota, owners=owners)
    answer = subprocess.run(command, input=data, capture_output=True, timeout=900, check=True)
    if answer.stdout != expected.tobytes():
        raise ValueError("Rattle disagrees with a printed tile or capacity/response decision")
    receipt["output_sha256"] = sha256(answer.stdout).hexdigest()
    receipt["verified_records"] = len(expected)
    return receipt
