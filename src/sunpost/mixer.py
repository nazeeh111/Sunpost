"""Optional square mirror wells between the contact diffuser and an exit screen.

A Lambertian point source sends h²/[π(h²+x²+y²)²] per unit area onto the
parallel plane. Write this as the exponential mixture of a product of two
unit-normalized Gaussians. Folding square mirrors is then one-dimensional.
See docs/screen.md. All photometry here is a model, including wall losses.
"""

from dataclasses import asdict, dataclass
from math import pi

import numpy as np
from scipy.special import erf

from .encode import metrics


@dataclass(frozen=True)
class Mixer:
    # Each wall occupies two half-widths, expressed in rear mask tiles.
    height: float
    rim: int = 1
    reflectance: float = 0.92
    exit_transmit: float = 0.65

    def __post_init__(self):
        if not np.isfinite(self.height) or self.height <= 0:
            raise ValueError("A positive well depth is required")
        if not 0 <= self.reflectance <= 1 or not 0 < self.exit_transmit <= 1:
            raise ValueError("Mirror reflectance and exit screen transmission must be fractions")
        if type(self.rim) is not int or self.rim < 1:
            raise ValueError("Use a positive whole number of tiles for the half wall")

    def clear(self, p):
        count = p.cells - 2 * self.rim
        if count < 2:
            raise ValueError("The wall covers the clear part of the pixel")
        return count

    def width(self, p):
        return self.clear(p) * p.feature

    def dimensions(self, p):
        return dict(
            **asdict(self),
            wall_mm=self.rim * 2 * p.feature,
            clear_mm=self.width(p),
            depth_over_clear=self.height / self.width(p),
        )


def quadrature(order):
    """Integrate exp(-t) on a log grid. Omitted mass is below 8e-10."""
    if type(order) is not int or order < 2:
        raise ValueError("Use at least two Gauss nodes per subinterval")
    lo, hi = np.linspace(-21, np.log(32), 14)[:-1], np.linspace(-21, np.log(32), 14)[1:]
    x, w = np.polynomial.legendre.leggauss(order)
    h = (hi - lo)[:, None] / 2
    t = np.exp(lo[:, None] + h * (1 + x))
    return t.ravel(), (h * w * t * np.exp(-t)).ravel()


def axial(n, depth_tiles, reflectance, images, order):
    """Return P[r, output, input] and normalized-depth quadrature weights.

    Coordinates here are in tiles. Adjacent images reverse the output grid.
    A second finite difference integrates both the uniform input tile and
    the acceptance interval exactly, conditional on the quadrature node.
    """
    if min(n, images) < 1 or not 0 <= reflectance <= 1 or depth_tiles <= 0:
        raise ValueError("Bad mirror geometry or reflection count")
    t, w = quadrature(order)
    beta = np.sqrt(t)[:, None] / depth_tiles
    x = np.arange(0, (images + 1) * n + 1)
    bx = x * beta
    J = 0.5 * (x * erf(bx) + np.exp(-bx * bx) / (np.sqrt(pi) * beta))
    # J is even, so the central term uses J(-1) = J(1).
    bins = np.maximum(0, np.diff(np.column_stack([J[:, 1], J]), n=2, axis=1))
    bins[bx[:, :-1] - beta > 8] = 0
    k = np.arange(n)
    P = np.zeros((len(t), n, n))
    for i in range(-images, images + 1):
        obs = i * n + (n - k - 1 if i % 2 else k)
        P += reflectance ** abs(i) * bins[:, abs(obs[:, None] - k[None, :])]
    return P, w


def transport(plate, mixer, images=24, order=6, *, matrix=True):
    """Tile-integrated energy transfer and the worst analytic image-tail bound."""
    n = mixer.clear(plate)
    ratio = mixer.height / mixer.width(plate)
    if matrix and n > 64:
        raise ValueError("Use energy-only mode above 64 clear tiles per axis")
    P, w = axial(n, ratio * n, mixer.reflectance, images, order)
    if matrix:
        # The same scale mixture is shared by x and y. Independent draws
        # would give the wrong oblique tail.
        V = P.reshape(len(w), -1)
        H = ((V.T * w) @ V).reshape(n, n, n, n).transpose(0, 2, 1, 3).reshape(n * n, n * n)
    else:
        V = P.sum(axis=1)
        H = ((V.T * w) @ V).reshape(n * n)
    tail = mixer.reflectance ** (images + 1) * ratio**2 / (ratio**2 + images * images)
    return H, tail


