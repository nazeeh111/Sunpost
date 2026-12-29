"""Replay the same 256 unadjusted and gauge-adjusted builds on a second print.

The receptor code changes. Absolute aperture, geometry, model and simulated
readings must match. Write resumable pairs keyed by the actual files.
"""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
from gauge_trials import NOISE, adjust, observe

from sunpost.bundle import check_manifest, digest, read
from sunpost.cloud import irradiance
from sunpost.project import json_text
from sunpost.stress import _opening_coeffs, _read, _table


def transition(first, second):
    a, b = np.asarray(first, bool), np.asarray(second, bool)
    if not len(a) or a.ndim != 1 or b.shape != a.shape:
        raise ValueError("Two matched sets of build classifications are required")
    return dict(
        before=int(a.sum()),
        after=int(b.sum()),
        both=int((a & b).sum()),
        failed_both=int((~a & ~b).sum()),
        gained=int((~a & b).sum()),
        lost=int((a & ~b).sum()),
    )


def run(a):
    if not __debug__:
        raise ValueError("Keep Python assertions enabled")
    first = check_manifest(a.original)
    last = check_manifest(a.revised)
    for key in ("plan.json", "fabrication/front.svg", "fabrication/seats.csv"):
        assert first[key] == last[key]
    d = read(a.revised)
    left = read(a.original)
    assert d.plate == left.plate and np.array_equal(d.job.targets, left.job.targets)
    assert not np.array_equal(d.mask.raster(), left.mask.raster())
    raw = json.loads(a.assembly.read_bytes())
    original = json.loads(a.gauges.read_bytes())
    assert raw["count"] == original["count"] == len(raw["trials"]) == len(original["trials"]) == 256
    assert raw["seed"] == original["assembly_seed"] and original["assumptions"] == NOISE
    assert raw["source"] == {
        k: first[k] for k in ("plan.json", "plate.npz", "fabrication/rear.svg")
    }
    assert (raw["grid"], raw["oversample"]) == (3, 3)
    rng = np.random.default_rng(original["noise_seed"])
    co = {grow: _opening_coeffs(d.mask, grow) for grow in (True, False)}
    sky = _table(irradiance(d), d.plate.cells).astype(np.float32)
    identity = dict(
        original=first["plate.npz"],
        revised=last["plate.npz"],
        report=last["report.json"],
        assembly=digest(a.assembly),
        gauges=digest(a.gauges),
        code=digest(Path(__file__)),
        stress=digest(Path(__file__).parents[1] / "src/sunpost/stress.py"),
    )
    key = sha256(json_text(identity).encode()).hexdigest()
    a.cache.mkdir(exist_ok=True, parents=True)
    results = []
    for i, (prev, g) in enumerate(zip(raw["trials"], original["trials"], strict=True)):
        sample = np.array(prev["sample"])
        assert prev["sample"] == g["raw"] and prev["meets"] == g["passed_before"]
        # The gauge uses its own border. Verify independently that changed
        # interior art makes no difference to readings or inferred movement.
        readings = observe(d, sample, rng)
        assert np.allclose(readings, g["readings"], rtol=1e-11, atol=1e-14)
        fit, moves = adjust(d, readings)
        assert (fit is None) == (g["fit"] is None) and np.array_equal(moves, g["correction"])
        registered = sample.copy()
        registered[[5, 6, 9]] += moves
        assert np.array_equal(registered, g["final"])
        out = a.cache / f"{key}-{i:03d}.json"
        if out.exists():
            data = json.loads(out.read_text())
            assert data["key"] == key and data["index"] == i and data["sample"] == g["raw"]
            assert data["adjusted_sample"] == g["final"]
        else:

            def score(x):
                return _read(d, x, co, grid=3, oversample=3, sky_map=sky)

            data = dict(
                index=i,
                key=key,
                sample=g["raw"],
                adjusted_sample=g["final"],
                raw=score(sample),
                adjusted=score(registered),
            )
            with out.open("x") as stream:
                stream.write(json_text(data))
        results.append(data)
        if i % 8 == 7:
            print("Paired builds", i + 1, flush=True)

    def passes(rows):
        return [r["meets"] for r in rows]

    old = passes(raw["trials"])
    corrected = passes(g["outcome"] for g in original["trials"])
    new = passes(t["raw"] for t in results)
    final = passes(t["adjusted"] for t in results)
    assert sum(old) == original["pre"] and sum(corrected) == original["post"]

    def quality(field):
        draws = [r[field] for r in results]
        return dict(
            exact=sum(r["wrong_pixels"] == 0 for r in draws),
            worst_ratio=min(r["min_contrast"] for r in draws),
            worst_class_error=max(r["worst_class_error"] for r in draws),
            worst_cloud_ratio=min(r["overcast_worst_ratio"] for r in draws),
        )

    return dict(
        assumptions="Paired simulated builds at all 21 sunny centers, no experimental data.",
        source=identity,
        count=len(results),
        sample_order=raw["sample_order"],
        raw_quality=quality("raw"),
        adjusted_quality=quality("adjusted"),
        original_gauge=transition(old, corrected),
        revised_gauge=transition(new, final),
        raw_comparison=transition(old, new),
        adjusted_comparison=transition(corrected, final),
        trials=results,
    )


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("original", type=Path)
    p.add_argument("revised", type=Path)
    p.add_argument("--assembly", type=Path, default=root / "studies/assembly/duplex.json")
    p.add_argument("--gauges", type=Path, default=root / "studies/gauge-trials.json")
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    result = run(a)
    with a.out.open("x") as f:
        f.write(json_text(result))
    print(result["revised_gauge"])
