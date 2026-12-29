"""Reproduce the sampled capacity and geometry/irradiance ablations."""

import argparse
from dataclasses import replace
from datetime import timedelta
from math import asin, cos, degrees, radians
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from sunpost.capacity import capacity, solar_tv
from sunpost.encode import quality, report
from sunpost.optics import kernels
from sunpost.project import json_text
from sunpost.solar import instant, solar


def row_limit(H, eps):
    n = H.shape[1]
    return n * float((H**2).sum(1).max()) / (1 - 2 * eps) ** 2


def threshold(radius, err):
    d = brentq(lambda x: solar_tv(x, radius, radius) - (1 - 2 * err), 0, 2 * radius)

    def minutes(dec):
        return 8 * degrees(asin(np.sin(radians(d / 2)) / cos(radians(dec))))

    return dict(
        radius=radius,
        error=err,
        separation_deg=d,
        equinox_min=minutes(0),
        solstice_min=minutes(23.44),
    )


def cadence(d, intervals=(72, 36, 24, 18, 12, 9, 8, 6, 4, 3, 2, 1)):
    j, p = d.job, d.plate
    starts = [e for e in j.events if e.frame == 0]
    records = []
    for step in intervals:
        when = [
            (e.site, instant(e.utc) + timedelta(minutes=k))
            for e in starts
            for k in range(0, 73, step)
        ]
        suns = [solar(site, t) for site, t in when]
        q, mu = p.mount.project([s.vector for s in suns])
        H = kernels(p, q, [s.radius for s in suns], oversample=3, tol=j.tol)
        # No hold blending. Sampling instants get independent requests.
        c = capacity(H, j.search.error)
        r = {
            k: c[k]
            for k in [
                "states",
                "lower",
                "upper",
                "min_tv",
                "min_partition_success",
                "mean_partition_success",
                "numerical_rank",
                "rademacher_numerator",
            ]
        }
        r.update(
            cadence_min=step,
            clashes=len(c["incompatible_pairs"]),
            l2_bound=row_limit(H, j.search.error),
            constructive=c["constructive_indices"],
        )
        records.append(r)
        print(step, c["lower"], c["upper"], flush=True)
    return records


def ablate(d):
    p, j = d.plate, d.job
    q, mu = p.mount.project(j.vectors)
    results = {}
    models = [
        ("point_rays", 0, dict(spectral=((0, 1.0),))),
        ("disk_rays", j.radii, dict(spectral=((0, 1.0),))),
        ("point_waves", 0, {}),
        ("disk_waves", j.radii, {}),
        ("blue_only", j.radii, dict(spectral=((0.00046, 1),))),
        ("red_only", j.radii, dict(spectral=((0.00062, 1),))),
        ("build_marginal", j.radii, dict(tol=j.tol)),
    ]
    for name, r, kw in models:
        H = kernels(p, q, r, oversample=6, **kw)
        pred = report(j, p, d.mask, H, mu)
        results[name] = dict(
            quality(j, pred),
            max_error=max(x["max_error"] for x in pred),
            mean_tv_from_reference=float(abs(H - d.H).sum(1).mean() / 2),
        )
    return results


def widths(d):
    rows = []
    p, j = d.plate, d.job
    q, mu = p.mount.project(j.vectors)
    for width in [
        0.05,
        0.085,
        0.13,
        0.18,
        0.22,
        0.26,
        0.30,
        0.32,
        0.36,
        0.4,
        0.44,
        0.50,
        0.60,
        0.75,
    ]:
        plate = replace(p, aperture=width)
        H = kernels(plate, q, j.radii, tol=j.tol, oversample=4)
        c = capacity(H, j.search.error)
        # Keep the same rear plate for the optical ablation.
        r = quality(j, report(j, plate, d.mask, H, mu))
        rows.append(
            dict(
                width_mm=width,
                fill=plate.fill,
                lower=c["lower"],
                upper=c["upper"],
                contrast=r["min_contrast"],
                error=r["worst_class_error"],
                l2_bound=row_limit(H, j.search.error),
            )
        )
    return rows


def compute(d):
    return dict(
        cadence=cadence(d),
        apertures=widths(d),
        ablation=ablate(d),
        finite_source=[threshold(0.2665, e) for e in [0, 0.025, 0.05, 0.1, 0.2, 0.3]],
        l2_bound=row_limit(d.train, d.job.search.error),
    )


if __name__ == "__main__":
    from sunpost.bundle import read

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.out.write_text(json_text(compute(read(args.edition))))