def entry(d, *, expected=False):
    """Per-tile cd/m² before the rear ink multiplier. Excludes viewer light."""
    j, p = d.job, d.plate
    light = j.light
    mu = p.mount.project(j.vectors)[1]
    H = d.train if expected else d.H
    b, delta = light.black, light.clear - light.black
    D = light.direct_lux * mu[:, None]
    return (
        light.transmit
        / pi
        * (D * (b + delta * p.fill * p.cells**2 * H) + light.diffuse_lux * (b + delta * p.fill))
    )


def contact(d, index, pixel, *, expected=False):
    """One tile map for the contact screen before viewer-side reflection."""
    p, j = d.plate, d.job
    if not 0 <= index < len(j.events):
        raise ValueError("Bad frame index")
    x, y = pixel
    if not 0 <= x < j.size[0] or not 0 <= y < j.size[1]:
        raise ValueError("Pixel is outside the image")
    film = d.mask.patterns[d.mask.index[y, x]]
    f = j.light.black + (j.light.clear - j.light.black) * film
    return (entry(d, expected=expected)[index] * f).reshape(p.cells, p.cells)


def center(p, mixer, grid):
    a = mixer.rim
    return grid[..., a : p.cells - a, a : p.cells - a]


def exit_map(p, mixer, K, incoming):
    """Zero signal on the wall tips. A separate uniform ambient term is optional."""
    inside = center(p, mixer, incoming)
    L = np.zeros((p.cells, p.cells), dtype=float)
    center(p, mixer, L)[:] = mixer.exit_transmit * (K @ inside.ravel()).reshape(inside.shape)
    return L


def verdict(d, mixer, coupling, *, expected=False, shift=(0.0, 0.0)):
    """Reweight each address for clipping and wall loss.

    A lateral displacement up to half the wall width stays within the same
    input pixel. Treat each input tile as a uniformly emitting Lambertian patch.
    """
    p, j = d.plate, d.job
    light = j.light
    if mixer.exit_transmit + light.reflect > 1:
        raise ValueError("Exit transmission plus the assumed screen reflection exceeds one")
    clear = mixer.clear(p)
    gain = np.zeros((p.cells, p.cells))
    center(p, mixer, gain)[:] = coupling.reshape(clear, clear) * mixer.exit_transmit
    for axis, delta in enumerate(shift[::-1]):
        amount = abs(float(delta)) / p.feature
        if not np.isfinite(amount) or amount > mixer.rim + 1e-10:
            raise ValueError("Grid shift exceeds a half wall. Neighboring cells may leak")
        move = int(np.floor(amount))
        sign = 1 if delta > 0 else -1
        f = amount - move
        gain = (1 - f) * np.roll(gain, sign * move, axis) + f * np.roll(
            gain, sign * (move + 1), axis
        )
    A = entry(d, expected=expected) / p.cells**2
    B = light.black + (light.clear - light.black) * d.mask.patterns
    base = d.mask.pixels(A @ B.T)
    mixed = d.mask.pixels((A * gain.ravel()) @ B.T)
    room = light.viewer_lux * light.reflect / pi
    H = d.train if expected else d.H
    weighted = H * gain.ravel()
    normal = weighted.sum(1)
    if normal.min() <= 0:
        raise ValueError("No direct beam reaches this screen at one or more events")
    T = d.mask.pixels((weighted / normal[:, None]) @ d.mask.patterns.T)
    frames = [metrics(y, t, u + room) for y, t, u in zip(j.targets, T, mixed)]
    ratios = []
    bright = []
    contrast = []
    viewer_max = []
    for y, old, new, row in zip(j.targets, base, mixed, frames):
        take = y >= 0.8
        if take.any() and old[take].mean() > 0:
            ratios.append(float(new[take].mean() / old[take].mean()))
            bright.append(float(new[take].mean() + room))
        if row["contrast"] is not None:
            contrast.append(row["contrast"])
            c = j.search.contrast
            if light.reflect and c > 1:
                viewer_max.append(
                    light.viewer_lux
                    + pi * (row["bright_cd"] - c * row["dark_cd"]) / ((c - 1) * light.reflect)
                )
    return dict(
        min_contrast=min(contrast, default=None),
        min_bright_cd=min(bright, default=None),
        worst_class_error=max(row["class_error"] for row in frames),
        max_direct_error=max(row["max_error"] for row in frames),
        min_direct_throughput=float(normal.min()),
        min_bright_signal_retained=min(ratios, default=None),
        max_viewer_lux=min(viewer_max, default=None),
    )


