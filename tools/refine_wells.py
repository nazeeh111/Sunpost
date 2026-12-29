"""Test a finer width grid against on-film, contact and mixed-screen constraints."""

import json
from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path

from pack_wells import rounded

from sunpost.design import design
from sunpost.mixer import Mixer, transport, verdict
from sunpost.motion import assess, trajectory
from sunpost.project import json_text, load


def refine(path, study, widths):
    j = load(path)
    options = json.loads(study.read_text())["shortlist"]
    rows = []
    for option in options:
        for width in widths:
            trial = rounded(j, option, width)
            d = design(trial)
            m = Mixer(height=1.75 * d.plate.feature * (d.plate.cells - 2))
            eta, _ = transport(d.plate, m, matrix=False)
            nom = verdict(d, m, eta)
            robust = verdict(d, m, eta, expected=True)
            mx = max(z["max_error"] for z in d.stats["training_frames"] + d.stats["frames"])
            mxx = max(mx, nom["max_direct_error"], robust["max_direct_error"])
            c = min(nom["min_contrast"], robust["min_contrast"])
            passes = (
                c >= j.search.contrast
                and mxx <= j.search.error
                and d.stats["meets"]
                and d.stats["capacity"]["min_partition_success"] >= 1 - j.search.error
            )
            motion = assess(d, trajectory(d, 8), details=False) if passes else None
            print(option["seed"], width, round(c, 4), round(mxx, 4), passes, flush=True)
            rows.append(
                dict(
                    plate=asdict(d.plate),
                    proposal=option["seed"],
                    worst_bit=mx,
                    min_hit=d.stats["capacity"]["min_partition_success"],
                    contact=d.stats["expected"],
                    nominal=nom,
                    expected=robust,
                    eligible=passes,
                    motion=motion,
                )
            )
    return rows


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("study", type=Path)
    p.add_argument("--widths", nargs="+", type=float, default=[0.31, 0.32, 0.325, 0.33])
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    result = refine(a.job, a.study, a.widths)
    with a.out.open("x") as file:
        file.write(json_text(result))
