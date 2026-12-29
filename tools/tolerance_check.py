"""Compare the design prior, plate-axis stress model and finer overcast quadrature."""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from editions import LABELS
from sunpost.bundle import read
from sunpost.cloud import sky_metrics, sky_screen
from sunpost.encode import quality, report, train_rows
from sunpost.project import json_text
from sunpost.solar import slope_cov


def pointing(q, z):
    """Check absolute slopes by independently rotating directions in the plate frame."""
    q = np.array(q, dtype=float)
    normal = np.r_[-q, 1.0]
    M = np.eye(2) + np.outer(q, q)
    tangent = slope_cov(q, z)
    actual = z**2 * M @ M
    # Four equally weighted points have identity covariance after scaling.
    t = 1.0e-5
    rv = np.vstack((np.eye(3)[:2], -np.eye(3)[:2])) * np.sqrt(2) * t
    v = Rotation.from_rotvec(rv).apply(normal)
    projected = -z * v[:, :2] / v[:, 2, None]
    covariance = np.cov(projected.T, bias=True) / t**2
    assert np.allclose(actual, covariance, atol=2e-7, rtol=1e-8)
    assert np.linalg.eigvalsh(tangent - actual).min() > -1e-8
    return dict(
        slopes=q,
        gap_mm=z,
        tangent=tangent,
        mount=actual,
        rotated=covariance,
        max_delta=abs(covariance - actual).max(),
        transverse_variance_factor=1 + q @ q,
    )


def check(root):
    data = {}
    for key, _ in LABELS:
        d = read(root / key)
        j, p = d.job, d.plate
        q, mu = p.mount.project(j.vectors)
        true = train_rows(j, p, oversample=d.stats["refinement"], aim_model="mount")
        stats = quality(j, report(j, p, d.mask, true, mu))
        data[key] = dict(
            mount_model=stats,
            tangent_model=d.stats["expected"],
            max_tv=float(abs(true - d.train).sum(1).max() / 2),
            max_delta=float(abs((true - d.train) @ d.mask.patterns.T).max()),
            extreme=pointing(q[mu.argmin()], p.gap),
        )
        if "cloud" in d.stats:
            c = d.stats["cloud"]
            old = sky_screen(d, c["diffuse_lux"], c["viewer_lux"], samples=5, pupil_order=2)
            assert np.allclose(old, c["luminance"], atol=1e-8, rtol=0)
            refined = sky_screen(d, c["diffuse_lux"], c["viewer_lux"], samples=9, pupil_order=4)
            data[key]["sky"] = dict(
                diffuse=c["diffuse_lux"],
                viewer=c["viewer_lux"],
                original=[5, 2],
                refined=[9, 4],
                largest_delta_cd=float(np.max(abs(old - refined))),
                refined_metrics=sky_metrics(refined, np.array(c["target"])),
            )
        print(key, data[key]["max_delta"], stats["meets"], flush=True)
    return dict(normal=pointing([0.0, 0.0], 10.0), editions=data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("editions", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    result = check(a.editions)
    with a.out.open("x") as f:
        f.write(json_text(result))
