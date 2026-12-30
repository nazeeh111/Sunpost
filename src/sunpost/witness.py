"""An eighteen-cell observation strip for ten independent angular inputs.

Two reference cells flank sixteen balanced probes. Under a common linear
response a single capture determines the brightness of any of the 1024
histories. The interval reader allows one unannounced faulty strip cell.
All claims concern linear, unsaturated, spatially comparable cell averages.
"""

from dataclasses import replace
from itertools import combinations, product
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

# Five unused Walsh characters. Rows have an even number of negative signs,
# so neither equal nor antipodal pairs occur.
PARITY = np.array([v for v in product((1, -1), repeat=5) if np.prod(v) == 1], dtype=np.int64)
_FLIPS = np.array([1, 1, 1, 1, 1, 1, -1, -1, 1, -1])
PROBES = (
    np.column_stack([PARITY[:, i] * PARITY[:, j] for i, j in combinations(range(5), 2)]) * _FLIPS
)
STRIP = np.column_stack(
    (
        np.zeros(10, dtype=np.uint8),
        ((PROBES.T + 1) // 2).astype(np.uint8),
        np.ones(10, dtype=np.uint8),
    )
)
DESIGN = np.column_stack((np.ones(16, dtype=np.int64), PROBES))
for _v in (PARITY, PROBES, STRIP, DESIGN):
    _v.setflags(write=False)


def has_strip(d):
    return (
        len(d.frames) == 10
        and d.frames.shape[1] >= 2
        and d.frames.shape[2] == 18
        and np.array_equal(d.frames[:, -1, :], STRIP)
    )


def instrument(d):
    if len(d.frames) != 10 or d.frames.shape[2] != 18 or d.frames.shape[1] >= 256:
        raise ValueError(
            "The reference strip needs ten frames, 18 columns and room for another row"
        )
    if has_strip(d):
        raise ValueError("This design already ends in the reference row")
    return replace(
        d, frames=np.concatenate((d.frames, STRIP[:, None, :]), axis=1), instrumented=True
    )


def _operator(missing):
    """An exact left inverse times 80. Erase one interior reading or none."""
    M = 5 * DESIGN.T
    if missing is not None:
        M -= np.outer(DESIGN[missing], PARITY[missing] @ PARITY.T)
    return M


def _words():
    return np.array(list(product((0, 1), repeat=10)), dtype=np.int64)


def invariants():
    z = 2 * _words() - 1
    selectors = np.column_stack((np.ones(1024, dtype=np.int64), z))
    peak = 0
    full = 0
    for k in [None, *range(16)]:
        inv = _operator(k)
        if not np.array_equal(inv @ DESIGN, 80 * np.eye(11, dtype=np.int64)):
            raise ValueError("The reference operator is not a left inverse")
        if k is not None and np.any(inv[:, k]):
            raise ValueError("The discarded measurement still enters the inverse")
        if not np.all(abs(inv).sum(1) == 80):
            raise ValueError("Unexpected coefficient amplification")
        factor = int(np.max(abs(selectors @ inv).sum(1)))
        if k is None:
            full = factor
        peak = max(peak, factor)
    if (
        np.any(PARITY.T @ DESIGN)
        or np.any(PROBES.sum(0))
        or not np.all(PROBES.T @ PROBES == 16 * np.eye(10))
    ):
        raise ValueError("Bad Walsh code")
    gaps = [int(np.count_nonzero(a != b)) for a, b in combinations(PROBES.T, 2)]
    return dict(
        columns=10,
        balanced_rows=16,
        checks=2,
        minimum_distance=min(gaps),
        maximum_distance=max(gaps),
        gain_error_factor=2.0,
        history_error_factor=peak / 80,
        no_drop_factor=full / 80,
        words=len(z),
        inverse_checks=17,
        minimum_balanced_length=16,
    )


def _targets(frames):
    frames = np.asarray(frames)
    if frames.ndim != 3 or frames.shape[0] != 10 or not np.all((frames == 0) | (frames == 1)):
        raise ValueError("Expected ten binary images")
    return frames.astype(np.int64)


def _fit(values, tol, frames):
    # Candidates -1 and 16 erase one of the endpoints. All other candidates
    # discard an interior probe. The no-fault case is covered by each omission.
    y = values[1:-1]
    syndrome = PARITY.T @ y
    selections = np.vstack(
        (
            np.zeros((1, 10), int),
            np.ones((1, 10), int),
            np.eye(10, dtype=int),
            1 - np.eye(10, dtype=int),
            frames.reshape(10, -1).T,
        )
    )
    queries = np.column_stack((np.ones(len(selections), dtype=np.int64), 2 * selections - 1))
    for i in range(-1, 17):
        interior = 0 <= i < 16
        if interior:
            # Difference of two signed parity sums cancels the bad probe.
            # The signs differ on exactly eight of the other rows.
            if np.ptp(syndrome * PARITY[i]) > 16 * tol:
                continue
        elif np.max(abs(syndrome)) > 16 * tol:
            continue
        M = _operator(i if interior else None)
        coefficients = (M @ y) / 80.0
        weights = 2 * coefficients[1:]
        if min(weights) < -2 * tol:
            continue
        pred = queries @ coefficients
        err = abs(queries @ M).sum(1) * (tol / 80)
        lower = np.maximum(0, pred - err)
        upper = pred + err
        begin, end = 0, 1
        if i != -1:
            lower[begin] = max(lower[begin], values[0] - tol)
            upper[begin] = min(upper[begin], values[0] + tol)
        if i != 16:
            lower[end] = max(lower[end], values[-1] - tol)
            upper[end] = min(upper[end], values[-1] + tol)
        if np.any(lower > upper) or lower[begin] > upper[end]:
            continue
        weakest = np.maximum(lower[2:12], lower[begin] + np.maximum(0, weights - 2 * tol))
        strongest = np.minimum(upper[12:22], upper[end] - np.maximum(0, weights - 2 * tol))
        if np.any(strongest < 0) or np.any(weakest > upper[end]):
            continue
        yield i + 1, weights, weakest, strongest, pred[22:], lower[22:], upper[22:]


def decode(values, epsilon, frames, *, observed=None):
    """Infer the dominant clock slot only if all admissible estimates separate it.

    No confidence claim is made when the measurement budget, one-fault model
    or spatially uniform affine response do not hold. For a whole measured
    screen, all the artwork pixels are held out of calibration.
    """
    frames = _targets(frames)
    values = np.asarray(values, dtype=float)
    if values.shape != (18,) or not np.isfinite(values).all() or np.max(abs(values)) > 1e12:
        raise ValueError("Supply 18 finite, linear readings in order, dark to full")
    if not np.isfinite(epsilon) or not 0 <= epsilon <= 1e12:
        raise ValueError("Supply a finite nonnegative absolute reading error")
    tol = float(epsilon) + 1e-11 * max(1.0, float(np.max(abs(values))))
    threshold = (values[0] + values[-1]) * 0.5
    mismatches = np.count_nonzero(STRIP[:, 1:-1] != (values[1:-1] > threshold), axis=1)
    nearest = int(np.argmin(mismatches))
    hard = nearest + 1 if mismatches[nearest] <= 3 and values[-1] > values[0] else None
    base = dict(
        epsilon=float(epsilon),
        threshold_bit_errors=mismatches.tolist(),
        nearest_binary_slot=hard,
        slot=None,
        held_out=None,
    )
    estimates = list(_fit(values, tol, frames))
    if not estimates:
        return dict(base, status="inconsistent", possible_omissions=[])
    ids, w, weak, strong, raw, a, b = map(np.asarray, zip(*estimates))
    lower = np.min(weak, axis=0)
    upper = np.max(strong, axis=0)
    gain_low = np.maximum(np.min(w, axis=0) - 2 * tol, 0)
    gain_high = np.max(w, axis=0) + 2 * tol
    candidates = np.flatnonzero(lower > upper)
    predicted = np.median(raw, axis=0)
    low = np.min(a, axis=0)
    high = np.max(b, axis=0)
    base.update(
        possible_omissions=(ids + 1).tolist(),
        gain_min=gain_low,
        gain_max=gain_high,
        possible_prediction_width=float(np.max(high - low)),
        minimum_white=lower,
        maximum_dark=upper,
    )
    if observed is not None:
        obs = np.asarray(observed, dtype=float)
        if obs.shape != frames.shape[1:] or not np.isfinite(obs).all():
            raise ValueError("Check the held-out image dimensions and linear readings")
        # Each artwork reading has its own epsilon in addition to uncertainty
        # propagated from the reference strip. One common omission must fit.
        ok = (obs.ravel() >= a - tol) & (obs.ravel() <= b + tol)
        count = np.sum(~ok, axis=1)
        base["held_out"] = dict(
            pixels=obs.size,
            min_inconsistent_pixels=int(count.min()),
            max_abs_residual=float(np.max(abs(obs.ravel() - predicted))),
            mean_abs_residual=float(np.mean(abs(obs.ravel() - predicted))),
        )
        if count.min() > 0:
            return dict(base, status="spatial mismatch")
    if len(candidates) != 1:
        return dict(base, status="unresolved")
    k = int(candidates[0])
    base["slot"] = k + 1
    base["contrast_floor"] = float(lower[k] / upper[k]) if upper[k] > 0 else None
    base["minimum_gap"] = float(lower[k] - upper[k])
    return dict(base, status="separated")


def light_samples(image, shape, corners=None, *, linear=False, side=48):
    """Area-sample each physical pixel of a contact-screen image.

    Corners are [x,y] pixel boundaries of the active rectangle in top-left,
    top-right, bottom-right, bottom-left order. The frame is rectified
    before averaging. The input must already show the receiver side.
    """
    from scipy.ndimage import map_coordinates

    h, w = shape
    if type(side) is not int or not 8 <= side <= 128:
        raise ValueError("Use 8–128 samples along each axis")
    pic = ImageOps.exif_transpose(image)
    if pic.mode in ("I;16", "I;16B", "I;16L"):
        if not linear:
            raise ValueError("Use --linear for a 16-bit grayscale image")
        a = np.asarray(pic, dtype=float) / 65535
    else:
        if pic.mode not in ("L", "RGB", "RGBA", "P") or "transparency" in pic.info:
            raise ValueError("Use opaque 8-bit sRGB or 16-bit linear grayscale")
        if pic.mode == "RGBA" and pic.getchannel("A").getextrema() != (255, 255):
            raise ValueError("Use an opaque image")
        rgb = np.asarray(pic.convert("RGB"), float) / 255
        if not linear:
            rgb = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        a = rgb @ np.array([0.2126, 0.7152, 0.0722])
    if corners is None:
        corners = [[0, 0], [pic.width, 0], [pic.width, pic.height], [0, pic.height]]
    C = np.asarray(corners, float)
    if (
        C.shape != (4, 2)
        or not np.isfinite(C).all()
        or np.any(C < 0)
        or np.any(C > [pic.width, pic.height])
    ):
        raise ValueError("Give four active-field corners inside the picture")
    edges = np.roll(C, -1, axis=0) - C
    turn = edges[:, 0] * np.roll(edges[:, 1], -1) - edges[:, 1] * np.roll(edges[:, 0], -1)
    if np.any(turn <= 0) or np.any(np.linalg.norm(edges, axis=1) < np.array([w, h, w, h]) * 8):
        raise ValueError("Check corner order or supply more image resolution")
    matrix = []
    for (x, y), (u, v) in zip([[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]], C):
        matrix.extend(((x, y, 1, 0, 0, 0, -x * u, -y * u), (0, 0, 0, x, y, 1, -x * v, -y * v)))
    try:
        params = np.linalg.solve(matrix, C.ravel())
    except np.linalg.LinAlgError as exc:
        raise ValueError("Image transform is singular") from exc
    g = np.r_[params, 1].reshape(3, 3)
    output = []
    clips = 0
    for j in range(h):
        x, y = np.meshgrid((np.arange(w * side) + 0.5) / side, j + (np.arange(side) + 0.5) / side)
        q = g @ np.stack([x.ravel(), y.ravel(), np.ones(x.size)])
        if q[2].min() <= 0:
            raise ValueError("Image transform crosses a singularity")
        coords = q[1::-1] / q[2] - 0.5
        samples = map_coordinates(a, coords, order=1, mode="nearest")
        clipped = map_coordinates(
            ((a < 1e-10) | (a > 1 - 1e-10)).astype(float), coords, order=0, mode="nearest"
        )
        clips += int(clipped.sum())
        output.append(samples.reshape(side, w, side).mean((0, 2)))
    return np.array(output), clips / (side * side * w * h)


def read_image(d, path, epsilon, corners=None, linear=False):
    if not d.instrumented or not has_strip(d):
        raise ValueError("Use an instrumented Meridian plate for image measurements")
    with Image.open(Path(path)) as img:
        out, clips = light_samples(img, d.frames.shape[1:], corners, linear=linear)
    report = decode(out[-1], epsilon, d.frames[:, :-1, :], observed=out[:-1])
    report.update(extreme_sample_fraction=clips, reference_row=out[-1])
    if clips > 0:
        report.update(status="clipping risk", slot=None)
    return report
