"""A second use for the angularly averaged background.

At fixed clear area per pixel, assign the permitted openings where they do
the most good in direct light. A separate picture, or a uniform gray field,
then appears in the diffuse limit. No active parts.
"""

from math import pi
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates
from scipy.signal import fftconvolve

from .decisions import costs
from .design import Design
from .encode import Mask, quality, report
from .fabricate import layout
from .project import read_image


def quota_matrix(target, dark, bright, m):
    if not 0 <= dark <= bright <= 1:
        raise ValueError("Require 0 <= dark <= bright <= 1")
    return np.rint((dark + (bright - dark) * target) * m * m).astype(np.int64)


def quota_code(j, H, target, dark, bright, *, nominal=None, limit=None):
    """Optimize fixed-count mask words. Optionally project each quota into a
    contiguous interval that keeps *every* direct bit within its error limit.
    This is exact within the sorted prefixes. It need not find every feasible word.
    """
    if not j.binary:
        raise ValueError("The diffuse code requires binary or dithered sunlight targets")
    if target.shape != j.targets.shape[1:] or not np.all((target >= 0) & (target <= 1)):
        raise ValueError("Bad diffuse target")
    m = round(np.sqrt(H.shape[1]))
    quota = quota_matrix(target, dark, bright, m)
    words, index = np.unique(np.column_stack((j.y.T, quota.ravel())), axis=0, return_inverse=True)
    lit, unlit, _, _, _ = costs(H, words[:, :-1], 0)
    # Clear the highest-benefit tiles. Stable order makes ties reproducible.
    order = np.argsort(unlit - lit, axis=1, kind="stable")
    rank = np.empty_like(order)
    np.put_along_axis(rank, order, np.broadcast_to(np.arange(m * m), rank.shape), axis=1)
    requested = words[:, -1].astype(np.int64)
    if limit is not None:
        if not 0 < limit < 0.5:
            raise ValueError("The pointwise direct tolerance must be in (0,0.5)")
        # Every row is monotone in the number of opened tiles. Intersect all
        # lower bounds for bright frames and all upper bounds for dark frames.
        lower = np.zeros(len(words), dtype=np.int64)
        upper = np.full(len(words), m * m, dtype=np.int64)
        responses = H if nominal is None else np.concatenate([H, nominal])
        for i, h in enumerate(responses):
            cdf = h[order].cumsum(axis=1)
            on = words[:, i % len(H)] == 1
            lower[on] = np.maximum(lower[on], 1 + (cdf[on] < 1 - limit).sum(axis=1))
            upper[~on] = np.minimum(upper[~on], (cdf[~on] <= limit).sum(axis=1))
        if (lower > upper).any():
            n = int((lower > upper).sum())
            raise ValueError(
                f"{n} histories have no eligible prefix. Try a different plate or diffuse limit"
            )
        requested = np.clip(requested, lower, upper)
    return Mask(rank < requested[:, None], index.reshape(target.shape))


def _sky_norm(basis, kind):
    if kind == "uniform":
        return 1.0
    # Uniform projected hemisphere quadrature, averaged over the plate normal.
    u = (np.arange(120) + 0.5) / 120
    a = (np.arange(360) + 0.5) * np.pi / 180
    alt = np.sqrt(u)[:, None] * (basis[0, 2] * np.cos(a) + basis[1, 2] * np.sin(a))
    alt += np.sqrt(1 - u)[:, None] * basis[2, 2]
    return np.mean(np.where(alt >= 0, 1 + 2 * alt, 0))


