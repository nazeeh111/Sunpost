"""Future instrument data reduction for an unmodified contact-screen display."""

import csv
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import numpy as np

from .bundle import fingerprints, new_directory
from .encode import metrics, quality, readback
from .fabricate import art_svg, layout
from .project import json_text

FIELDS = ("event", "x", "y", "total", "shaded", "clear", "clear_shaded", "black", "black_shaded")


def plan(d, path):
    """Supply rear calibration positives and one blank data row per reading."""
    j = d.job
    shapes = layout(d)
    with new_directory(path) as out:
        for name, open_all in [("clear", True), ("black", False)]:
            holes = np.array([shapes.active]) if open_all else np.empty((0, 4))
            ref = replace(shapes, rear=holes)
            (out / (name + "-reference.svg")).write_text(
                art_svg(ref, False).replace("Rear code", name.title() + " reference")
            )
        with (out / "observations.csv").open("x", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(FIELDS)
            for idx in range(1, len(j.events) + 1):
                for y in range(1, j.size[1] + 1):
                    for x in range(1, j.size[0] + 1):
                        writer.writerow([idx, x, y] + [""] * 6)
        (out / "PROTOCOL.md").write_text(
            f"""# Future contact-screen measurements

This is an empty instrument template. No exposures have been made. Measure a
complete run for a single build. Copy observations.csv elsewhere before filling
it in. Leave the released drawings untouched. The grid uses 1-based event
indices from schedule.csv. Pixels start at top left from the diffuser side.

Use the ordinary front sheet and identical gap with three rear positives.
The two extra positives are calibration spares, substituting for the data
sheet on matched assemblies. Match their support, ink, diffuser and hood.
The black sheet has no active opening. The clear sheet opens the active
rectangle. Both follow the rear film mirror convention. Keep a fixed
non-see-through diffusing screen on every assembly. Observe only that screen.
Never look or aim a camera through these films at the Sun.

Measure simultaneous area averages over a full pixel. Record linear cd/m² at
the same magnification and gain, with black level removed. Record total and
shaded for the code, clear and clear_shaded for the clear reference, black and
black_shaded for the black reference. In each shaded reading, block the direct
beam only and keep the diffuse field as close to unchanged as possible.
Reject clipped data, cloud transients and unmatched references. Capture
flat fields and register to the physical pixel boundaries independently
of the expected artwork. Log time, gap, alignment, shade and illuminances
with the raw images. The tool cannot infer any of them.

Use only the bare two-mask display. The mixer or a third mask requires a
different calibration model. The correction uses clear fraction {j.light.clear:g}
and optical density {j.light.optical_density:g} unless overridden. Measure local
film samples. Record each independent repeat in its own complete CSV.
""",
            encoding="utf-8",
        )
        (out / "sha256.json").write_text(json_text(fingerprints(out)))
    return dict(samples=int(j.targets.size), output=str(path), state="blank")


def parse(job, path):
    table = np.full((*job.targets.shape, 6), np.nan)
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        if next(rows, []) != list(FIELDS):
            raise ValueError("Use the unmodified measurement header")
        for i, row in enumerate(rows, start=2):
            if len(row) != len(FIELDS):
                raise ValueError(f"Bad record at line {i}")
            event, x, y = [int(v) - 1 for v in row[:3]]
            index = event, y, x
            if any(a < 0 or a >= b for a, b in zip(index, job.targets.shape)):
                raise ValueError(f"Out-of-range event or pixel at line {i}")
            if not np.isnan(table[index][0]):
                raise ValueError(f"Duplicate event and pixel at line {i}")
            if any(not v.strip() for v in row[3:]):
                raise ValueError(f"Unfilled measurement at line {i}")
            obs = np.asarray(row[3:], float)
            if not np.isfinite(obs).all() or np.min(obs) < 0:
                raise ValueError(f"Expected finite nonnegative luminances at line {i}")
            table[index] = obs
    if not np.isfinite(table).all():
        raise ValueError("Incomplete run. Use one observation for every pixel at every event")
    return table


def reduce(d, observations, *, clear=None, density=None, reference_min=0.0):
    """Recover normalized direct response. Preserve out-of-range observations."""
    j, p = d.job, d.plate
    light = replace(
        j.light,
        clear=j.light.clear if clear is None else clear,
        optical_density=j.light.optical_density if density is None else density,
    )
    if reference_min < 0 or not np.isfinite(reference_min):
        raise ValueError("Use a nonnegative reference separation")
    table = parse(j, Path(observations))
    total, shaded, on, on_bg, off, off_bg = np.moveaxis(table, -1, 0)
    span = (on - on_bg) - (off - off_bg)
    if np.any(span <= reference_min):
        raise ValueError("Reference span at or below the required minimum")
    r = (total - shaded - (off - off_bg)) / span
    area = d.mask.pixels(d.mask.area)
    scale = light.black / (p.fill * (light.clear - light.black))
    T = r + scale * (r - area)
    if not np.isfinite(T).all():
        raise ValueError("Non-finite calibrated levels")
    _, mu = p.mount.project(j.vectors)
    model, _ = readback(d.H, d.mask, p, j.light, mu)
    details = [metrics(y, t, L) for y, t, L in zip(j.targets, T, total)]
    # Measured estimates can be negative or exceed one. Use absolute class
    # residuals so opposite errors cannot cancel within a class.
    for y, signal, row in zip(j.targets, T, details):
        if np.all((y == 0) | (y == 1)):
            row["class_error"] = max(
                float(np.mean(abs(signal[y == v] - v))) for v in (0, 1) if np.any(y == v)
            )
    result = dict(
        origin="user-supplied array, acquisition unverified",
        units="cd/m²",
        observations_sha256=sha256(Path(observations).read_bytes()).hexdigest(),
        clear=light.clear,
        optical_density=light.optical_density,
        samples=int(T.size),
        reference_min=float(span.min()),
        min_direct=float(T.min()),
        max_direct=float(T.max()),
        outside_unit_interval=int(np.sum((T < 0) | (T > 1))),
        model_mae=float(abs(T - model).mean()),
        peak_deviation=float(abs(T - model).max()),
        summary=quality(j, details),
        frames=details,
    )
    if j.binary:
        result["wrong_pixels"] = int(np.sum((T > 0.5) != (j.targets > 0.5)))
    return result
