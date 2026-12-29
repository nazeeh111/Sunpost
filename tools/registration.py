"""Bound continuous in-plane registration shifts of an exclusive optical code.

The interpolation bound is analytic for the analytic, periodized intensity
series. Computed numbers use binary64 and are not a real-arithmetic proof.
Only registration changes here. The pupil shape and all incidence angles are
held fixed. No distribution of independent perturbations is assumed.
"""

import argparse
from pathlib import Path

import numpy as np

from sunpost.bundle import read, verify
from sunpost.duplex import extremes
from sunpost.optics import SPECTRUM, _frequencies, _spectrum, pad_counts
from sunpost.project import json_text


def full_cutoff(p):
    # Non-zero if BOTH components of lambda B f are strictly smaller
    # than aperture in modulus. The smallest singular value of B is
    # gap/mu >= gap. Include the resulting closed bounding disk.
    radius = np.sqrt(2) * p.pitch * p.aperture / (min(x for x, w in SPECTRUM if w) * p.gap)
    cutoff = int(np.floor(2 * (radius + 1) / p.cells)) + 1
    if p.cells * cutoff > 1500:
        raise ValueError("Full bandwidth is too large for this study's workspace")
    return cutoff


def curve(p, q, r, core, step, n, cutoff=None):
    """Power at every shift and an interpolation residual bound on each cell."""
    cutoff = cutoff or full_cutoff(p)
    m = p.cells
    if step <= 0 or n < 1 or not np.isfinite(step):
        raise ValueError("Invalid registration grid")
    u, v, _ = _frequencies(m, cutoff)
    size = m * cutoff
    freq = np.fft.fftfreq(size) * size
    weight = _spectrum(p, q, [r], cutoff, None, SPECTRUM)[0]
    phi = (p.phase(q) - 0.5 * p.feature) / p.pitch
    # Caution: tile-center offsets use a positive sign when sampling a
    # field. A translated field uses a negative sign for its phase.
    code = np.fft.ifft2(np.asarray(core, dtype=float).reshape(m, m))
    idx = np.rint(freq).astype(int) % m
    c = weight * code[np.ix_(idx, idx)] * np.exp(-2j * np.pi * (u * phi[0] + v * phi[1]))
    second_x = np.sum(abs(c) * (u * (2 * np.pi / p.pitch)) ** 2)
    second_y = np.sum(abs(c) * (v * (2 * np.pi / p.pitch)) ** 2)
    # A rectangular tensor product of convex, linear interpolants.
    err = step**2 * (second_x + second_y) / 8
    distance = step * np.arange(-n, n + 1)
    phase = np.exp((-2j * np.pi / p.pitch) * np.outer(distance, freq))
    z = (phase @ c) @ phase.T
    if abs(z.imag).max() > 1e-8 or np.min(z.real) < -1e-8 or np.max(z.real) > 1 + 1e-8:
        raise ArithmeticError("Witness spectrum lost symmetry or normalization")
    return z.real, dict(dxx=float(second_x), dyy=float(second_y), residual=float(err))


def analyze(d, step=0.002, steps=50):
    from sunpost.optics import kernels

    j, p = d.job, d.plate
    if "duplex" in d.stats:
        labels = np.asarray(d.stats["duplex"]["mapping"])
    elif "assignment" in d.stats:
        labels = 1 + np.asarray(d.stats["assignment"]["owners"])
    else:
        raise ValueError("This test needs an exclusive or paired code")
    q, mu = p.mount.project(j.vectors)
    v = np.abs(p.gap * q + np.array(p.offset)) + step * steps
    if np.any(v > (pad_counts(p, q) - 0.5) * p.pitch):
        raise ValueError("A shift may leave the usable region of the finite front film")
    f = full_cutoff(p)
    if f > 20:
        raise ValueError("Unsupported independent check grid")
    samples = []
    reference = []
    for i, (s, r) in enumerate(zip(q, j.radii)):
        core = labels == i + 1
        power, c = curve(p, s, r, core, step, steps, f)
        check = kernels(p, s, r, oversample=f)[0]
        center = power[steps, steps]
        difference = abs(center - check[core].sum())
        if difference > 1.0e-9:
            raise ValueError("Center disagrees with full-bandwidth tile integration")
        samples.append((power, c["residual"]))
        reference.append(dict(event=i + 1, center=center, center_check=float(difference), **c))
        print(i + 1, round(center, 6), round(c["residual"], 7), flush=True)
    bg, veil, gain = j.light.factors(mu, p.fill)
    area = (labels > 0).mean() if "duplex" in d.stats else None
    lo = float((labels > 0).mean()) if area is not None else 0.0
    rows = []
    for i in range(steps + 1):
        region = np.s_[steps - i : steps + i + 1, steps - i : steps + i + 1]
        minimum = np.array([u[region].min() - (r if i else 0.0) for u, r in samples])
        ratio = (bg + veil * lo + gain * minimum) / (bg + veil * (1 - lo) + gain * (1 - minimum))
        rows.append(
            dict(
                shift_mm=i * step,
                hit_lower=minimum.min(),
                event=int(minimum.argmin() + 1),
                ratio_lower=ratio.min(),
                ratio_event=int(ratio.argmin() + 1),
            )
        )
    # A failing codeword supplies an upper witness for the same fixed plate.
    # Refine the first region whose core test fails, using the full signed
    # code for a direct counterexample, including contributions from other bits.
    failed = None
    for i in range(1, steps + 1):
        if rows[i]["hit_lower"] >= 1 - j.search.error:
            continue
        region = np.s_[steps - i : steps + i + 1, steps - i : steps + i + 1]
        possible = [a[region].min() for a, _ in samples]
        k = int(np.argmin(possible))
        if possible[k] >= 1 - j.search.error:
            continue
        shape = (2 * i + 1, 2 * i + 1)
        y, x = np.unravel_index(np.argmin(samples[k][0][region]), shape)
        off = [float(step * (x - i)), float(step * (y - i))]
        h = kernels(p, q[k], j.radii[k], oversample=f, registration=off)
        worst = extremes(h, labels, len(q), k + 1)[0][0]
        if 1 - worst > j.search.error:
            from sunpost.duplex import groups

            a, b = groups(h, labels, len(q))
            word = (a < b)[0]
            word[k + 1] = True
            pattern = np.logical_xor(word[abs(labels)], labels < 0)
            if abs(h[0, pattern].sum() - worst) > 1.0e-11:
                raise ArithmeticError("Counterexample does not replay")
            failed = dict(
                event=k + 1,
                registration=off,
                word_including_sky=word.astype(int),
                response=worst,
                error=1 - worst,
            )
            break
    passing = [r["shift_mm"] for r in rows if r["hit_lower"] >= 1 - j.search.error]
    both = [
        r["shift_mm"]
        for r in rows
        if r["hit_lower"] >= 1 - j.search.error and r["ratio_lower"] >= j.search.contrast
    ]
    return dict(
        step=step,
        steps=steps,
        full_harmonic_side=f * p.cells,
        events=reference,
        registration_only=True,
        direct_box_mm=max(passing, default=None),
        joint_box_mm=max(both, default=None),
        counterexample=failed,
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("--step", type=float, default=0.002)
    parser.add_argument("--steps", type=int, default=50)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    verify(args.edition, deep=False)
    result = analyze(read(args.edition), args.step, args.steps)
    with args.out.open("x") as f:
        f.write(json_text(result))
    print(result["direct_box_mm"], result["joint_box_mm"], result["counterexample"])
