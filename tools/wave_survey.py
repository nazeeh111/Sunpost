"""Directly propagate a coherent aperture field at every released appointment.

Compare the alternative solver to the printed mask's nominal row on every
target. Save per-ray-set checkpoints for long runs. All optics are periodic
and ideal. Downstream screen losses remain in the photometric model.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from wave_reference import angular

from editions import LABELS
from sunpost.bundle import read
from sunpost.encode import quality, readback, report
from sunpost.project import json_text


def lookup(p, q, r, res, order, cache):
    import wave_reference

    model = Path(wave_reference.__file__).read_bytes()
    key = hashlib.sha256(model + repr((p, q.tolist(), float(r), res, order)).encode()).hexdigest()
    dest = None if cache is None else cache / (key + ".json")
    if dest and dest.exists():
        s = json.loads(dest.read_text())
        assert s["key"] == key
        h = np.array(s["power"])
        assert h.shape == (p.cells * p.cells,) and h.min() >= 0 and abs(h.sum() - 1) < 1e-11
        return h, s["energy"]
    h, energy = angular(p, q, r, res, order)
    if dest:
        s = json_text(dict(key=key, power=h, energy=energy))
        with dest.open("x", encoding="utf-8") as out:
            out.write(s)
    return h, energy


def run(folder, cache, res, order):
    d = read(folder)
    j, p, m = d.job, d.plate, d.mask
    q, mu = p.mount.project(j.vectors)
    full = []
    rows = []
    for i, (s, r) in enumerate(zip(q, j.radii)):
        h, mass = lookup(p, s, r, res, order, cache)
        delta = h - d.H[i]
        full.append(h)
        v = float(np.max(abs(m.patterns @ delta)))
        rows.append(
            dict(
                event=i + 1,
                tv=float(abs(delta).sum() / 2),
                max_response_change=v,
                energy_fraction=mass,
            )
        )
        print(folder.name, i + 1, round(rows[-1]["tv"], 6), round(v, 6), flush=True)
    H = np.array(full)
    measured = report(j, p, m, H, mu)
    qs = quality(j, measured)
    qs.update(
        wrong_pixels=int(np.sum((readback(H, m, p, j.light, mu)[0] > 0.5) != (j.targets > 0.5)))
        if j.binary
        else None
    )
    # Refine space and angle independently at each worst-case address.
    worst = int(np.argmax([x["max_response_change"] for x in rows]))
    points = [(res, order), (res, order + 1), (2 * res, order + 1), (2 * res, order + 2)]
    test = []
    previous = None
    for f, a in points:
        row, pow0 = lookup(p, q[worst], j.radii[worst], f, a, cache)
        change = None if previous is None else float(abs(row - previous).sum() / 2)
        test.append(
            dict(
                side=f * p.cells,
                order=a,
                rays=4 * a * a,
                energy_fraction=pow0,
                tv_vs_previous=change,
                tv_vs_compiler=float(abs(row - d.H[worst]).sum() / 2),
                max_response_change=float(abs((row - d.H[worst]) @ m.patterns.T).max()),
            )
        )
        print(folder.name, "refine", worst + 1, f, a, change, flush=True)
        previous = row
    return dict(
        side=p.cells * res,
        rays_per_wavelength=4 * order**2,
        events=rows,
        summary=qs,
        refined_event=worst + 1,
        refinement=test,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("editions", type=Path)
    p.add_argument("--cache", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--only", nargs="+", default=[k for k, _ in LABELS])
    p.add_argument("--res", type=int, default=10)
    p.add_argument("--order", type=int, default=3)
    a = p.parse_args()
    if a.cache:
        a.cache.mkdir(exist_ok=True, parents=True)
    a.out.mkdir(exist_ok=True, parents=True)
    for k in a.only:
        filename = a.out / (k + ".json")
        if filename.exists():
            raise SystemExit("Use a fresh destination or --only the remaining editions")
        r = run(a.editions / k, a.cache, a.res, a.order)
        with filename.open("x") as f:
            f.write(json_text(r))
