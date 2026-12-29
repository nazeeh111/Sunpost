"""Angular mask inversion, nominal readback and acceptance metrics."""

from dataclasses import dataclass

import numpy as np

from .decisions import costs, price
from .optics import kernels, pad_counts, vignette
from .solar import solar


@dataclass
class Mask:
    """Lossless dictionary of printed M×M binary patterns, plus the 2D index map."""

    patterns: np.ndarray
    index: np.ndarray

    @property
    def area(self):
        return self.patterns.mean(axis=1)

    def pixels(self, values):
        return np.take(values, self.index, axis=-1)

    def raster(self):
        m = round(np.sqrt(self.patterns.shape[1]))
        h, w = self.index.shape
        return (
            self.patterns[self.index]
            .reshape(h, w, m, m)
            .transpose(0, 2, 1, 3)
            .reshape(h * m, w * m)
        )

    @classmethod
    def from_raster(cls, raster, m):
        h, w = raster.shape
        matrix = raster.reshape(h // m, m, w // m, m).transpose(0, 2, 1, 3).reshape(-1, m * m)
        patterns, index = np.unique(matrix, axis=0, return_inverse=True)
        return cls(patterns.astype(bool), index.reshape(h // m, w // m))


def train_rows(job, plate, oversample=2, *, samples=None, aim_model="tangent"):
    """Expected H, with positive weight at both ends of the requested hold."""
    half = job.search.hold_seconds
    if samples is None:
        samples = [job.sample(t) for t in ((-half, 0, half) if half else (0,))]
    weights = [0.25, 0.50, 0.25] if len(samples) == 3 else [1.0]
    total = 0.0
    for (v, r), w in zip(samples, weights):
        q, _ = plate.mount.project(v)
        total = total + w * kernels(
            plate, q, r, oversample=oversample, tol=job.tol, aim_model=aim_model
        )
    return total


def binary_inverse(H, values, open_cost=0.0):
    """Exact weighted mean absolute error minimizer for binary target columns.

    values is [events, unique target histories]. Cost is per open address per pixel.
    """
    return ((2 * values.T - 1) @ H) > open_cost


def _gray_inverse(H, histories, cost, sweeps=3):
    """Projected relaxation, then deterministic binary coordinate descent for tone."""
    # The step is reciprocal to the spectral norm of H'H. Each column is a pixel.
    L = np.linalg.norm(H, 2) ** 2
    result = []
    for start in range(0, histories.shape[1], 384):
        target = histories[:, start : start + 384]
        x = np.zeros((H.shape[1], target.shape[1]))
        for _ in range(40):
            x = np.clip(x - (H.T @ (H @ x - target) + cost / 2) / L, 0, 1)
        bits = (x >= 0.5).astype(float)
        residual = H @ bits - target
        order = np.argsort(-(H**2).sum(axis=0))
        for _ in range(sweeps):
            for t in order:
                c = H[:, t]
                delta = 1 - 2 * bits[t]
                gain = (2 * (c @ residual) + cost) * delta + c @ c
                change = delta * (gain < -1e-13)
                residual += np.outer(c, change)
                bits[t] += change
        result.append(bits.T.astype(bool))
    return np.concatenate(result)


def encode(job, plate, H, *, open_penalty=None):
    histories, index = np.unique(job.y.T, axis=0, return_inverse=True)
    # The area price suppresses unused holes and their diffuse-sky background.
    # It is a tunable fraction of the mean row density, not a probability.
    if open_penalty is None:
        open_penalty = price(job, plate)
    if job.binary:
        lit, dark, charge, _, _ = costs(H, histories, open_penalty)
        patterns = lit > dark + charge
    else:
        cost = open_penalty * len(H) / H.shape[1]
        patterns = _gray_inverse(H, histories.T, cost * 0.025)
    return Mask(patterns, index.reshape(job.targets.shape[1:]))


def readback(H, mask, plate, light, mu):
    throughput = H @ mask.patterns.T
    luminance = light.luminance(throughput, mask.area, mu, plate.fill)
    return mask.pixels(throughput), mask.pixels(luminance)


def metrics(target, signal, luminance):
    """Measure class averages with no per-frame scaling or fitted background."""
    err = float(np.mean(np.abs(signal - target)))
    bright = target >= 0.8
    dark = target <= 0.2
    result = dict(
        mae=err,
        max_error=float(np.max(np.abs(signal - target))),
        on=None,
        off=None,
        bright_cd=None,
        dark_cd=None,
        contrast=None,
    )
    if bright.any():
        result.update(on=float(signal[bright].mean()), bright_cd=float(luminance[bright].mean()))
    if dark.any():
        result.update(off=float(signal[dark].mean()), dark_cd=float(luminance[dark].mean()))
    if bright.any() and dark.any():
        result["contrast"] = result["bright_cd"] / max(result["dark_cd"], 1e-12)
    if ((target == 0) | (target == 1)).all():
        result["class_error"] = max(
            1 - (result["on"] if bright.any() else 1), result["off"] if dark.any() else 0
        )
    else:
        result["class_error"] = err
    return result


def report(job, plate, mask, H, mu, light=None):
    t, luminance = readback(H, mask, plate, light or job.light, mu)
    return [metrics(y, x, f) for y, x, f in zip(job.targets, t, luminance)]


def quality(job, rows):
    """Aggregate without letting empty controls manufacture a contrast result."""
    err = np.array([r["class_error"] for r in rows])
    cr = [r["contrast"] for r in rows if r["contrast"] is not None]
    weakest = min(cr) if cr else None
    return dict(
        worst_class_error=float(err.max()),
        mean_class_error=float(err.mean()),
        min_contrast=weakest,
        mean_mae=float(np.mean([r["mae"] for r in rows])),
        meets=bool(
            err.max() <= job.search.error and (weakest is None or weakest >= job.search.contrast)
        ),
    )


def simulate(job, plate, mask, site, times, *, registration=(0.0, 0.0), oversample=3, light=None):
    """Render physical plate at arbitrary instants, including away from a request.

    Outside the padded aperture area no infinite-array prediction is returned.
    """
    light = light or job.light
    suns = [solar(site, t) for t in times]
    if not suns:
        raise ValueError("No sampling times")
    v = np.array([s.vector for s in suns])
    local = v @ plate.mount.basis().T
    mus = local[:, 2]
    q = -local[:, :2] / np.maximum(1e-10, mus[:, None])
    pads = pad_counts(plate, plate.mount.project(job.vectors)[0])
    missing = vignette(plate, q + np.asarray(registration) / plate.gap, pads)
    labels = []
    for i, sun in enumerate(suns):
        if sun.el <= 0:
            labels.append("night")
        elif mus[i] <= 0:
            labels.append("behind")
        elif missing[i]:
            labels.append("outside")
        elif (
            mus[i] < np.cos(np.deg2rad(job.search.max_incidence_deg))
            or sun.el < job.search.min_elevation_deg
        ):
            labels.append("grazing")
        else:
            labels.append("modeled")
    use = np.array([label == "modeled" for label in labels])
    H = np.zeros((len(times), plate.cells**2))
    if use.any():
        H[use] = kernels(
            plate,
            q[use],
            [s.radius for s, u in zip(suns, use) if u],
            registration=registration,
            oversample=oversample,
        )
    t, luminance = readback(H, mask, plate, light, np.where(use, mus, 0))
    for i, status in enumerate(labels):
        if status == "night":
            luminance[i] = light.viewer_lux * light.reflect / np.pi
        if status in ("outside", "grazing"):
            t[i] = luminance[i] = np.nan
    return suns, labels, t, luminance
