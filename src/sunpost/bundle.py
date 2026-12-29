"""Self-contained print run directories with readback and deterministic manifests."""

import csv
import hashlib
import json
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

import numpy as np

from . import __version__
from .cloud import quota_code
from .decisions import program, replay
from .design import Design
from .encode import Mask, encode, quality, report, train_rows
from .fabricate import art_svg, from_svg, layout, write_fabrication
from .optics import Mount, Plate, kernels
from .project import as_job, json_text


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprints(folder):
    return {
        p.relative_to(folder).as_posix(): digest(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p != folder / "sha256.json" and p.name != ".DS_Store"
    }


@contextmanager
def new_directory(folder):
    """Claim a fresh folder exclusively. An interrupted run has no final manifest."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    yield folder


def _schedule(d, path):
    p, j = d.plate, d.job
    q, mu = p.mount.project(j.vectors)
    phases = p.phase(q)
    with path.open("w", encoding="utf-8", newline="") as file:
        w = csv.writer(file)
        w.writerow(
            [
                "event",
                "site",
                "scene",
                "frame",
                "utc",
                "local",
                "zone",
                "latitude_deg",
                "longitude_deg",
                "azimuth_deg",
                "elevation_deg",
                "incidence_deg",
                "radius_deg",
                "phase_x_mm",
                "phase_y_mm",
                "nominal_bright_cd_m2",
                "nominal_dark_cd_m2",
                "nominal_contrast",
                "nominal_mean_abs_error",
                "expected_mean_abs_error",
            ]
        )
        for i, e in enumerate(j.events):
            a, b = d.stats["frames"][i], d.stats["training_frames"][i]

            def safe(s):
                return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s

            w.writerow(
                [
                    i + 1,
                    safe(e.site.name),
                    safe(e.label),
                    e.frame + 1,
                    e.utc,
                    e.local,
                    e.site.zone,
                    e.site.lat,
                    e.site.lon,
                    e.sun.az,
                    e.sun.el,
                    float(np.rad2deg(np.arccos(np.clip(mu[i], -1, 1)))),
                    e.sun.radius,
                    *phases[i],
                    a["bright_cd"],
                    a["dark_cd"],
                    a["contrast"],
                    a["mae"],
                    b["mae"],
                ]
            )


def quota(d):
    layer = d.stats.get("cloud")
    if not layer:
        return None
    return np.asarray(layer["counts"])


def owners(d):
    return d.stats.get("assignment", {}).get("owners")


def read(folder):
    path = Path(folder)
    meta = json.loads((path / "plan.json").read_text(encoding="utf-8"))
    if meta.get("format") != "sunpost/1":
        raise ValueError("Expected a sunpost/1 print run")
    p = meta["plate"]
    p["mount"] = Mount(**p["mount"])
    p["offset"] = tuple(p["offset"])
    plate = Plate(**p)
    stats = json.loads((path / "report.json").read_text(encoding="utf-8"))
    with np.load(path / "plate.npz", allow_pickle=False) as data:
        job = as_job(meta["job"], data["targets"])
        mask = Mask(data["patterns"], data["index"])
        result = Design(job, plate, mask, data["H"], data["train"], stats)
    if (
        job.targets.ndim != 3
        or not len(job.events)
        or list(job.size) != meta["job"]["size"]
        or not np.all((0 <= job.targets) & (job.targets <= 1))
        or mask.index.dtype.kind not in "ui"
        or not np.isfinite(result.H).all()
        or not np.isfinite(result.train).all()
        or mask.patterns.dtype != bool
        or mask.patterns.ndim != 2
        or mask.patterns.shape[1] != plate.cells**2
        or mask.index.shape != job.targets.shape[1:]
        or np.any(mask.index < 0)
        or np.any(mask.index >= len(mask.patterns))
        or len(job.targets) != len(job.events)
        or result.H.shape != result.train.shape
        or result.H.shape != (len(job.events), plate.cells**2)
    ):
        raise ValueError("Inconsistent plate geometry")
    return result


def check_manifest(folder):
    """Check a completed local print run before reading stored model outputs."""
    folder = Path(folder)
    if not (folder / "sha256.json").is_file():
        raise ValueError("No completed print-run manifest. Check the output or use a new directory")
    original = json.loads((folder / "sha256.json").read_text(encoding="utf-8"))
    required = {
        "plan.json",
        "report.json",
        "plate.npz",
        "schedule.csv",
        "fabrication/front.svg",
        "fabrication/rear.svg",
        "fabrication/film-pair.pdf",
        "fabrication/spacer.stl",
        "fabrication/spacer.dxf",
        "fabrication/seats.csv",
        "fabrication/base.svg",
        "fabrication/BUILD.md",
    }
    if not isinstance(original, dict) or not required.issubset(original):
        raise ValueError("Incomplete print-run manifest")
    have = fingerprints(folder)
    changed = sorted(name for name, value in original.items() if have.get(name) != value)
    if changed:
        raise ValueError(f"Files changed or missing: {', '.join(changed)}")
    return original


def verify(folder, *, command=None, deep=True):
    """Recheck paths, image tiles, fixed point decisions and forward response."""
    folder = Path(folder)
    original = check_manifest(folder)
    d = read(folder)
    m = from_svg(folder / "fabrication", d)
    if not np.array_equal(m.raster(), d.mask.raster()):
        raise ValueError("Mask as printed differs from bundle")
    L = layout(d)
    for front, name in [(True, "front.svg"), (False, "rear.svg")]:
        if (folder / "fabrication" / name).read_text() != art_svg(L, front):
            raise ValueError("Artwork or fiducials changed")
    job, plate = d.job, d.plate
    out = dict(files=len(original), printed_tiles=m.raster().size, geometry=True)
    q, mu = plate.mount.project(job.vectors)
    if deep:
        from .solar import instant, solar

        last = None
        for e in job.events:
            if last is None or last.track != e.track:
                if e.frame != 0 or e.track != (0 if last is None else last.track + 1):
                    raise ValueError("Bad track or first frame index")
            elif (
                e.frame != last.frame + 1
                or e.site != last.site
                or instant(e.utc) <= instant(last.utc)
            ):
                raise ValueError("Invalid ordering of dated frames")
            if any(
                abs(a - b) > 1e-9
                for a, b in zip(vars(e.sun).values(), vars(solar(e.site, e.utc)).values())
            ):
                raise ValueError("Stored solar direction disagrees with the date and site")
            last = e
        osamp = d.stats["refinement"]
        ref = kernels(plate, q, job.radii, oversample=osamp)
        expected = train_rows(job, plate, osamp)
        if not (
            np.allclose(ref, d.H, atol=2e-10, rtol=0)
            and np.allclose(expected, d.train, atol=2e-10, rtol=0)
        ):
            raise ValueError("Response matrix mismatch")
        if "cloud" in d.stats:
            a = d.stats["cloud"]
            if "duplex" in d.stats:
                from .duplex import recheck

                inverse = recheck(d)
            else:
                inverse = quota_code(
                    job,
                    d.train,
                    np.asarray(a["target"]),
                    a["dark"],
                    a["bright"],
                    nominal=d.H,
                    limit=a["limit"],
                )
            from .cloud import sky_metrics, sky_screen

            computed_sky = sky_screen(d, a["diffuse_lux"], a["viewer_lux"])
            if not np.allclose(computed_sky, a["luminance"], atol=1.0e-8, rtol=1.0e-8):
                raise ValueError("Stored overcast light differs from the printed film")
            for field, value in sky_metrics(computed_sky, np.array(a["target"])).items():
                if value is None:
                    if a["overcast"][field] is not None:
                        raise ValueError("Unexpected overcast ratio")
                elif not np.isclose(value, a["overcast"][field]):
                    raise ValueError("Overcast measurement differs from the printed film")
            if not np.array_equal(inverse.pixels(inverse.patterns.sum(axis=1)), quota(d)):
                raise ValueError("Stored area quotas do not match recomputed direct constraints")
        elif owners(d) is not None:
            from .ownership import encode_assigned

            inverse = encode_assigned(job, d.H, d.train, owners(d))
        else:
            inverse = encode(job, plate, d.train)
        if not np.array_equal(inverse.raster(), m.raster()):
            raise ValueError("Recompilation disagrees with artwork")
        out["recomputed"] = True
    for name, H in [("nominal", d.H), ("expected", d.train)]:
        rows = report(job, plate, m, H, mu)
        measured = quality(job, rows)
        if deep:
            saved = d.stats["frames" if name == "nominal" else "training_frames"]
            if len(rows) != len(saved):
                raise ValueError("Wrong number of scored frames")
            for actual, stored in zip(rows, saved):
                for field, value in actual.items():
                    if (value is None) != (stored[field] is None) or (
                        value is not None
                        and not np.isclose(value, stored[field], atol=1e-8, rtol=1e-8)
                    ):
                        raise ValueError(f"{name} frame score differs from artwork")
            from .capacity import capacity

            calculated = capacity(H, job.search.error)
            recorded = d.stats["nominal_capacity" if name == "nominal" else "capacity"]
            lower = calculated["lower"] if owners(d) is None else len(job.events)
            if lower != recorded["lower"] or calculated["upper"] != recorded["upper"]:
                raise ValueError("Capacity of the stored channel changed")
        for key, value in measured.items():
            if value is None:
                if d.stats[name][key] is not None:
                    raise ValueError(f"{name} {key} missing")
            elif not np.isclose(value, d.stats[name][key], atol=1e-8, rtol=1e-8):
                raise ValueError(f"{name} {key} differs from the printed film")
        out[name] = measured
    if d.stats["meets"] != (out["nominal"]["meets"] and out["expected"]["meets"]):
        raise ValueError("Conflicting quality verdict")
    if job.binary:
        if "duplex" in d.stats:
            from .duplex import questions

            out["rattle" if command is not None else "questions"] = questions(d, m, command)
        elif command is not None:
            out["rattle"] = replay(
                job, plate, d.train, m, command, quota=quota(d), owners=owners(d)
            )
        else:
            out["questions"] = program(job, plate, d.train, m, quota=quota(d), owners=owners(d))[2]
        if "rattle.json" in original:
            receipt = json.loads((folder / "rattle.json").read_text())
            checked = out["rattle" if command is not None else "questions"]
            if any(receipt.get(k) != v for k, v in checked.items()):
                raise ValueError("Receipt disagrees with reconstructed Rattle questions")
    elif command is not None:
        raise ValueError("Rattle decisions apply only to binary and dithered jobs")
    return out


def save(d, folder, *, command=None, viewer=True, extra=None):
    from .viewer import html

    with new_directory(folder) as out:
        plan = dict(
            format="sunpost/1", version=__version__, job=d.job.metadata(), plate=asdict(d.plate)
        )
        (out / "plan.json").write_text(json_text(plan), encoding="utf-8")
        (out / "report.json").write_text(json_text(d.stats), encoding="utf-8")
        np.savez_compressed(
            out / "plate.npz",
            targets=d.job.targets,
            patterns=d.mask.patterns,
            index=d.mask.index,
            H=d.H,
            train=d.train,
        )
        _schedule(d, out / "schedule.csv")
        write_fabrication(d, out / "fabrication")
        if viewer:
            (out / "viewer.html").write_text(html(d, out), encoding="utf-8")
        if extra:
            for key, val in extra.items():
                if not key.isidentifier():
                    raise ValueError("Evidence name must be an identifier")
                file = out / (key + ".json")
                if file.exists() or key == "sha256":
                    raise ValueError("Cannot replace a print-run file")
                file.write_text(json_text(val))
        if command is not None:
            printed = from_svg(out / "fabrication", d)
            if "duplex" in d.stats:
                from .duplex import questions

                decision = questions(d, printed, command)
            else:
                decision = replay(
                    d.job, d.plate, d.train, printed, command, quota=quota(d), owners=owners(d)
                )
            (out / "rattle.json").write_text(json_text(decision))
        (out / "sha256.json").write_text(json_text(fingerprints(out)), encoding="utf-8")
        verify(out, deep=False)
    return Path(folder)
