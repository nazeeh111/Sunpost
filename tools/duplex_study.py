"""Adversarial direct movies, finite-sky readback and a dense independent time scan."""

import argparse
from pathlib import Path

import numpy as np

from sunpost.bundle import read
from sunpost.cloud import irradiance
from sunpost.duplex import diffuse_field, groups
from sunpost.motion import assess, trajectory
from sunpost.project import json_text
from sunpost.stress import _table


def study(d, segments, refinement):
    j, p = d.job, d.plate
    k, n = d.H.shape
    rec = d.stats["duplex"]
    cloud = d.stats["cloud"]
    labels = np.array(rec["mapping"])
    # Re-read the signed code as separate columns of the actual positive.
    signed = np.zeros((k + 1, n), np.int8)
    signed[abs(labels), np.arange(n)] = np.where(labels < 0, -1, 1)
    zero = (labels < 0).astype(float)
    source = np.column_stack((np.ravel(cloud["target"]), j.y.T))
    table = _table(d.mask.raster(), p.cells)
    assert np.array_equal(table, zero + source @ signed)
    q, mu = p.mount.project(j.vectors)
    light = j.light
    direct = []
    for key, H in [("nominal", d.H), ("expected", d.train)]:
        base = H @ zero
        coeff = H @ signed.T
        for i in range(k):
            # An adversarial choice of each other source minimizes white.
            word = coeff[i] < 0
            word[i + 1] = True
            bitmask = zero + word @ signed
            dark = 1 - bitmask
            white = bitmask @ H[i]
            T = 1 - dark @ H[i]
            assert abs(white - T) < 1.0e-10
            bg, veil, gain = light.factors(mu[i], p.fill)
            ratio = (bg + veil * bitmask.mean() + gain * white) / (
                bg + veil * dark.mean() + gain * (1 - white)
            )
            expected = rec["bounds"][key]
            hit = expected["hit_floor"][i] / rec["bounds"]["units"]
            assert -1.0e-12 <= white - hit < 1.01 / rec["bounds"]["units"]
            assert (
                abs((bg + veil * bitmask.mean() + gain * white) - expected["weakest_white_cd"][i])
                < 1.0e-9
            )
            direct.append(
                dict(matrix=key, event=i + 1, word=word.astype(int), white=white, ratio=ratio)
            )
        assert (
            abs(expected["min_ratio"] - min(x["ratio"] for x in direct if x["matrix"] == key))
            < 1.0e-9
        )
    # Independent lower and upper envelope via signed coefficients of each bit.
    V = _table(irradiance(d), p.cells)
    C = V @ signed.T
    white = V @ zero + C[:, 0] + np.minimum(0, C[:, 1:]).sum(1)
    black = V.sum(1) - white
    pref = light.transmit * cloud["diffuse_lux"] / (np.pi * n)

    def luminance(z):
        return light.reflect * cloud["viewer_lux"] / np.pi + pref * (
            V.sum(1) * light.black + z * (light.clear - light.black)
        )

    L1, L0 = luminance(white), luminance(black)
    assert abs(L1.min() / L0.max() - rec["bounds"]["overcast"]["min_ratio"]) < 1.0e-10
    recheck = diffuse_field(
        d, labels, cloud["diffuse_lux"], cloud["viewer_lux"], samples=9, pupil_order=4
    )
    print("sky", recheck, flush=True)
    t, cosines, H = trajectory(d, segments, oversample=refinement)
    # On a pixel with both adjacent bits 1, only the other coefficients can vary.
    C = H @ signed.T
    base = H @ zero
    i = t[:, 0].astype(int) + 1
    ii = np.arange(len(t))
    fixed = base + C[ii, i] + C[ii, i + 1]
    b = C.copy()
    b[ii, i] = b[ii, i + 1] = 0
    low = fixed + np.minimum(b, 0).sum(1)
    # Independent unsigned sum for a check at all intermediate times.
    main = H @ (labels[None, :] == np.arange(1, k + 1)[:, None]).T
    protected = main[ii, i - 1] + main[ii, i]
    assert np.all(low >= protected - 1.0e-12)
    a, b = groups(H, labels, k)
    active = np.minimum(a, b)
    active[ii, i] = a[ii, i]
    active[ii, i + 1] = a[ii, i + 1]
    assert np.max(abs(active.sum(1) - low)) < 1.0e-11
    worst = int(low.argmin())
    byphase = []
    for frac in sorted(set(t[:, 2])):
        where = t[:, 2] == frac
        byphase.append(
            dict(
                phase=frac,
                lowest=low[where].min(),
                low_core=protected[where].min(),
                average=low[where].mean(),
            )
        )
    print("minimum persistent hit", low.min(), flush=True)
    result = dict(
        segments=segments,
        samples=len(t),
        cutoff=refinement,
        overcast_fine=recheck,
        worst_persistent=dict(
            white=low.min(), black=1 - low.min(), event=int(t[worst, 0] + 1), phase=t[worst, 2]
        ),
        direct_witnesses=direct,
        by_phase=byphase,
    )
    return result, assess(d, (t, cosines, H))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("--segments", type=int, default=32)
    p.add_argument("--cutoff", type=int, default=3)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--motion", type=Path, required=True)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    if a.out.exists() or a.motion.exists():
        raise FileExistsError("Choose new output paths")
    out, motion = study(read(a.edition), a.segments, a.cutoff)
    with a.out.open("x") as f:
        f.write(json_text(out))
    with a.motion.open("x") as f:
        f.write(json_text(motion))
