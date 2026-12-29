"""Paired intervention on archived whole-build draws.

Predict the readouts of an independent collimated commissioning exposure,
fit the translation/twist without access to the build parameters, then adjust
only those three controls before the original dated sequence is scored.
"""

import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.integrate import cumulative_trapezoid
from scipy.special import fresnel

from sunpost.bundle import read
from sunpost.cloud import irradiance
from sunpost.gauge import fit, positions, response
from sunpost.optics import SPECTRUM
from sunpost.project import json_text
from sunpost.stress import _opening_coeffs, _read, _table

# These are hypotheses for a future optomechanical bench.
NOISE = dict(
    normal_error_sd_deg=0.020,
    gain_sd=0.010,
    position_sd_mm=0.002,
    step_mm=0.005,
    rotation_step_deg=0.002,
    radius_deg=0.25,
)


def independent(p, light, offset, radius, bias, *, copies=1, dx=0.00024, nodes=32):
    """Fresnel slit intensity and an extended circular source, integrated in real space.

    Integrate periodic copies, each contributing a 1D Fresnel slit profile.
    Integrating over a full pitch orthogonal to the knife reduces the separable
    normal-incidence model to this 1D marginal. No pupil overlap transform.
    """
    pitch = p.pitch
    center = np.arange(-copies, copies + 1) * pitch
    stop = (copies + 1) * pitch
    x = np.linspace(0, stop, int(np.ceil(stop / dx)) + 1)
    density = 0.0
    for wave, prob in SPECTRUM:
        scale = np.sqrt(2 / (wave * p.gap))
        a, b = fresnel(scale * (x + p.aperture / 2))
        c, e = fresnel(scale * (x - p.aperture / 2))
        density += prob * ((a - c) ** 2 + (b - e) ** 2) / (2 * p.aperture)
    # Normalization is the analytic unit aperture. No renormalization of omitted tails.
    cdf = cumulative_trapezoid(density, x, initial=0.0)

    def at(v):
        if abs(v).max() > stop:
            raise ValueError("Widen the real-space integration")
        return np.sign(v) * np.interp(abs(v), x, cdf)

    # The projection of the disk on the measured axis has semicircular density.
    phi = np.arange(1, nodes + 1) * np.pi / (nodes + 1)
    shift = p.gap * np.radians(radius) * np.cos(phi)
    weights = 2 * np.sin(phi) ** 2 / (nodes + 1)
    all_shifts = np.asarray(offset)[..., None, None] + shift[:, None] + center
    window_power = (at(pitch / 2 - all_shifts) - at(-bias - all_shifts)).sum(-1) @ weights
    b = light.black
    delta = light.clear - b
    return b * b + b * delta * (p.fill + 0.5 + bias / pitch) + delta * delta * p.fill * window_power


def validate(d):
    offsets = np.linspace(-0.14, 0.14, 57)
    trials = []
    for da, dz, bias in [(0, 0, 0), (-0.03, -0.16, 0.007), (0.03, 0.16, -0.007)]:
        p = replace(d.plate, gap=d.plate.gap + dz, aperture=d.plate.aperture + da)
        args = (p, d.job.light, offsets, 0.25, bias)
        base = response(*args)
        trial = independent(*args)
        fine = independent(*args, copies=6, dx=0.00006, nodes=64)

        def diff(u, v):
            return max(abs((u - u[::-1]) / (u + u[::-1]) - (v - v[::-1]) / (v + v[::-1])))

        trials.append(
            dict(
                delta_aperture=da,
                delta_gap=dz,
                bias=bias,
                max_differential_shift=diff(trial, fine),
                max_differential_vs_fourier=diff(fine, base),
                max_single_signal_relative=abs(fine / base - 1).max(),
            )
        )
    return trials


