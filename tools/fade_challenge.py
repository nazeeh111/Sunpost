"""Test the three adversarial source pixels under independent optical changes.

Only the supplied source histories are used, even when optical assumptions
change. Each reported error is a necessary floor, never an upper guarantee.
"""

import argparse
import json
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import numpy as np
from registration import full_cutoff
from solar_shape import PVLIB_BLOB, limb_rows, rays, reference
from wave_survey import lookup

from sunpost.bundle import check_manifest, read
from sunpost.optics import SPECTRUM, _fold, _spectrum, kernels
from sunpost.project import json_text
from sunpost.solar import instant, solar


def evaluate(d, case, spa, cache=None, resolutions=()):
    j, p = d.job, d.plate
    n = full_cutoff(p)
    fields = ["white_to_black", "black_to_white", "both_white"]
    if case[fields[0]]["knot"] != case[fields[1]]["knot"]:
        raise ValueError("Common phase required")
    roles = np.asarray(d.stats["duplex"]["mapping"])
    rays0 = []
    radius = []
    rays1 = []
    radius1 = []
    masks = []
    for key in fields:
        c = case[key]
        e = j.events[c["event"] - 1]
        when = instant(e.utc) + timedelta(seconds=c["elapsed_seconds"])
        sky = solar(e.site, when)
        rays0.append(sky.vector)
        radius.append(sky.radius)
        uv, rr = rays(spa, e.site, [when])
        rays1.append(uv[0])
        radius1.append(rr[0])
        word = np.array(c["word"], bool)
        if word[c["event"] : c["event"] + 2].astype(int).tolist() != c["adjacent"]:
            raise ValueError("Wrong forced bits")
        masks.append(np.logical_xor(word[abs(roles)], roles < 0))
    q = p.mount.project(rays0)[0]
    q1 = p.mount.project(rays1)[0]
    masks = np.array(masks)
    nominal = kernels(p, q, radius, oversample=n)

    def check(H):
        signal = (H * masks).sum(1)
        return dict(
            left=signal[0],
            right=signal[1],
            steady=signal[2],
            common_floor=max(1 - signal[2], (1 - signal[0] - signal[1]) / 2),
            steady_floor=1 - signal[2],
            largest_TV=np.max(abs(H - nominal).sum(1)) / 2,
        )

    result = dict(full_side=n * p.cells, nominal=check(nominal))
    if abs(result["nominal"]["common_floor"] - case["common_floor"]) > 1e-10:
        raise ValueError("The counterexample does not reproduce")
    result["SPA_uniform"] = check(kernels(p, q1, radius1, oversample=n))
    result["SPA_limb"] = check(limb_rows(p, q1, radius1, cutoff=n))
    print("Solar models", result, flush=True)
    weight = _spectrum(p, q, radius, n, None, SPECTRUM)
    phase = p.phase(q)
    shifted = []
    for size in (0.001, 0.005, 0.01):
        for dx, dy in [(size, 0.0), (-size, 0.0), (0.0, size), (0.0, -size)]:
            h = _fold(weight, phase + np.array([dx, dy]), p, n)
            shifted.append(dict(offset_mm=[dx, dy], **check(h)))
    result["common_translations"] = shifted
    print("Most adverse shift", max(shifted, key=lambda r: r["common_floor"]), flush=True)
    result["coherent"] = []
    for side, order in resolutions:
        K = []
        E = []
        for i in range(3):
            row, energy = lookup(p, q[i], radius[i], side, order, cache)
            K.append(row)
            E.append(energy)
            print("Coherent", side, order, i, energy, flush=True)
        result["coherent"].append(
            dict(
                full_side=side * p.cells,
                order=order,
                rays_per_band=4 * order * order,
                energy_min=min(E),
                **check(np.asarray(K)),
            )
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("case", type=Path)
    parser.add_argument("--spa", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--waves", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    manifest = check_manifest(a.edition)
    case = json.loads(a.case.read_bytes())
    if (
        case["report_sha256"] != manifest["report.json"]
        or case["model_sha256"] != manifest["plate.npz"]
    ):
        raise ValueError("Different source edition")
    if a.cache:
        a.cache.mkdir(parents=True, exist_ok=True)
    levels = [(10, 3), (10, 4), (20, 4), (20, 5)] if a.waves else []
    data = evaluate(read(a.edition), case, reference(a.spa), a.cache, levels)
    data.update(source_sha256=sha256(a.case.read_bytes()).hexdigest(), reference_blob=PVLIB_BLOB)
    with a.out.open("x") as out:
        out.write(json_text(data))
    print(data["coherent"], flush=True)
