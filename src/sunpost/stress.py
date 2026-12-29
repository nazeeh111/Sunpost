"""Whole-assembly perturbations. No independent-per-ray resampling of build errors."""

from dataclasses import replace
from math import pi, radians

import numpy as np
from scipy.spatial.transform import Rotation

from .encode import metrics, quality, report
from .optics import SPECTRUM, _fold, _spectrum, pad_counts, vignette


def _opening_coeffs(mask, grow):
    """Area of a square offset of a union of open tiles. Exact across pixel seams.

    Return linear and quadratic changes to each tile's *open area* for a bias
    f of 0..0.5 times tile width. Irradiance is held uniform inside a tile here.
    The field beyond the printed image is opaque.
    """
    base = mask.raster()
    blocked = ~base if grow else base
    opposite = np.pad(base if grow else ~base, 1, constant_values=not grow)
    sides = [opposite[:-2, 1:-1], opposite[2:, 1:-1], opposite[1:-1, :-2], opposite[1:-1, 2:]]
    corners = [opposite[:-2, :-2], opposite[:-2, 2:], opposite[2:, :-2], opposite[2:, 2:]]
    edge = sum(v.astype(np.int8) for v in sides)
    corner = sum(
        (sides[i // 2] | sides[2 + i % 2] | c).astype(np.int8) for i, c in enumerate(corners)
    )
    factor = blocked.astype(np.int8) * (1 if grow else -1)
    return edge * factor, (corner - 2 * edge) * factor


def _table(raster, m):
    h, w = raster.shape
    return raster.reshape(h // m, m, w // m, m).transpose(0, 2, 1, 3).reshape(-1, m * m)


def biased_area(mask, fraction, coeffs=None):
    if not abs(fraction) < 0.5:
        raise ValueError("Rear bias would erase a minimum-width feature")
    a, b = coeffs or _opening_coeffs(mask, fraction > 0)
    f = abs(fraction)
    return mask.raster().astype(np.float32) + np.float32(f) * a + np.float32(f * f) * b


def _knots(job, plate, scale, twist, grid):
    """Bilinear interpolation of small position-dependent registration errors."""
    w, h = job.size
    if grid == 1 or not (scale or twist):
        return np.zeros((1, 2)), np.ones((1, w * h))
    xs = np.linspace(-(w - 1) / 2, (w - 1) / 2, grid) * plate.pitch
    ys = np.linspace(-(h - 1) / 2, (h - 1) / 2, grid) * plate.pitch
    xx, yy = np.meshgrid(xs, ys)
    positions = np.stack([xx.ravel(), yy.ravel()], axis=-1)
    deltas = positions @ np.array([[scale, twist], [-twist, scale]])

    def basis(n):
        return np.maximum(
            0, 1 - abs(np.linspace(0, grid - 1, n)[None, :] - np.arange(grid)[:, None])
        )

    return deltas, np.kron(basis(h), basis(w))


def _read(d, sample, coeffs, *, grid, oversample, sky_map=None):
    j, p, m = d.job, d.plate, d.mask
    pert = replace(p, aperture=p.aperture + sample[0], gap=p.gap + sample[1])
    # Build errors are fixed for every pixel and appointment in this trial.
    B = Rotation.from_rotvec(np.deg2rad(sample[2:5])).as_matrix() @ p.mount.basis()
    A = j.vectors @ B.T
    mu = A[:, 2]
    if np.any(mu <= 0):
        raise ValueError("Perturbation went behind the pupil sheet")
    q = -A[:, :2] / mu[:, None]
    pad = pad_counts(p, p.mount.project(j.vectors)[0])
    if vignette(pert, q, pad).any():
        raise ValueError("Perturbation outside finite mask coverage")
    edge = sample[7]
    if edge:
        table = _table(biased_area(m, edge / p.feature, coeffs[edge > 0]), p.cells)
    else:
        table = _table(m.raster(), p.cells).astype(np.float32)
    area = table.mean(axis=1)
    offsets, weights = _knots(j, pert, sample[8] * 1e-6, radians(sample[9]), grid)
    phase = pert.phase(q) + sample[5:7]
    # Shared Fourier coefficients. No marginal blur is counted twice.
    spec = _spectrum(pert, q, j.radii, oversample, None, SPECTRUM)
    H = np.concatenate([_fold(spec, phase + delta, pert, oversample) for delta in offsets])
    predictions = (H.astype(np.float32) @ table.T).reshape(len(offsets), len(q), -1)
    throughput = np.einsum("gkp,gp->kp", predictions, weights)
    L = j.light.luminance(throughput, area, mu, pert.fill)
    rows = [metrics(y, t, level) for y, t, level in zip(j.y, throughput, L)]
    outcome = quality(j, rows)
    if j.binary:
        wrong = (throughput > 0.5) != (j.y > 0.5)
        outcome["wrong_pixels"] = int(wrong.sum())
        outcome["exact_frames"] = int((~wrong.any(axis=1)).sum())
        outcome["worst_pixel_error"] = float(np.max(abs(j.y - throughput)))
    if sky_map is not None:
        # Approximate stress case for the finite overcast field. Keep the nominal
        # spatial weighting but scale the incident open area with pupil width.
        from .cloud import sky_metrics

        c = d.stats["cloud"]
        light = j.light
        incident = light.black + (sky_map - light.black) * pert.fill / p.fill
        E = c["diffuse_lux"] * (
            incident * (light.black + (light.clear - light.black) * table)
        ).mean(axis=1)
        sky = (E * light.transmit + c["viewer_lux"] * light.reflect) / pi
        met = sky_metrics(sky.reshape(j.targets.shape[1:]), np.array(c["target"]))
        outcome["overcast_mean_ratio"] = met["contrast"]
        outcome["overcast_worst_ratio"] = met["worst_ratio"]
    return outcome


def stress(d, count=64, seed=72, grid=3, oversample=2, progress=None):
    """Empirical yield in an explicit hypothetical distribution at nominal times."""
    if count < 1 or grid < 1:
        raise ValueError("Positive trial count and grid required")
    t = d.job.tol
    if (
        t.aperture_mm * 3 >= min(d.plate.aperture - 0.02, d.plate.pitch - d.plate.aperture)
        or t.gap_mm * 3 >= d.plate.gap - 0.5
    ):
        raise ValueError("Requested build errors exceed the plate's physical range")
    rng = np.random.default_rng(seed)
    g = np.clip(rng.standard_normal((count, 7)), -3, 3)
    widths = [
        t.aperture_mm,
        t.gap_mm,
        t.aim_deg,
        t.aim_deg,
        t.roll_deg,
        t.register_mm,
        t.register_mm,
    ]
    numbers = np.column_stack(
        [g * widths, rng.uniform(-1, 1, (count, 3)) * [t.edge_mm, t.scale_ppm, t.twist_deg]]
    )
    coeffs = {b: _opening_coeffs(d.mask, b) for b in [False, True]}
    sky_map = None
    if "cloud" in d.stats:
        from .cloud import irradiance

        sky_map = _table(irradiance(d), d.plate.cells).astype(np.float32)
    rows = []
    for i, sample in enumerate(numbers):
        result = _read(d, sample, coeffs, grid=grid, oversample=oversample, sky_map=sky_map)
        rows.append(dict(sample=sample, **result))
        if progress:
            progress(i + 1, count, result)
    passed = sum(r["meets"] for r in rows)
    # Wilson interval for independent draws conditional on this model.
    f = passed / count
    z = 1.959963984540054
    center = (f + z * z / (2 * count)) / (1 + z * z / count)
    half = z * np.sqrt(f * (1 - f) / count + z * z / (4 * count**2)) / (1 + z * z / count)
    values = {}
    for k in [
        "worst_class_error",
        "mean_mae",
        "min_contrast",
        "wrong_pixels",
        "exact_frames",
        "worst_pixel_error",
        "overcast_mean_ratio",
        "overcast_worst_ratio",
    ]:
        if rows[0].get(k) is not None:
            values[k] = np.quantile([r[k] for r in rows], [0, 0.05, 0.5, 0.95, 1])
    return dict(
        count=count,
        passed=passed,
        seed=seed,
        grid=grid,
        oversample=oversample,
        interval=[max(0, center - half), min(1, center + half)],
        quantiles=[0, 0.05, 0.5, 0.95, 1],
        values=values,
        sample_order=[
            "aperture_mm",
            "gap_mm",
            "rx_deg",
            "ry_deg",
            "roll_deg",
            "dx_mm",
            "dy_mm",
            "edge_mm",
            "scale_ppm",
            "twist_deg",
        ],
        trials=rows,
    )


def lighting_sweep(d):
    """Fixed mask. These are assumed incident illuminances, not field measurements."""
    j, p = d.job, d.plate
    q, mu = p.mount.project(j.vectors)

    def compare(light):
        rows = report(j, p, d.mask, d.H, mu, light=light)
        return quality(j, rows)["min_contrast"]

    light = j.light
    result = []
    for direct, diffuse in [(light.direct_lux, light.diffuse_lux), (30000, 18000), (0, 20000)]:
        for viewer in [0, 50, 130, 500, 1500, 5000, 15000]:
            for density in [2, 3, 4]:
                case = replace(
                    light,
                    direct_lux=direct,
                    diffuse_lux=diffuse,
                    viewer_lux=viewer,
                    optical_density=density,
                )
                result.append(
                    dict(
                        direct=direct,
                        diffuse=diffuse,
                        viewer=viewer,
                        density=density,
                        contrast=compare(case),
                    )
                )
    # Closed form max allowable observer-side illuminance for all class means.
    ratio = j.search.contrast
    rows = report(j, p, d.mask, d.H, mu, light=replace(light, viewer_lux=0))
    budgets = [
        (r["bright_cd"] - ratio * r["dark_cd"]) * pi / ((ratio - 1) * light.reflect)
        for r in rows
        if r["contrast"] is not None and ratio > 1 and light.reflect
    ]
    return dict(max_viewer_lux=min(budgets) if budgets else None, cases=result)