def observe(d, sample, rng, assumptions=NOISE):
    p = replace(d.plate, aperture=d.plate.aperture + sample[0], gap=d.plate.gap + sample[1])
    marks, extent = positions(d)
    uv = np.array([m.center for m in marks]) - extent / 2
    angle = np.radians(sample[9])
    scale = sample[8] * 1.0e-6
    source = rng.normal(0, assumptions["normal_error_sd_deg"], 2)
    shift = (
        sample[5:7]
        + p.gap * np.tan(np.radians(source))
        + uv @ np.array([[scale, angle], [-angle, scale]])
    )
    delta = np.array([x[m.axis] for x, m in zip(shift, marks)]) + rng.normal(
        0, assumptions["position_sd_mm"], len(marks)
    )
    raw = independent(
        p,
        d.job.light,
        np.array([m.sign for m in marks]) * delta,
        assumptions["radius_deg"],
        sample[7],
    )
    return raw * (1.0 + rng.normal(0, assumptions["gain_sd"], len(marks)))


def adjust(d, values, assumptions=NOISE):
    """Only the exposure readings and nominal design enter the adjustment."""
    try:
        result = fit(d, values, radius=assumptions["radius_deg"])
    except ValueError:
        return None, np.zeros(3)
    steps = np.array([assumptions["step_mm"]] * 2 + [assumptions["rotation_step_deg"]])
    moves = np.r_[result["front_translation_mm"], result["front_rotation_deg"]]
    return result, np.rint(moves / steps) * steps


def run(d, raw, seed):
    rng = np.random.default_rng(seed)
    trials = []
    assert d.job.binary and raw["oversample"] == 3 and raw["grid"] == 3
    coeffs = {grow: _opening_coeffs(d.mask, grow) for grow in (True, False)}
    sky = None
    if "cloud" in d.stats:
        sky = _table(irradiance(d), d.plate.cells).astype(np.float32)
    diagnostic = validate(d)
    print("validation", diagnostic, flush=True)
    for i, base in enumerate(raw["trials"]):
        sample = np.array(base["sample"])
        values = observe(d, sample, rng)
        estimate, moves = adjust(d, values)
        corrected = sample.copy()
        corrected[[5, 6, 9]] += moves
        now = _read(d, corrected, coeffs, grid=3, oversample=3, sky_map=sky)
        if i % 64 == 0:
            uncorrected = _read(d, sample, coeffs, grid=3, oversample=3, sky_map=sky)
            for key, v in uncorrected.items():
                assert np.allclose(v, base[key], rtol=1e-7, atol=1e-9)
        trials.append(
            dict(
                readings=values,
                fit=estimate,
                raw=sample,
                correction=moves,
                final=corrected,
                passed_before=base["meets"],
                outcome=now,
            )
        )
        if i % 16 == 15:
            print(
                "re-evaluated",
                i + 1,
                "passes",
                sum(t["outcome"]["meets"] for t in trials),
                flush=True,
            )
    a = np.array([t["passed_before"] for t in trials], bool)
    b = np.array([t["outcome"]["meets"] for t in trials], bool)
    quantiles = [0, 0.5, 0.95, 1]

    def summary(key):
        samples = np.array([t[key] for t in trials])
        return dict(
            translation_norm_mm=np.quantile(np.linalg.norm(samples[:, 5:7], axis=1), quantiles),
            abs_twist_deg=np.quantile(abs(samples[:, 9]), quantiles),
        )

    return dict(
        experiment="Virtual centering before assembly lock. No measured physical samples.",
        assembly_seed=raw["seed"],
        noise_seed=seed,
        assumptions=NOISE,
        checks=diagnostic,
        count=len(trials),
        no_fit=sum(t["fit"] is None for t in trials),
        pre=a.sum(),
        post=b.sum(),
        recovered=(~a & b).sum(),
        lost=(a & ~b).sum(),
        exact=sum(t["outcome"]["wrong_pixels"] == 0 for t in trials),
        quantiles=quantiles,
        before=summary("raw"),
        after=summary("final"),
        trials=trials,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", type=Path)
    p.add_argument("assembly", type=Path)
    p.add_argument("--seed", type=int, default=50261)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    record = json.loads(a.assembly.read_text())
    manifest = json.loads((a.edition / "sha256.json").read_text())
    assert all(manifest[name] == v for name, v in record["source"].items())
    result = run(read(a.edition), record, a.seed)
    with a.out.open("x") as stream:
        stream.write(json_text(result))
    print(result["pre"], result["post"], result["no_fit"], flush=True)
