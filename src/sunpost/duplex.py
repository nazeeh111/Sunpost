"""An independent diffuse picture alongside arbitrary binary movies.

An integer wire index refers to a direct event (1..K), its complement
(-1..-K), or the common overcast bit (0). Equal positive and negative group
sizes per event decouple printed area from the movie. The optical weights
within one pair can differ. Bounds below retain those differences.
"""

from __future__ import annotations

import subprocess
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment

from .capacity import ExactRows
from .cloud import irradiance, sky_metrics, sky_screen
from .design import Design, Incompatible
from .encode import Mask, quality, report
from .motion import trajectory
from .project import read_image
from .stress import _table

UNIT = 1 << 30


def validate(labels, k, n):
    labels = np.asarray(labels)
    if (
        labels.shape != (n,)
        or labels.dtype.kind not in "iu"
        or np.any(labels > k)
        or np.any(labels < -k)
    ):
        raise ValueError("Expected one integer wire in −K to +K per tile")
    labels = labels.astype(np.int64)
    count = np.bincount(labels + k, minlength=2 * k + 1)
    if not count[k] or not np.all(count[k + 1 :]) or not np.array_equal(count[:k], count[:k:-1]):
        raise ValueError("One equal-sized pair per event and an overcast region are required")
    return labels


def _top(available, power, need):
    if need <= 0:
        return np.array([], dtype=int)
    subset = np.flatnonzero(available)
    order = subset[np.argsort(-power[subset], kind="stable")]
    cumulative = np.cumsum(power[order])
    pos = np.searchsorted(cumulative, need)
    if pos == len(order):
        raise Incompatible(
            "Too much overlap for this paired layout. Try a wider pitch or fewer appointments"
        )
    return order[: pos + 1]


def layout(d, limit, bridge=None, segments=4):
    """Find disjoint cores, optionally enlarge them along each track, then pair.

    The assignment is a heuristic. Its guarantees are computed from scratch.
    """
    if not d.job.binary or not 0 < limit <= d.job.search.error:
        raise ValueError("Use a binary job and a positive limit within its error budget")
    if bridge is not None and not 0 < bridge < 0.5:
        raise ValueError("The bridge error must be between zero and one half")
    k, n = d.H.shape
    # The wider, assembly-averaged row usually sets the binding constraint.
    candidates = np.argmax(d.train, axis=0)
    roles = np.zeros(n, dtype=int)
    target = 1 - limit + 2.0e-7
    for i in range(k):
        for h in [d.train[i], d.H[i]]:
            excess = target - h[roles == i + 1].sum()
            add = _top((candidates == i) & (roles == 0), h, excess)
            roles[add] = i + 1
    if bridge is not None:
        pairs, _, K = trajectory(d, segments, oversample=2)
        for (i, j, x), row in zip(pairs, K):
            i, j = int(i), int(j)
            if x == 0 or x == 1:
                continue
            owns = (roles == i + 1) | (roles == j + 1)
            add = _top(roles == 0, row, 1 - bridge - row[owns].sum())
            # Allocate the new tiles to the better of the two adjacent scenes.
            roles[add] = np.where(d.train[i, add] >= d.train[j, add], i + 1, j + 1)
    cores = np.flatnonzero(roles)
    spare = np.flatnonzero(roles == 0)
    if len(spare) <= len(cores):
        raise Incompatible(
            "The two copies leave no room for a diffuse bit. Reduce the number or size of spots"
        )
    # Nearby complements sample a similar finite sky. Avoid using an event's
    # own strongest spare addresses for the inverse of that event.
    if len(spare) * len(cores) > 10_000_000:
        raise ValueError("Use a smaller rear grid for the paired matching search")
    m = d.plate.cells
    xy = np.column_stack(np.unravel_index(np.arange(n), (m, m)))
    cost = ((xy[cores, None] - xy[spare]) ** 2).sum(axis=2).astype(float)
    cost += m**2 * np.minimum(1, n * d.train[roles[cores, None] - 1, spare])
    src, dst = linear_sum_assignment(cost)
    roles[spare[dst]] = -roles[cores[src]]
    return validate(roles, k, n)


