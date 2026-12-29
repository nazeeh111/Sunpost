"""Forward checks of the three moving latitude bands and mistimed controls.

Evaluate a full turn on an offset grid, alternately on both edges of each band.
Independently substitute pvlib SPA and measured limb profiles while keeping
the same print, UTC, latitude, pressure, temperature and registration.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import numpy as np
from fade_witness import group_minima
from solar_shape import PVLIB_BLOB, limb_rows, rays, reference

from sunpost.bundle import check_manifest, digest, read
from sunpost.encode import readback
from sunpost.optics import kernels
from sunpost.project import json_text
from sunpost.solar import instant, solar
from sunpost.tour import transport


def trajectory(d, report, count):
    lat = report["band"]["half_width_deg"]
    shift = report["band"]["extra_shift_mm"]
    clock = report["clock_s"]
    job = d.job
    for k in range(count):
        change = (k + 0.5) * 360 / count - 180
        direction = 1 if k % 2 == 0 else -1
        for track in range(3):
            seq = [(i + 1, x) for i, x in enumerate(job.events) if x.track == track]
            origin = seq[0][1].site
            start = instant(seq[0][1].utc)
            mid = instant(seq[3][1].utc)
            assert len(seq) == 7 and all(
                instant(e.utc) == start + timedelta(seconds=i * 720) for i, (_, e) in enumerate(seq)
            )
            site = replace(
                origin,
                lat=origin.lat + direction * lat,
                lon=(origin.lon + change + 180) % 360 - 180,
            )
            delay = transport(mid, origin.lon, site.lon)
            times = [
                start + timedelta(seconds=delay + direction * clock + k * 360) for k in range(13)
            ]
            phases = [0.0, 0.5] * 6 + [1.0]
            ids = [seq[min(5, i // 2)][0] for i in range(13)]
            off = np.array([direction, 1 if (k // 2) % 2 else -1]) * shift
            yield (
                dict(
                    track=track + 1,
                    source=origin.name,
                    lon=site.lon,
                    lat=site.lat,
                    clock=direction * clock,
                    dx=off[0],
                    dy=off[1],
                    utc=times[0].isoformat(),
                    shift_s=delay,
                ),
                site,
                times,
                ids,
                phases,
                off,
            )


def summarize(d, H, mu, ids, mix):
    low = group_minima(d, H, ids)
    defect = np.maximum.reduce([1 - mix - low[:, 0], mix - low[:, 1], 1 - low[:, 2]])
    y = d.job.y
    expected = y[ids - 1] * (1 - mix[:, None]) + y[ids] * mix[:, None]
    T, L = readback(H, d.mask, d.plate, d.job.light, mu)
    T = T.reshape(len(H), -1)
    assert np.max(abs(T - expected) - defect[:, None]) < 1.0e-10
    center = (mix == 0) | (mix == 1)
    errors = ((T > 0.5) != (expected > 0.5)) & center[:, None]
    hits = []
    for i in range(0, len(H), 13):
        span = slice(i, i + 13)
        hits.append(
            dict(
                worst=defect[span].max(),
                scheduled_wrong=int(errors[span].sum()),
                actual_max=abs(T[span] - expected[span]).max(),
            )
        )
    return dict(
        worst=float(defect.max()),
        actual_max=float(abs(T - expected).max()),
        scheduled_wrong=int(errors.sum()),
        center_tests=int(center.sum() * T.shape[1]),
        within_tenth=int((defect <= 0.1).sum()),
        first_worst=int(defect.argmax()),
        cases=hits,
    )


def study(d, report, fade, spa, count, cutoff):
    if count < 4 or count % 4:
        raise ValueError("Use a positive multiple of four, at least four")
    samples = []
    ids = []
    mix = []
    regs = []
    vectors = []
    radii = []
    reference_vectors = []
    rr = []
    for sample, site, times, events, phases, offset in trajectory(d, report, count):
        suns = [solar(site, t) for t in times]
        vectors.extend(s.vector for s in suns)
        radii.extend(s.radius for s in suns)
        other, angular_size = rays(spa, site, times)
        reference_vectors.extend(other)
        rr.extend(angular_size)
        ids.extend(events)
        mix.extend([fade["common_fade"][round(v * 120)] / fade["unit"] for v in phases])
        regs.extend([offset] * len(times))
        samples.append(sample)
    p = d.plate
    q, mu = p.mount.project(vectors)
    alt, mux = p.mount.project(reference_vectors)
    entries = np.asarray(ids)
    f = np.array(mix)
    offsets = np.array(regs)
    max_change = float(
        np.max(
            np.degrees(
                np.arccos(np.clip(np.sum(np.array(vectors) * reference_vectors, 1), -1.0, 1.0))
            )
        )
    )
    chunks = []
    for i in range(0, len(entries), 52):
        block = slice(i, i + 52)
        chunks.append(
            kernels(
                p,
                q[block],
                np.asarray(radii)[block],
                oversample=cutoff,
                registration=offsets[block],
            )
        )
        print("uniform", i, flush=True)
    own = summarize(d, np.concatenate(chunks), mu, entries, f)
    del chunks
    inputs = np.array(rr)
    # p.offset translates the point spread after projection. Group equal
    # registrations to use one affine offset per limb integration.
    changed = np.empty((len(entries), p.cells**2))
    for delta in np.unique(offsets, axis=0):
        rows = (offsets == delta).all(1)
        moved = replace(p, offset=tuple(np.array(p.offset) + delta))
        for kind in np.array_split(np.flatnonzero(rows), max(1, int(np.ceil(rows.sum() / 52)))):
            changed[kind] = limb_rows(moved, alt[kind], inputs[kind], cutoff=cutoff)
            print("SPA + limb", delta, len(kind), flush=True)
    ref = summarize(d, changed, mux, entries, f)
    return dict(
        samples=samples,
        longitude_count=count,
        cutoff=cutoff,
        appointments=len(entries),
        error="Maximum worst signed direct error against the same shared monotone fade. Threshold tests use only scheduled centers.",
        reference_blob=PVLIB_BLOB,
        max_solar_separation_deg=max_change,
        model=own,
        alternate=ref,
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("plate", type=Path)
    a.add_argument("report", type=Path)
    a.add_argument("fade", type=Path)
    a.add_argument("--spa", type=Path)
    a.add_argument("--count", type=int, default=24)
    a.add_argument("--cutoff", type=int, default=4)
    a.add_argument("--out", type=Path, required=True)
    args = a.parse_args()
    if not __debug__:
        raise SystemExit("Keep assertions enabled")
    if args.out.exists():
        raise FileExistsError(args.out)
    hashes = check_manifest(args.plate)
    report = json.loads(args.report.read_text())
    if report["fade_sha256"] != digest(args.fade):
        raise ValueError("The curve has changed")
    result = study(
        read(args.plate),
        report,
        json.loads(args.fade.read_text()),
        reference(args.spa),
        args.count,
        args.cutoff,
    )
    result.update(source=hashes["plate.npz"], report_sha256=digest(args.report))
    with args.out.open("x") as stream:
        stream.write(json_text(result))
    print(result["model"]["worst"], result["alternate"]["worst"], flush=True)
