"""Read back the alternate timing print. Check all changes against the first pair."""

import argparse
import json
from pathlib import Path

import numpy as np
from check_artifacts import certify

from sunpost.bundle import check_manifest, read
from sunpost.project import json_text


def audit(original, alternate, mapping, command=None):
    first = check_manifest(original)
    second = check_manifest(alternate)
    unchanged = [
        "plan.json",
        "fabrication/front.svg",
        "fabrication/spacer.stl",
        "fabrication/spacer.dxf",
        "fabrication/base.svg",
        "fabrication/seats.csv",
    ]
    assert all(first[k] == second[k] for k in unchanged)
    assert first["fabrication/rear.svg"] != second["fabrication/rear.svg"]
    d = read(original)
    v = read(alternate)
    assert v.plate == d.plate
    assert np.array_equal(d.H, v.H) and np.array_equal(d.train, v.train)
    assert np.array_equal(d.job.targets, v.job.targets)
    assert np.array_equal(d.stats["cloud"]["target"], v.stats["cloud"]["target"])
    assert np.array_equal(d.stats["cloud"]["counts"], v.stats["cloud"]["counts"])
    labels = np.asarray(json.loads(mapping.read_text()))
    assert np.array_equal(v.stats["duplex"]["mapping"], labels)
    changed_labels = int((labels != np.asarray(d.stats["duplex"]["mapping"])).sum())
    changed_tiles = int((d.mask.raster() != v.mask.raster()).sum())
    fields = certify(
        alternate.parent, alternate / "viewer.html", command, labels=[(alternate.name, v.job.title)]
    )[alternate.name]
    return dict(
        unchanged={k: second[k] for k in unchanged},
        rear_before=first["fabrication/rear.svg"],
        rear_after=second["fabrication/rear.svg"],
        changed_labels=changed_labels,
        changed_physical_tiles=changed_tiles,
        unchanged_image_schedule=True,
        unchanged_pixel_areas=True,
        **fields,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("original", type=Path)
    p.add_argument("alternate", type=Path)
    p.add_argument("mapping", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rattle", type=Path)
    p.add_argument("--runner", type=Path)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    if a.out.exists():
        raise FileExistsError(a.out)
    cmd = (
        ([str(a.runner.resolve())] if a.runner else []) + [str(a.rattle.resolve())]
        if a.rattle
        else None
    )
    result = audit(a.original, a.alternate, a.mapping, cmd)
    with a.out.open("x") as f:
        f.write(json_text(result))
    print("Changed", result["changed_labels"], result["changed_physical_tiles"])