def compile_mask(job, labels, sky):
    target = np.asarray(sky)
    if (
        not job.binary
        or target.shape != job.targets.shape[1:]
        or not np.all((target == 0) | (target == 1))
    ):
        raise ValueError("Binary events and one matching binary still required")
    # The sky is first so that absolute wire indices directly address columns.
    words, index = np.unique(
        np.column_stack((target.ravel(), job.y.T)), axis=0, return_inverse=True
    )
    bits = np.logical_xor(words[:, np.abs(labels)], labels < 0)
    return Mask(bits, index.reshape(job.targets.shape[1:]))


def groups(H, labels, k):
    """Coefficient of each source bit in a nonnegative optical sum, by sign."""
    op = labels[None, :] == np.arange(k + 1)[:, None]
    inv = labels[None, :] == -np.arange(k + 1)[:, None]
    inv[0] = False
    return H @ op.T, H @ inv.T


def extremes(H, labels, k, channels):
    """Smallest signal when the selected bit is on, largest when off.

    The same word can realize all independent minima for one observation.
    Complementing every bit exchanges the two extremal witnesses.
    """
    plus, negative = groups(H, labels, k)
    rows = np.arange(len(H))
    minimum = np.minimum(plus, negative)
    minimum[rows, channels] = plus[rows, channels]
    white = minimum.sum(1)
    return white, H.sum(1) - white


