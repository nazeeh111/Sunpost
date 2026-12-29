"""Replay each gallery build with one extra random insert offset per assembly."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from sunpost.bundle import fingerprints, read
from sunpost.encode import metrics, quality
from sunpost.mixer import Mixer, center, transport
from sunpost.optics import SPECTRUM, _fold, _spectrum
from sunpost.project import json_text
from sunpost.stress import _knots, _opening_coeffs, _table, biased_area


def one(d, sample, coeffs, shift, coupling):
    p, j, m = d.plate, d.job, d.mask
    light = j.light
    pert = replace(p, aperture=p.aperture + sample[0], gap=p.gap + sample[1])
    R = Rotation.from_rotvec(np.deg2rad(sample[2:5])).as_matrix()
    rays = j.vectors @ p.mount.basis().T @ R.T
    mu = rays[:, 2]
    q = -rays[:, :2] / mu[:, None]
    area = biased_area(m, sample[7] / p.feature, coeffs[sample[7] > 0])
    mask = _table(area, p.cells)
    deltas, w = _knots(j, pert, sample[8] * 1e-6, np.deg2rad(sample[9]), 3)
    power = _spectrum(pert, q, j.radii, 3, None, SPECTRUM)
    phase = pert.phase(q) + sample[5:7]
    maps = np.concatenate([_fold(power, phase + delta, pert, 3) for delta in deltas])

    def readout(samples):
        response = (samples.astype(np.float32) @ mask.T).reshape(len(w), len(q), -1)
        return np.einsum("ijk,ik->jk", response, w)

    original = readout(maps)
    raw = light.luminance(original, mask.mean(1), mu, pert.fill)
    before = quality(j, [metrics(*args) for args in zip(j.y, original, raw)])
    gain = coupling
    for axis, u in enumerate(shift[::-1] / p.feature):
        gain = (1 - abs(u)) * gain + abs(u) * np.roll(gain, int(np.sign(u)), axis)
    gain = gain.ravel()
    # Full direct term and phase-averaged diffuse term. Each normalization
    # denominator is the all-open position on this one perturbed screen.
    beam = maps * gain
    risk = readout(beam)
    clear = np.einsum("ijk,ik->jk", beam.sum(1).reshape(len(w), len(q), 1), w)
    normalized = risk / clear
    b, delta = light.black, light.clear - light.black
    D = mu[:, None] * light.direct_lux
    shade = b * gain.mean() + delta * (mask @ gain) / len(gain)
    dark = (b * D + light.diffuse_lux * (b + delta * pert.fill)) * shade
    direct = D * pert.fill * delta * (b * clear + delta * risk)
    emitted = (dark + direct) * light.transmit / np.pi
    rows = [metrics(*args) for args in zip(j.y, normalized, emitted)]
    means = quality(j, rows)
    c = j.search.contrast
    budget = (
        np.pi * min(v["bright_cd"] - c * v["dark_cd"] for v in rows) / ((c - 1) * light.reflect)
    )

    def contrast(room):
        r = room * light.reflect / np.pi
        return min((v["bright_cd"] + r) / (v["dark_cd"] + r) for v in rows)

    return dict(
        offset_mm=shift,
        error=means["worst_class_error"],
        max_viewer_lux=budget,
        contrast=[contrast(v) for v in [25, 60, 90, 130, 180, 500]],
        min_full_open=clear.min(),
        wrong_pixels=int(np.count_nonzero((normalized > 0.5) != (j.y > 0.5))),
    ), before


def audit(folder, archive, insert, seed, cache=None):
    d = read(folder)
    source = json.loads(archive.read_text())
    expected = fingerprints(folder)
    assert all(expected[k] == v for k, v in source["source"].items())
    m = json.loads((insert / "mixer.json").read_text())["selected"]["model"]
    model = Mixer(**{k: m[k] for k in ["height", "rim", "reflectance", "exit_transmit"]})
    assert 0.05 <= d.plate.feature * model.rim and source["grid"] == source["oversample"] == 3
    weights, _ = transport(d.plate, model, matrix=False)
    gain = np.zeros((d.plate.cells, d.plate.cells))
    inside = center(d.plate, model, gain)
    inside[:] = model.exit_transmit * weights.reshape(inside.shape)
    coeffs = {k: _opening_coeffs(d.mask, k) for k in [True, False]}
    offsets = np.random.default_rng(seed).uniform(-0.05, 0.05, (source["count"], 2))
    out = []
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    import hashlib

    identity = hashlib.sha256(
        archive.read_bytes() + (insert / "mixer.json").read_bytes() + Path(__file__).read_bytes()
    ).hexdigest()
    for i, (ob, shift) in enumerate(zip(source["trials"], offsets)):
        f = cache / (identity + "-" + str(i)) if cache else None
        if f and f.exists():
            val = json.loads(f.read_text())
            assert np.array_equal(val["offset_mm"], shift)
        else:
            val, prev = one(d, np.array(ob["sample"]), coeffs, shift, gain)
            for k in ["worst_class_error", "min_contrast", "mean_mae"]:
                if not abs(prev[k] - ob[k]) < 1e-5:
                    raise ArithmeticError("Failed to reproduce control build")
            if f:
                f.write_text(json_text(val))
        out.append(val)
        if (i + 1) % 32 == 0:
            print(i + 1, flush=True)
    n = len(out)
    light = [25, 60, 90, 130, 180, 500]
    c = d.job.search.contrast
    e = d.job.search.error
    passed = [
        sum(bool(x["error"] <= e and x["contrast"][i] >= c) for x in out) for i in range(len(light))
    ]
    assert all(a >= b for a, b in zip(passed, passed[1:]))
    print(n, passed, flush=True)
    return dict(
        source=source["source"],
        count=n,
        assembly_seed=source["seed"],
        screen_shift_seed=seed,
        uniform_halfwidth_mm=0.05,
        viewer_lux=light,
        min_contrast=c,
        error_limit=e,
        passing=passed,
        exact=sum(x["wrong_pixels"] == 0 for x in out),
        viewer_limit_quantiles=np.quantile(
            [x["max_viewer_lux"] for x in out], [0, 0.05, 0.5, 0.95, 1]
        ),
        trials=out,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("insert", type=Path)
    p.add_argument("--seed", type=int, default=73261)
    p.add_argument("--cache", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    data = audit(a.folder, a.archive, a.insert, a.seed, a.cache)
    with a.out.open("x") as f:
        f.write(json_text(data))
