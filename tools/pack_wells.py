"""Fit sunlight tracks away from both other addresses and the input wall tips.

Vectorized global search suggests common angles and depth. Always validate
a rounded proposal with the actual masks, wave model and well transport.
"""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import differential_evolution

from sunpost.design import Incompatible, design
from sunpost.mixer import Mixer, transport, verdict
from sunpost.project import json_text, load


def search(j, seed, *, pitch=3.2, height_weight=1.0, maxiter=200):
    i, k = np.triu_indices(len(j.events), 1)
    need = np.any(j.y[i] != j.y[k], axis=1)
    i, k = i[need], k[need]
    if not len(i):
        raise ValueError("Use at least two distinct images")
    v = j.vectors
    tol = j.tol
    bounds = [(115, 245), (58, 90), (0, 90), (2.4, 5.4)]
    vmax = np.cos(np.deg2rad(j.search.max_incidence_deg))

    def merit(x):
        # scipy supplies a matrix whose columns are the design points.
        one = x.ndim == 1
        az, el, roll, z = x.reshape(4, -1)
        a, e, b = np.deg2rad(np.array([az, el, roll]))
        ca, sa, ce, se, cb, sb = np.cos(a), np.sin(a), np.cos(e), np.sin(e), np.cos(b), np.sin(b)
        U = np.stack([sa * ce, ca * ce, se], axis=1) @ v.T
        R = np.stack([ca, -sa, np.zeros_like(sa)], axis=1) @ v.T
        D = np.stack([sa * se, ca * se, -ce], axis=1) @ v.T
        slope = -np.stack(
            [cb[:, None] * R + sb[:, None] * D, cb[:, None] * D - sb[:, None] * R], axis=-1
        )
        slope /= np.maximum(0.1, U[:, :, None])
        sep = slope * z[:, None, None]
        disp = sep[:, i] - sep[:, k]
        a, b = np.sort(abs(disp - np.rint(disp)), axis=2).transpose(2, 0, 1) * pitch
        blur = np.sqrt(
            tol.register_mm**2
            + (z[:, None] * pitch * np.deg2rad(0.19) / np.maximum(0.1, U) ** 2) ** 2
            + ((slope * slope).sum(axis=2)) * (tol.gap_mm**2)
        )
        # First-order allowance for a partially diagonal contact between two
        # square supports and the blur at the two ends. Proxy only.
        d = (b + 0.32 * a * a / np.maximum(0.001, b)) - 0.55 * (blur[:, i] + blur[:, k])
        phase = np.sort(sep % 1, axis=1)
        gap = np.diff(phase, axis=1, append=phase[:, :1] + 1).max(axis=1) * pitch
        w = 2 * pitch / j.search.cells
        free = (gap.min(1) - w - 0.85 * blur.max(1)) * height_weight
        m = min(6, len(i) - 1)
        limits = 0.8 * d.min(1) + 0.2 * np.partition(d, m, axis=1)[:, : m + 1].mean(1)
        score = np.minimum(limits, free) + 0.03 * (limits + free) + 0.15 * (U.min(1) - vmax)
        out = np.where(U.min(1) < vmax, 2 - U.min(1), -score)
        return out[0] if one else out

    opt = differential_evolution(
        merit,
        bounds,
        seed=seed,
        popsize=20,
        maxiter=maxiter,
        vectorized=True,
        updating="deferred",
        polish=True,
        tol=1.0e-5,
    )
    return dict(
        seed=seed,
        azimuth=opt.x[0],
        elevation=opt.x[1],
        roll=opt.x[2],
        gap_mm=pitch * opt.x[3],
        pitch=pitch,
        iterations=opt.nit,
        converged=opt.success,
        seam_weight=height_weight,
        merit=-opt.fun,
    )


def rounded(j, proposal, width):
    a, e, r = [round(proposal[k], 2) for k in ["azimuth", "elevation", "roll"]]
    p = proposal["pitch"]
    z = round(proposal["gap_mm"], 2)
    return replace(
        j,
        search=replace(
            j.search,
            pitches=[p],
            gaps=[z],
            apertures=[width],
            normals=[[a, e]],
            rolls=[r],
            shortlist=1,
        ),
    )


def tests(j, proposals, widths):
    table = []
    used = set()
    for row in proposals:
        print("checking proposal", row["seed"], flush=True)
        for width in widths:
            job = rounded(j, row, width)
            label = (tuple(job.search.normals[0]), job.search.rolls[0], job.search.gaps[0], width)
            if label in used:
                continue
            used.add(label)
            try:
                d = design(job)
            except Incompatible as exc:
                table.append(dict(seed=row["seed"], width_mm=width, reason=str(exc)))
                continue
            p = d.plate
            pipe = Mixer(1.75 * p.feature * (p.cells - 2))
            eta, _ = transport(p, pipe, matrix=False)
            expected = verdict(d, pipe, eta, expected=True)
            nominal = verdict(d, pipe, eta)
            entry = dict(
                seed=row["seed"],
                width_mm=width,
                plate=vars(p) | dict(mount=vars(p.mount)),
                nominal=nominal,
                expected=expected,
                unmixed_expected=d.stats["expected"],
                min_hit=d.stats["capacity"]["min_partition_success"],
                max_error=max(r["max_error"] for r in d.stats["training_frames"]),
            )
            print(width, entry["min_hit"], entry["max_error"], expected["min_contrast"], flush=True)
            table.append(entry)
    return table


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pitch", type=float, default=3.2)
    p.add_argument("--seeds", type=int, nargs="+", default=list(range(17, 25)))
    p.add_argument("--widths", type=float, nargs="+", default=[0.34, 0.38, 0.42, 0.46])
    p.add_argument(
        "--screen", type=int, default=4, help="Top distinct mount proposals to evaluate in full"
    )
    p.add_argument("--proposals-only", action="store_true")
    p.add_argument("--from-file", type=Path)
    a = p.parse_args()
    if a.out.exists():
        raise SystemExit("Choose a new report path")
    job = load(a.job)
    if a.from_file:
        import json

        candidates = json.loads(a.from_file.read_text())["candidates"]
    else:
        candidates = []
        weights = [1.0, 1.12, 0.85, 0.95]
        for i, seed in enumerate(a.seeds):
            r = search(job, seed, pitch=a.pitch, height_weight=weights[i % 4])
            candidates.append(r)
            print(r, flush=True)
    kept = []
    for r in sorted(candidates, key=lambda x: -x["merit"]):
        if any(
            abs(other["roll"] - r["roll"]) + abs(other["azimuth"] - r["azimuth"]) < 0.2
            for other in kept
        ):
            continue
        kept.append(r)
        if len(kept) >= a.screen:
            break
    checked = [] if a.proposals_only else tests(job, kept, a.widths)
    a.out.write_text(json_text(dict(candidates=candidates, shortlist=kept, tests=checked)))
