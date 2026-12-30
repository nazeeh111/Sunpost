"""Read the refracting slab. Finite solar disk, finite pupil and trapezoids.

The fast image uses geometric ray powers. The separate miss bound and
independent wave propagation quantify where this approximation is reasonable.
"""

from math import pi

import numpy as np

from .optics import Lighting

# Vacuum nanometres, index, assumed fraction of luminous power.
# PMMA samples from Sultanova et al. 2012, table 1, doi:10.1088/1742-6596/398/1/012030.
PMMA = ((486.1, 1.4973, 0.10), (546.1, 1.4934, 0.65), (632.8, 1.4890, 0.25))
SUNNY = Lighting(direct_lux=85000, diffuse_lux=9000, viewer_lux=10, optical_density=4.2)


def spectrum(cfg):
    n, m = cfg.index_ppm
    if n <= 1489000 and m >= 1497300:
        return PMMA
    return ((550.0, (n + m) / 2e6, 1.0),)


def entrance(mu, index):
    """One bare interface. Assume an index-matched diffusing receiver."""
    mu = np.clip(np.asarray(mu, dtype=float), 0, 1)
    if index == 1:
        return np.ones_like(mu)
    k = np.sqrt(index * index - 1 + mu * mu)
    s = (mu - k) / (mu + k)
    p = (index**2 * mu - k) / (index**2 * mu + k)
    return 1 - 0.5 * (s * s + p * p)


def _integral(a, b):
    """Mean of the positive part of a line segment with ordinates a, b."""
    pos = np.maximum(np.maximum(a, b), 0)
    neg = np.minimum(np.minimum(a, b), 0)
    mixed = (pos > 0) & (neg < 0)
    return np.where(
        mixed,
        0.5 * pos * pos / np.where(mixed, pos - neg, 1),
        0.5 * (np.maximum(0, a) + np.maximum(0, b)),
    )


def footprints(cell, centres, *, half_um=None):
    """Exact geometric overlap of an axis-aligned rectangle with every window."""
    xy = np.asarray(centres, dtype=float)
    a, b = half_um if half_um is not None else cell.half_um
    if xy.shape[-1:] != (2,) or not np.isfinite(xy).all() or min(a, b) <= 0:
        raise ValueError("Supply finite pupil positions and positive half sizes")
    x, y = xy[..., 0], xy[..., 1]
    extent = cell.extent_um[1]
    out = []
    for sign in (1, -1):
        lo = np.clip(sign * y - b, 0, extent)
        hi = np.clip(sign * y + b, 0, extent)
        last = None
        for c, s in cell.boundaries():
            u = (c + s * lo) / 1000 - x
            v = (c + s * hi) / 1000 - x
            area = (_integral(u + a, v + a) - _integral(u - a, v - a)) * (hi - lo) / (4 * a * b)
            if last is not None:
                out.append(np.maximum(0, area - last))
            last = area
    a = np.stack(out, axis=-1)
    if np.any(a.sum(-1) > 1 + 2e-10):
        raise ArithmeticError("Overlapping annual windows")
    return np.minimum(a, 1)


def disk(vectors, radii, order=2):
    """Uniform solid-angle cap quadrature in a local orthonormal frame."""
    v = np.asarray(vectors, float).reshape(-1, 3)
    rad = np.deg2rad(np.broadcast_to(radii, (len(v),)))
    if not np.allclose(np.linalg.norm(v, axis=1), 1) or not np.all((rad >= 0) & (rad < 0.04)):
        raise ValueError("Use unit vectors and angular radii under two degrees")
    if type(order) is not int or not 1 <= order <= 20:
        raise ValueError("Choose a disk order from 1 to 20")
    ref = np.zeros_like(v)
    ref[np.arange(len(v)), np.argmin(abs(v), axis=1)] = 1
    u = np.cross(v, ref)
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    w = np.cross(v, u)
    x, weights = np.polynomial.legendre.leggauss(order)
    phases = (np.arange(order * 4) + 0.5) * pi / (2 * order)
    ring = (
        u[:, None, :] * np.cos(phases)[None, :, None]
        + w[:, None, :] * np.sin(phases)[None, :, None]
    )
    angle = 1 - (1 - x[None, :]) * np.sin(0.5 * rad[:, None]) ** 2
    r = (
        angle[:, :, None, None] * v[:, None, None, :]
        + np.sqrt(np.maximum(0, 1 - angle**2))[:, :, None, None] * ring[:, None, :, :]
    )
    return r.reshape(len(v), -1, 3), np.repeat(weights, 4 * order) / (8 * order)