def exact_floor(H, labels):
    """Round the exact worst hit down once after dividing by exact row sum."""
    out = []
    k = len(H)
    matrix = ExactRows(H, 0.0)
    for i, (row, total) in enumerate(zip(matrix.X, matrix.S)):
        p = [0] * (2 * k + 1)
        for c, w in zip(row, labels.tolist()):
            p[w] += c
        hit = p[i + 1] + sum(min(p[j], p[-j]) for j in range(1, k + 1) if j != i + 1)
        out.append((UNIT * hit) // total)
    return np.asarray(out, dtype=np.int64)


def direct(d, labels, H):
    k = len(H)
    bright, dark = extremes(H, labels, k, np.arange(1, k + 1))
    floor = exact_floor(H, labels)
    if np.max(abs(floor / UNIT - bright)) > 1.01 / UNIT:
        raise ArithmeticError("Direct witness disagreement")
    _, mu = d.plate.mount.project(d.job.vectors)
    bg, veil, gain = d.job.light.factors(mu, d.plate.fill)
    area = (labels > 0).mean()
    # The count is exactly area for sky off, and 1-area for sky on.
    # Sky-off minimizes the output for every event's white bit.
    lo = bg + veil * area + gain * bright
    hi = bg + veil * (1 - area) + gain * dark
    ratios = lo / np.maximum(hi, 1e-15)
    return dict(
        hit_floor=floor.tolist(),
        min_hit=float(floor.min() / UNIT),
        min_ratio=float(ratios.min()),
        worst_ratio_event=int(ratios.argmin() + 1),
        weakest_white_cd=lo.tolist(),
        strongest_black_cd=hi.tolist(),
    )


def diffuse_field(d, labels, diffuse, viewer, *, samples=5, pupil_order=2):
    if not np.isfinite([diffuse, viewer]).all() or diffuse <= 0 or viewer < 0:
        raise ValueError("Use a positive diffuse and a nonnegative viewer illuminance")
    m = d.plate.cells
    X = _table(irradiance(d, samples=samples, pupil_order=pupil_order), m)
    if X.min() < 0 or X.sum(1).min() <= 0:
        raise ValueError("Unlit sky field")
    bright, dark = extremes(X, labels, len(d.H), 0)
    U = d.job.light
    scale = diffuse * U.transmit / (np.pi * m * m)
    bg = U.reflect / np.pi * viewer + scale * U.black * X.sum(1)
    gain = scale * (U.clear - U.black)
    lo, hi = bg + gain * bright, bg + gain * dark

    def position(i):
        y, x = divmod(int(i), d.job.size[0])
        return [x + 1, y + 1]

    return dict(
        min_hit=float((bright / X.sum(1)).min()),
        min_ratio=float(lo.min() / hi.max()),
        weakest_white_cd=float(lo.min()),
        strongest_black_cd=float(hi.max()),
        white_xy=position(np.argmin(lo)),
        black_xy=position(np.argmax(hi)),
        samples=samples,
        pupil_order=pupil_order,
    )


def bounds(d, labels, diffuse, viewer):
    k, n = d.H.shape
    labels = validate(labels, k, n)
    pos = int(np.sum(labels > 0))
    nom = direct(d, labels, d.H)
    avg = direct(d, labels, d.train)
    over = diffuse_field(d, labels, diffuse, viewer)
    return dict(
        direct_bits=k,
        sources_per_pixel=k + 1,
        source_bits=(k + 1) * int(np.prod(d.job.size)),
        area_counts=[pos, n - pos],
        sky_tiles=n - 2 * pos,
        units=UNIT,
        nominal=nom,
        expected=avg,
        overcast=over,
    )


def validate_bounds(d, proof, minimum):
    num, den = d.job.search.error.as_integer_ratio()
    for key in ("nominal", "expected"):
        b = proof[key]
        if (UNIT - min(b["hit_floor"])) * den > num * UNIT:
            raise Incompatible("The worst direct bit exceeds the error limit", [b])
        if b["min_ratio"] < d.job.search.contrast:
            raise Incompatible(
                "The worst direct contrast across replacement images is too low",
                [dict(channel=key, ratio=b["min_ratio"])],
            )
    if not np.isfinite(minimum) or minimum <= 1:
        raise ValueError("Choose a minimum overcast ratio greater than one")
    if proof["overcast"]["min_ratio"] < minimum:
        raise Incompatible(
            "The overcast picture lacks contrast across replacement images", [proof["overcast"]]
        )


def duplex(
    d,
    art,
    *,
    labels=None,
    limit=None,
    bridge=None,
    segments=4,
    diffuse=18000.0,
    viewer=10.0,
    minimum=1.5,
):
    """Compile arbitrary films plus an independent image for the specified sky."""
    if not d.job.binary:
        raise ValueError("Use a binary or dithered parent")
    if "assignment" in d.stats or "cloud" in d.stats:
        raise ValueError("Start with a plain directional parent")
    if labels is None:
        labels = layout(d, d.job.search.error if limit is None else limit, bridge, segments)
    elif limit is not None or bridge is not None:
        raise ValueError("Supply a saved mapping or request a new search")
    labels = validate(labels, *d.H.shape)
    proof = bounds(d, labels, diffuse, viewer)
    validate_bounds(d, proof, minimum)
    if isinstance(art, (str, Path)):
        with Image.open(art) as im:
            sky = read_image(im, d.job.size, "binary")
    else:
        sky = np.asarray(art)
    m = compile_mask(d.job, labels, sky)
    stats = d.stats.copy()
    result = Design(d.job, d.plate, m, d.H, d.train, stats)
    L = sky_screen(result, diffuse, viewer)
    counts = m.pixels(m.patterns.sum(1))
    if not np.array_equal(counts, np.take(proof["area_counts"], sky.astype(int))):
        raise ArithmeticError("Unbalanced pairing")
    _, mu = d.plate.mount.project(d.job.vectors)
    stats.update(
        mode="duplex",
        duplex=dict(mapping=labels.tolist(), bounds=proof, minimum=minimum),
        open_fraction=float(m.raster().mean()),
        cloud=dict(
            diffuse_lux=diffuse,
            viewer_lux=viewer,
            target=sky.tolist(),
            counts=counts.tolist(),
            luminance=L.tolist(),
            overcast=sky_metrics(L, sky),
        ),
    )
    for field, key, H in [("nominal", "frames", d.H), ("expected", "training_frames", d.train)]:
        stats[key] = report(d.job, d.plate, m, H, mu)
        stats[field] = quality(d.job, stats[key])
    stats["meets"] = stats["nominal"]["meets"] and stats["expected"]["meets"]
    if "score" in stats:
        stats["directional_parent_score"] = stats.pop("score")
    return result


def recheck(d):
    """Validate the signed codebook, recompute all extrema and re-encode."""
    props = d.stats["duplex"]
    labels = validate(props["mapping"], *d.H.shape)
    a = d.stats["cloud"]
    proof = bounds(d, labels, a["diffuse_lux"], a["viewer_lux"])
    validate_bounds(d, proof, props["minimum"])

    def compare(x, y):
        if isinstance(x, dict):
            return (
                isinstance(y, dict) and x.keys() == y.keys() and all(compare(x[k], y[k]) for k in x)
            )
        if isinstance(x, int) or (isinstance(x, list) and isinstance(x[0], int)):
            return x == y
        return np.shape(x) == np.shape(y) and np.allclose(x, y, rtol=1e-10, atol=1.0e-11)

    if not compare(proof, props["bounds"]):
        raise ValueError("Stored paired-code bounds disagree with the design")
    return compile_mask(d.job, labels, a["target"])


def questions(d, printed, command=None):
    """Independently ask the Rattle executable for each signed copy and margin."""
    k, n = d.H.shape
    info = d.stats["duplex"]
    labels = validate(info["mapping"], k, n)
    sky = d.stats["cloud"]
    source = np.column_stack((np.ravel(sky["target"]), d.job.y.T))
    if not np.all((source == 0) | (source == 1)):
        raise ValueError("The paired code requires binary inputs")
    words, first, inverse = np.unique(source, axis=0, return_index=True, return_inverse=True)
    table = _table(printed.raster(), d.plate.cells)
    bits = table[first]
    if not np.array_equal(bits[inverse.ravel()], table):
        raise ValueError("Repeated inputs have different printed codes")
    data = np.zeros((len(words), n, 4), dtype="<u4")
    # A positive wire uses input > 0. Its complement asks 0 <= input <= 0.
    data[:, :, 0] = labels < 0
    data[:, :, 1] = words[:, np.abs(labels)] * (labels >= 0)
    data[:, :, 2] = words[:, np.abs(labels)] * (labels < 0)
    count = int((labels > 0).sum())
    checks = [
        (1, int(row.sum()), int(n - count if word[0] else count), 0)
        for word, row in zip(words, bits)
    ]
    e, z = d.job.search.error.as_integer_ratio()
    ceiling = UNIT * e // z
    for H in (d.H, d.train):
        checks.extend((1, int(hit), UNIT, ceiling) for hit in exact_floor(H, labels))
    # This check covers the computed extrema and rounding. It does not
    # verify the diffuse quadrature or propagation producing the luminances.
    cloud = diffuse_field(d, labels, sky["diffuse_lux"], sky["viewer_lux"])
    w, u = float(cloud["weakest_white_cd"]).as_integer_ratio()
    b, v = float(cloud["strongest_black_cd"]).as_integer_ratio()
    r, t = float(info["minimum"]).as_integer_ratio()
    scale = 1 << 20
    while scale * w // u >= 2**32 and scale > 1:
        scale //= 2
    delivered = scale * w // u
    required = (scale * b * r + v * t - 1) // (v * t)
    if not 0 <= required <= delivered < 2**32:
        raise ValueError(
            "The worst sky comparison needs more rounding margin or different light units"
        )
    checks.append((1, required, delivered, (2**32 - 1) - required))
    if any(not a <= b <= a + c for _, a, b, c in checks):
        raise ValueError("An area, direct or overcast margin failed")
    stream = data.tobytes() + np.asarray(checks, dtype="<u4").tobytes()
    expected = np.r_[bits.ravel(), np.ones(len(checks), dtype=bool)].astype("<u8")
    receipt = dict(
        optimization="duplex",
        printed_tiles=int(table.size),
        unique_tiles=int(bits.size),
        area_tests=len(words),
        direct_tests=2 * k,
        quantum=UNIT,
        budget=ceiling,
        sky_tests=1,
        cd_scale=scale,
        sky_low=delivered,
        sky_required=required,
        program_sha256=sha256(stream).hexdigest(),
        expected_sha256=sha256(expected).hexdigest(),
    )
    if command is not None:
        result = subprocess.run(command, input=stream, capture_output=True, timeout=900, check=True)
        if result.stdout != expected.tobytes():
            raise ValueError("Rattle disagrees with the printed signed code or a margin")
        receipt.update(
            output_sha256=sha256(result.stdout).hexdigest(), verified_records=len(expected)
        )
    return receipt
