"""Recompile all 16 user-provided frames for a date interval, with held-out days.

Prints numerical evidence only. The attached movie is not redistributed.
"""

import argparse
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from check_original import (
    CENTRES,
    LOCATIONS,
    Direct,
    extract,
    scores,
    time_at_hour_angle,
)

from sunpost.encode import encode, quality, readback, report
from sunpost.optics import Lighting, Plate, Tolerance, kernels, pad_counts
from sunpost.project import Event, Job, Search, json_text
from sunpost.solar import Mount, solar


def events(days):
    result = []
    for j in days:
        text = (date(2027, 3, 20) + timedelta(days=j)).isoformat()
        for track, loc in enumerate(LOCATIONS):
            for frame, minute in enumerate(CENTRES):
                dt = time_at_hour_angle(loc, text, minute)
                result.append(Event(loc, dt.isoformat(), "Flight", solar(loc, dt), track, frame))
    return result


def evaluate(job, p, m, os=3):
    q, mu = p.mount.project(job.vectors)
    H = kernels(p, q, job.radii, oversample=os)
    T, L = readback(H, m, p, job.light, mu)
    qs = quality(job, report(job, p, m, H, mu))
    return scores(T.reshape(-1, 576), job.targets.astype(bool).reshape(-1, 576)), qs, T


def study(path):
    raw = extract(path)
    original = Direct(raw)
    y = np.array(raw["targets"], dtype=float).reshape(16, 18, 32)
    # Center day + extremes and interior training samples. Even offsets except 0
    # never enter the inverse design. Half-day asymmetry follows the true Sun.
    train = [-5, -3, -1, 0, 1, 3, 5]
    trial = list(range(-8, 9))
    all_events = events(trial)
    sun = {i: all_events[k * 16 : (k + 1) * 16] for k, i in enumerate(trial)}

    def project(days):
        return Job(
            "Flight / date interval",
            sum([sun[i] for i in days], []),
            np.tile(y, (len(days), 1, 1)),
            search=Search(max_plate_mm=[271, 170], error=0.1, contrast=3),
            light=Lighting(viewer_lux=60),
            tol=Tolerance(),
        )

    training = project(train)
    # One common pole-facing mount, fixed lattice. All choices and failures retained.
    mount = Mount(180, 55.4)
    q, mu = mount.project(training.vectors)
    rows = []
    candidates = []
    for z, pitch in [(8, 4.8), (9, 5.4), (10.5, 6.3), (12, 7.2)]:
        for width in [0.22, 0.28, 0.34, 0.40]:
            p = Plate(pitch, 48, z, width, mount)
            extent = (np.array(training.size) + 2 * pad_counts(p, q)) * pitch + 8
            if np.any(extent > np.asarray(training.search.max_plate_mm)):
                continue
            robust = kernels(p, q, training.radii, oversample=2, tol=training.tol)
            m = encode(training, p, robust)
            risk = quality(training, report(training, p, m, robust, mu))
            sc, nominal, T = evaluate(training, p, m, os=2)
            rows.append(
                dict(
                    plate=asdict(p),
                    footprint=extent,
                    geometric_fill=p.fill,
                    fit=nominal,
                    marginal=risk,
                    match=sc,
                )
            )
            # Prefer zero threshold failures then best worst-mean class error
            # among candidates clearing 3:1, then lower excess at weak contrast.
            rank = (
                sc["wrong_pixels"],
                max(0, 3 - nominal["min_contrast"]),
                risk["worst_class_error"] - 0.015 * np.log(nominal["min_contrast"]),
            )
            candidates.append((rank, p))
            print(z, width, rank, flush=True)
    _, p = min(candidates, key=lambda c: c[0])
    robust = kernels(p, q, training.radii, oversample=4, tol=training.tol)
    m = encode(training, p, robust)
    print("selected", p, flush=True)
    comparison = []
    for day in trial:
        j = project([day])
        old = np.array(
            [original.read(e.sun.vector * [1, -1, 1], radius=e.sun.radius) for e in j.events]
        )
        baseline = scores(old, j.y.astype(bool))
        updated, qs, T = evaluate(j, p, m, os=4)
        comparison.append(
            dict(
                offset=day,
                fit_day=day in train,
                utc0=j.events[0].utc,
                original=baseline,
                compiled=updated,
                quality=qs,
            )
        )
        print(day, baseline["exact_frames"], updated["exact_frames"], flush=True)
    return dict(
        protocol="same target arrays and equal hour angles at both sites",
        training_day_offsets=train,
        comparison=comparison,
        selected=asdict(p),
        geometric_fill=p.fill,
        grid=rows,
        light=asdict(training.light),
        tolerance=asdict(training.tol),
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("source", type=Path)
    a.add_argument("--out", type=Path, required=True)
    opts = a.parse_args()
    opts.out.write_text(json_text(study(opts.source)))