def direct(
    cfg, cell, vectors, radii, *, order=2, shift_um=(0.0, 0.0), thickness_um=None, bands=None
):
    """Relative direct signal for every slot, cosine × transmission and spot centre.

    Vectors point toward the Sun in east, north, up coordinates.
    Require the single-pupil isolation construction. Only one pass through
    the stock is modeled. Fractional area of an aperture measures flux.
    """
    if not cfg.isolated:
        raise ValueError("The ray viewer needs a design with all-sky neighbour isolation")
    directions, weights = disk(vectors, radii, order)
    t = cfg.thickness_um if thickness_um is None else thickness_um
    sh = np.asarray(shift_um, float)
    if not np.isfinite(t) or t <= 0 or sh.shape != (2,) or not np.isfinite(sh).all():
        raise ValueError("Use finite thickness and a two-coordinate alignment")
    mu = directions[..., 2]
    if np.any(mu <= 0):
        raise ValueError("The Sun must be entirely above the horizon")
    hit = 0.0
    distance = 0.0
    flux = 0.0
    for _, n, weight in spectrum(cfg) if bands is None else bands:
        factor = weight * weights[None, :] * mu * entrance(mu, n)
        k = np.sqrt(n * n - 1 + mu * mu)
        pos = -t * directions[..., :2] / k[..., None] + sh
        hit = hit + np.sum(factor[..., None] * footprints(cell, pos), axis=1)
        distance = distance + np.sum(factor[..., None] * pos, axis=1)
        flux = flux + factor.sum(1)
    return hit / flux[:, None], flux, distance / flux[:, None]


def areas(cell):
    """Openness per slot relative to a complete pixel."""
    w, h = cell.pitch_um
    p = np.array(cell.trapezoids(), dtype=float) * 0.001
    return 0.5 * (p[:, 1, 0] - p[:, 0, 0] + p[:, 2, 0] - p[:, 3, 0]) * abs(p[:, 2, 1]) / (w * h)


def sky(cfg, cell, order=18, pupil_order=3):
    """Uniform sky radiance incident on a level entrance face.

    Change variables from entrance direction cosines (uniform over the
    unit disk) to position inside each window, then average over the pupil.
    """
    if not cfg.isolated:
        raise ValueError("Finite single-pupil sky integral requires all-sky isolation")
    v, w = np.polynomial.legendre.leggauss(order)
    p, a = np.polynomial.legendre.leggauss(pupil_order)
    z = cfg.thickness_um
    H = cell.extent_um[1] / z
    y = (v[:, None] + 1) * H / 2
    cuts = [(c / z + s * y) * 0.001 for c, s in cell.boundaries()]
    # Signed symmetry in y is exact for this illumination.
    ins = []
    transmission = 0.0
    for _, n, wt in spectrum(cfg):
        # intensity integral 2 µ dµ over the upper hemisphere
        mu = (v + 1) / 2
        transmission += wt * float(np.dot(w, mu * entrance(mu, n)))
    for left, r in zip(cuts, cuts[1:]):
        x = 0.5 * ((v[None, :] + 1) * (r - left)) + left
        xyweight = (r - left) * H / 4 * w[None, :] * w[:, None]
        contribution = 0.0
        for i, nx in enumerate(p):
            for j, ny in enumerate(p):
                r2 = (x - nx * cell.half_um[0] / z) ** 2 + (y - ny * cell.half_um[1] / z) ** 2
                for _, n, wt in spectrum(cfg):
                    mu2 = 1 - n * n * r2 / (1 + r2)
                    T = entrance(np.sqrt(np.maximum(0, mu2)), n)
                    density = np.where(mu2 > 0, T * n * n / (pi * (1 + r2) ** 2), 0.0)
                    contribution += a[i] * a[j] * wt * float(np.sum(xyweight * density)) * 0.25
        ins.append(contribution)
    result = np.array(ins + ins)
    if result.sum() > transmission + 1e-4:
        raise ArithmeticError("Sky energy budget exceeded. Refine the quadrature")
    return result, transmission