def irradiance(d, kind="overcast", samples=5, pupil_order=2):
    """Rear irradiance / infinite all-sky irradiance, before the rear film.

    Sum finite-square view factors on a subpixel grid by linear convolution.
    Bilinear interpolation gives intensity at every rear tile center. A point
    below the horizon has zero radiance for 'overcast'. 'uniform' uses the
    full incident hemisphere. Dark-film leakage is conservatively unvignetted.
    """
    if samples < 1 or pupil_order < 1 or kind not in ["overcast", "uniform"]:
        raise ValueError("Invalid sky quadrature")
    j, p = d.job, d.plate
    L = layout(d)
    w, h = j.size
    g = samples
    unit = p.pitch / g
    basis = p.mount.basis()
    norm = _sky_norm(basis, kind)
    # Impulses on the front at grid positions i*g,j*g. Their offset from the
    # first sample is included in the kernel. Evaluate via linear convolution.
    nx, ny = (L.nx - 1) * g + 1, (L.ny - 1) * g + 1
    field = np.zeros((ny, nx))
    field[::g, ::g] = 1
    ix = (np.arange(1 - nx, nx) + 0.5) * unit - p.pitch / 2 - p.offset[0]
    iy = (np.arange(1 - ny, ny) + 0.5) * unit - p.pitch / 2 - p.offset[1]
    x, y = np.meshgrid(ix, iy)
    z = p.gap
    kernel = np.zeros_like(x)
    t, weights = np.polynomial.legendre.leggauss(pupil_order)
    for i, a in enumerate(t):
        for k, b in enumerate(t):
            X, Y = x - a * p.aperture / 2, y - b * p.aperture / 2
            r2 = X**2 + Y**2 + z * z
            f = z * z / (pi * r2 * r2)
            if kind == "overcast":
                above = (z * basis[2, 2] - X * basis[0, 2] - Y * basis[1, 2]) / np.sqrt(r2)
                f *= np.where(above >= 0, 1 + 2 * above, 0) / norm
            kernel += weights[i] * weights[k] * p.aperture**2 / 4 * f
    response = fftconvolve(field, kernel, mode="full")
    m = p.cells

    def axis(n, pad, origin):
        return (np.arange(n * m) + 0.5) * g / m + pad * g - 0.5 + origin - 1

    coords = np.meshgrid(axis(w, L.pad[0], nx), axis(h, L.pad[1], ny))
    view = map_coordinates(response, coords[::-1], order=1)
    return j.light.black + (j.light.clear - j.light.black) * view


def sky_screen(d, diffuse, viewer, kind="overcast", samples=5, pupil_order=2):
    p, j = d.plate, d.job
    light = j.light
    if not (np.isfinite([diffuse, viewer]).all() and min(diffuse, viewer) >= 0):
        raise ValueError("Illuminance must be finite and nonnegative")
    incoming = irradiance(d, kind, samples, pupil_order)
    E = diffuse * incoming * (light.black + (light.clear - light.black) * d.mask.raster())
    h, w = j.targets.shape[1:]
    return (
        light.transmit * E.reshape(h, p.cells, w, p.cells).mean(axis=(1, 3))
        + light.reflect * viewer
    ) / pi


def sky_metrics(L, target):
    pos = target >= 0.5
    r = dict(min_cd=float(L.min()), max_cd=float(L.max()), contrast=None, worst_ratio=None)
    if pos.any() and not pos.all():
        r.update(
            contrast=float(L[pos].mean() / max(L[~pos].mean(), 1e-12)),
            worst_ratio=float(L[pos].min() / max(L[~pos].max(), 1e-12)),
        )
    return r


def cloud(d, art, *, dark=0.24, bright=0.68, diffuse=18000.0, viewer=25.0, limit=0.09):
    """Recompile the mask at fixed geometry, adding an angle-average picture."""
    if "assignment" in d.stats or "duplex" in d.stats:
        raise ValueError(
            "Adding a still requires free tile choices. Use a normal directional parent"
        )
    j = d.job
    if isinstance(art, (str, Path)):
        with Image.open(art) as im:
            target = read_image(im, j.size, "binary")
    else:
        target = np.asarray(art, dtype=float)
    mask = quota_code(j, d.train, target, dark, bright, nominal=d.H, limit=limit)
    counts = mask.pixels(mask.patterns.sum(axis=1))
    moved = int(np.sum(counts != quota_matrix(target, dark, bright, d.plate.cells)))
    stats = d.stats.copy()
    result = Design(j, d.plate, mask, d.H, d.train, stats)
    _, mu = d.plate.mount.project(j.vectors)
    rows = report(j, d.plate, mask, d.H, mu)
    training = report(j, d.plate, mask, d.train, mu)
    a, b = quality(j, rows), quality(j, training)
    L = sky_screen(result, diffuse, viewer)
    uniform = sky_screen(result, diffuse, viewer, "uniform")
    stats.update(
        nominal=a,
        expected=b,
        frames=rows,
        training_frames=training,
        meets=a["meets"] and b["meets"],
        open_fraction=float(mask.raster().mean()),
        cloud=dict(
            dark=dark,
            bright=bright,
            diffuse_lux=diffuse,
            viewer_lux=viewer,
            limit=limit,
            counts=counts.tolist(),
            adjusted_pixels=moved,
            target=target.tolist(),
            luminance=L.tolist(),
            overcast=sky_metrics(L, target),
            uniform=sky_metrics(uniform, target),
        ),
    )
    # Geometry was inherited from the directional search. Its objective value
    # would be misleading if carried over as the score of this constrained solution.
    stats["directional_parent_score"] = stats.pop("score", stats.get("directional_parent_score"))
    return result