def analyze(d, mixer, *, images=24, order=6):
    K, tail = transport(d.plate, mixer, images, order)
    eta = K.sum(0)
    if eta.max() > 1 + 0.00001 or eta.min() < 0:
        raise ArithmeticError("Passive well created or lost too much power. Refine quadrature")
    # A lower bound for any non-negative mixture of uniform tile sources,
    # applied only to the clear part of a cell, excluding reflection from the room.
    ratios = K.min(0) / np.maximum(K.max(0), 1.0e-30)
    measured = float(ratios.min())
    return dict(
        model=mixer.dimensions(d.plate),
        image_radius=images,
        quadrature=order,
        image_tail=tail,
        impulse_minmax=measured,
        min_efficiency=float(eta.min()),
        max_efficiency=float(eta.max()),
        nominal=verdict(d, mixer, eta),
        expected=verdict(d, mixer, eta, expected=True),
    )


def optimize(
    d,
    *,
    ratios=(0.5, 0.75, 1, 1.25, 1.5, 1.75, 2.0, 2.5),
    rim=1,
    reflectance=0.92,
    exit_transmit=0.65,
    uniformity=0.80,
    continuity=0.90,
    segments=24,
    images=24,
    order=6,
):
    if not 0 < uniformity <= 1 or not ratios:
        raise ValueError("Use a positive uniformity goal up to 1 and at least one depth")
    if not 0 <= continuity <= 1 or type(segments) is not int or segments < 2:
        raise ValueError("Use a continuity fraction from 0 to 1 and at least two path segments")
    if "cloud" in d.stats:
        raise ValueError(
            "The insert changes diffuse transmission. Test it on the direct-light parent film"
        )
    from .motion import trajectory

    if any(a.track == b.track for a, b in zip(d.job.events, d.job.events[1:])):
        _, _, moving = trajectory(d, segments)
        path = np.concatenate([d.H, moving])
    else:
        path = d.H
    clear = Mixer(1, rim, reflectance, exit_transmit).width(d.plate)
    rows = []
    for x in ratios:
        mixer = Mixer(float(x * clear), rim, reflectance, exit_transmit)
        case = analyze(d, mixer, images=images, order=order)
        # Check the open-field flux through a wall for every sampled phase.
        coupling, _ = transport(d.plate, mixer, images=images, order=order, matrix=False)
        gain = np.zeros((d.plate.cells, d.plate.cells))
        inner = center(d.plate, mixer, gain)
        inner[:] = coupling.reshape(inner.shape) * mixer.exit_transmit
        level = path @ gain.ravel()
        ratio = float(level.min() / level.max()) if level.max() > 0 else 0.0
        case["open_field"] = dict(
            samples=len(level),
            min_signal=float(level.min()),
            max_signal=float(level.max()),
            min_to_peak=ratio,
        )
        case["meets"] = bool(
            ratio >= continuity
            and case["impulse_minmax"] >= uniformity
            and all(
                case[k]["min_contrast"] is not None
                and case[k]["min_contrast"] >= d.job.search.contrast
                and case[k]["worst_class_error"] <= d.job.search.error
                for k in ["expected", "nominal"]
            )
        )
        rows.append(case)
    keep = [row for row in rows if row["meets"]]
    # The first feasible depth maximizes transmission when all other inputs are fixed.
    best = min(keep, key=lambda row: row["model"]["height"]) if keep else None
    return dict(
        uniformity=uniformity,
        minimum_contrast=d.job.search.contrast,
        continuity=continuity,
        segments=segments,
        selected=best,
        candidates=rows,
    )