def screen(cfg, cell, frames, hit, incidence, *, light=SUNNY, sky_values=None):
    """Pixel-averaged luminance, cd/m². Opaque ink still transmits a pedestal."""
    patterns = np.asarray(frames, float)
    if patterns.ndim != 3 or len(patterns) != 2 * len(cfg.minutes):
        raise ValueError("Supply the full northern and southern movies")
    flat = patterns.reshape(len(patterns), -1)
    b = light.black
    c = light.clear - b
    f = cell.fill
    grey = b + c * (areas(cell) @ flat)
    sky_in, sky_total = sky(cfg, cell) if sky_values is None else sky_values
    background = light.diffuse_lux * (
        sky_total * b * grey + c * f * (sky_total * b + c * (sky_in @ flat))
    )
    direct = light.direct_lux * np.asarray(incidence).reshape(-1, 1)
    throughput = direct * (b * grey + c * f * (b + c * (np.atleast_2d(hit) @ flat)))
    power = (light.transmit * (throughput + background) + light.viewer_lux * light.reflect) / pi
    return power.reshape(-1, *patterns.shape[1:])


def contrast_budget(cfg, cell, geometric, spill, light=SUNNY, ratio=3.0):
    """Sufficient conditions for ANY binary history in uniform direct light.

    Treat all diffuse background as going to the darkest pixel and none
    to white. Incident radiance by direction and wavelength must repeat
    across the plate. Angular isotropy and uniform phases are unnecessary.
    """
    if ratio <= 1:
        raise ValueError("Request contrast above 1")
    mu = geometric["min_cos_ppb"] / 1e9
    n = cfg.index_ppm[1] / 1e6
    # A lossless bare interface, both polarizations at least 1 - Rs.
    k = np.sqrt(n * n - 1 + mu * mu)
    entry = 1 - ((k - mu) / (k + mu)) ** 2
    e = spill["miss_ppb"] / 1e9
    # All apertures must have the same as-built size.
    a, b = cell.half_um
    err = cfg.source_edge_um
    fill = 4 * (a - err) * (b - err) / np.prod(cell.pitch_um)
    clear = light.clear
    black = light.black
    diff = clear - black
    # Divide numerator and denominator by the as-built fill, then
    # pessimistically charge the largest possible black leakage per hole.
    leakage = black * clear / fill
    dark = leakage + diff * (black + diff * e)
    bright = diff * diff * (1 - e)
    sky_ceil = leakage + diff * clear
    allowance = light.direct_lux * mu * entry * (bright / ratio - dark)
    margin = allowance - sky_ceil * light.diffuse_lux
    return dict(
        contrast=ratio,
        normal_direct_lux=light.direct_lux,
        min_incidence_cos=mu,
        minimum_entry=entry,
        minimum_fill=fill,
        max_diffuse_lux_with_zero_viewer=allowance / sky_ceil,
        max_viewer_lux_at_given_diffuse=(
            float(margin * light.transmit * fill / light.reflect) if light.reflect > 0 else None
        ),
        diffuse_lux=light.diffuse_lux,
        passes=bool(
            light.direct_lux > 0
            and margin >= 0
            and light.viewer_lux * light.reflect <= margin * light.transmit * fill
        ),
    )
