"""Command line interface. No network access, automatic publication or device control."""

import argparse
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from . import __version__
from .bundle import check_manifest, read, save, verify
from .cloud import cloud
from .design import Incompatible, design, preflight, rough
from .project import json_text, load
from .render import render
from .schedule import suggest
from .solar import Site, solar
from .stress import lighting_sweep, stress


def checker_args(p):
    p.add_argument("--rattle", type=Path, help="trusted, proof-built sunpost-check executable")
    p.add_argument("--runner", type=Path, help="optional single local launcher for that executable")


def output_args(p):
    p.add_argument("-o", "--out", type=Path, required=True, help="new output directory")
    p.add_argument(
        "--trials", type=int, default=0, help="stress-test this many builds at scheduled times"
    )
    p.add_argument("--seed", type=int, default=72)
    p.add_argument(
        "--allow-low-quality",
        action="store_true",
        help="retain a best effort despite missed optical thresholds",
    )
    checker_args(p)


def parser():
    p = argparse.ArgumentParser(
        prog="sunpost", description="Compile sunlight, site and time into two static masks."
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="action", required=True)
    from .daily import add_commands

    add_commands(sub, checker_args)
    from .route import arguments

    arguments(sub, checker_args)
    a = sub.add_parser("check", help="screen directions and rank geometry, no mask output")
    a.add_argument("job", type=Path)
    a = sub.add_parser("compile", help="compile an image schedule into a single physical design")
    a.add_argument("job", type=Path)
    a.add_argument(
        "--independent",
        action="store_true",
        help="reserve disjoint tile sets for every binary frame",
    )
    a.add_argument(
        "--plate",
        type=Path,
        help="with --independent, inherit a verified edition's front film and mount",
    )
    a.add_argument(
        "--owners",
        type=Path,
        help="with --independent, supply zero-based tile owners in a JSON list",
    )
    a.add_argument(
        "--flex",
        type=int,
        default=0,
        metavar="MIN",
        help="allow whole-track clock shifts of up to this many minutes",
    )
    a.add_argument("--step", type=int, default=4, help="grid step in minutes with --flex")
    output_args(a)
    a = sub.add_parser("duplex", help="pair complementary tiles for an independent diffuse picture")
    a.add_argument("edition", type=Path, help="binary directional parent")
    a.add_argument("image", type=Path, help="common overcast still")
    a.add_argument("--limit", type=float, help="target direct core error, at most the job limit")
    a.add_argument(
        "--bridge", type=float, help="also protect common pixels between frames at this error"
    )
    a.add_argument("--segments", type=int, default=4)
    a.add_argument("--mapping", type=Path, help="use a saved JSON list of signed tile owners")
    a.add_argument("--minimum", type=float, default=1.5, help="minimum worst overcast contrast")
    a.add_argument("--diffuse", type=float, default=18000.0)
    a.add_argument("--room", type=float, default=10.0)
    output_args(a)
    a = sub.add_parser("cloud", help="add a diffuse-light still to a compiled binary design")
    a.add_argument("edition", type=Path)
    a.add_argument("image", type=Path)
    a.add_argument("--dark", type=float, default=0.24)
    a.add_argument("--bright", type=float, default=0.68)
    a.add_argument(
        "--limit",
        type=float,
        default=0.09,
        help="per-bit direct error ceiling at nominal and expected response",
    )
    a.add_argument(
        "--diffuse", type=float, default=18000.0, help="incident diffuse lux on the front"
    )
    a.add_argument("--room", type=float, default=25.0, help="viewer-side lux for the overcast case")
    output_args(a)
    a = sub.add_parser("verify", help="decode SVGs, recompile decisions and compare model output")
    a.add_argument("edition", type=Path)
    checker_args(a)
    a = sub.add_parser(
        "motion", help="sample physical playback between frames, optionally compare hold windows"
    )
    a.add_argument("edition", type=Path)
    a.add_argument("--segments", type=int, default=16)
    a.add_argument("--scan", nargs="+", type=int, metavar="SECONDS")
    a.add_argument("--out", type=Path)
    a = sub.add_parser("smooth", help="recompile at fixed geometry to reduce between-frame dimming")
    a.add_argument("edition", type=Path)
    a.add_argument("--segments", type=int, default=16)
    a.add_argument("--scan", nargs="+", type=int, metavar="SECONDS")
    output_args(a)
    a = sub.add_parser(
        "stress", help="predict build sensitivity and ambient limits for an existing mask"
    )
    a.add_argument("edition", type=Path)
    a.add_argument("--trials", type=int, default=64)
    a.add_argument("--seed", type=int, default=72)
    a.add_argument("--grid", type=int, default=3)
    a.add_argument("--oversample", type=int, default=2)
    a.add_argument("--out", type=Path)
    a = sub.add_parser(
        "mixer", help="test or export hollow reflective cells for the contact screen"
    )
    a.add_argument("edition", type=Path)
    a.add_argument("-o", "--out", type=Path)
    a.add_argument("--ratios", type=float, nargs="+", help="Depth divided by internal width")
    a.add_argument("--rim", type=int, default=1, help="Half wall thickness in rear tiles")
    a.add_argument("--reflectance", type=float, default=0.92)
    a.add_argument("--exit-transmit", type=float, default=0.65)
    a.add_argument("--uniformity", type=float, default=0.80)
    a.add_argument(
        "--continuity",
        type=float,
        default=0.90,
        help="Minimum fraction of peak open-field light over the path",
    )
    a.add_argument("--segments", type=int, default=24)
    a = sub.add_parser("gate", help="test a third layer against repeated mask phases")
    a.add_argument("edition", type=Path)
    a.add_argument("-o", "--out", type=Path, required=True)
    a.add_argument("--minimum", type=float, default=0.94)
    a.add_argument("--fractions", type=float, nargs="+", help="distances as fractions of the gap")
    a = sub.add_parser(
        "tour",
        help="match a track's mid-show solar time at a new longitude and test the fixed print",
    )
    a.add_argument("edition", type=Path)
    a.add_argument("--track", type=int, default=1, help="one-based track number")
    a.add_argument(
        "--longitude", type=float, required=True, help="destination longitude in degrees east"
    )
    a.add_argument(
        "--latitude",
        type=float,
        help="destination latitude in degrees north, defaults to the track",
    )
    a.add_argument("--zone", default="UTC", help="IANA time zone at the destination")
    a.add_argument("--days", type=int, default=0, help="additional whole apparent solar days")
    a.add_argument("--offset", type=float, default=0.0, help="additional time error in seconds")
    a.add_argument("--out", type=Path)
    a = sub.add_parser("aliases", help="invert a direction into another site at a specified UTC")
    a.add_argument("edition", type=Path)
    a.add_argument("--event", type=int, default=1, help="1-based row in schedule.csv")
    a.add_argument("--at", help="UTC time or timestamp with offset, defaults to the same instant")
    a = sub.add_parser("gauge", help="add commissioning windows outside the active image")
    a.add_argument("edition", type=Path)
    a.add_argument("-o", "--out", type=Path, required=True)
    a = sub.add_parser("align", help="estimate registration from 16 split-window readings")
    a.add_argument("edition", type=Path)
    a.add_argument("readings", type=Path)
    a.add_argument(
        "--radius", type=float, default=0.25, help="test source angular radius in degrees"
    )
    a = sub.add_parser("bench", help="blank future measurement sheet and two calibration positives")
    a.add_argument("edition", type=Path)
    a.add_argument("-o", "--out", type=Path, required=True)
    a = sub.add_parser(
        "reduce", help="compare a complete linear photometry CSV with a contact-screen prediction"
    )
    a.add_argument("edition", type=Path)
    a.add_argument("observations", type=Path)
    a.add_argument("--clear", type=float)
    a.add_argument("--density", type=float)
    a.add_argument("--reference-min", type=float, default=0)
    a = sub.add_parser("capacity", help="print bounds for the selected appointments")
    a.add_argument("edition", type=Path)
    a.add_argument("--nominal", action="store_true")
    a.add_argument(
        "--chains",
        action="store_true",
        help="also bound independent subsequences within each track",
    )
    a = sub.add_parser(
        "photons", help="estimate information and read errors for an ideal photon counter"
    )
    a.add_argument("edition", type=Path)
    a.add_argument(
        "--gain", type=float, required=True, help="expected electrons per cd/m² per sample"
    )
    a.add_argument("--dark", type=float, default=0.0, help="mean background count, in electrons")
    a.add_argument(
        "--failure",
        type=float,
        default=0.05,
        help="total probability budget for one or more errors",
    )
    a.add_argument("--out", type=Path)
    a = sub.add_parser(
        "weather", help="bound all-word contrast between sunny and cloudy illumination presets"
    )
    a.add_argument("edition", type=Path)
    a.add_argument("--steps", type=int, default=20)
    a.add_argument("--sun-ratio", type=float)
    a.add_argument("--sky-ratio", type=float)
    a.add_argument("--out", type=Path)
    a = sub.add_parser("studio", help="export an offline artwork editor for a paired plate")
    a.add_argument("edition", type=Path)
    a.add_argument("-o", "--out", type=Path, required=True)
    a.add_argument("--segments", type=int, default=12, help="time subdivisions per interval")
    a = sub.add_parser(
        "viewer", help="export an offline simulator, optionally with a matching screen insert"
    )
    a.add_argument("edition", type=Path)
    a.add_argument("--insert", type=Path)
    a.add_argument("-o", "--out", type=Path, required=True)
    a = sub.add_parser("simulate", help="photometric prediction from a previously compiled mask")
    a.add_argument("edition", type=Path)
    a.add_argument("-o", "--out", type=Path, required=True)
    a.add_argument(
        "--track", type=int, default=1, help="1-based track, defaults to its first instant"
    )
    a.add_argument("--at", help="ISO timestamp with offset or local to the track's zone")
    a.add_argument(
        "--site",
        nargs=2,
        type=float,
        metavar=("LAT", "LON"),
        help="new site in degrees, east positive",
    )
    a.add_argument("--zone", default="UTC", help="IANA zone for a new site")
    a.add_argument("--count", type=int, default=1)
    a.add_argument("--seconds", type=float, default=60)
    a.add_argument("--dx", type=float, default=0)
    a.add_argument("--dy", type=float, default=0)
    for k in ("direct", "diffuse", "viewer"):
        a.add_argument("--" + k, type=float, help=k + " illuminance in lux")
    a.add_argument(
        "--overcast",
        action="store_true",
        help="use the finite overcast sky integral with no direct beam",
    )
    a.add_argument("--white", type=float, help="white point in cd/m² for the entire sequence")
    a = sub.add_parser("sun", help="compute local sun position for one date and site")
    a.add_argument("lat", type=float)
    a.add_argument("lon", type=float)
    a.add_argument("at")
    a.add_argument("--zone", default="UTC")
    return p


def run(a):
    command = None
    if getattr(a, "rattle", None):
        command = [str(a.rattle.resolve())]
        if a.runner:
            command.insert(0, str(a.runner.resolve()))
    elif getattr(a, "runner", None):
        raise ValueError("Use --runner with --rattle")
    if a.action in ("plan", "check-plan", "scan-plan", "find-dates", "best-season"):
        from .route import run as route_run

        return route_run(a, command)
    if a.action in ("annual", "field", "survey", "aim"):
        from .daily import run_daily

        return run_daily(a, command)
    if a.action == "sun":
        return vars(solar(Site("point", a.lat, a.lon, a.zone), a.at))
    if a.action == "verify":
        return verify(a.edition, command=command)
    if a.action in ("check", "compile"):
        j = load(a.job)
        if a.action == "check":
            from dataclasses import asdict

            candidates = rough(j, preflight(j))
            return dict(
                events=len(j.events),
                size=j.size,
                geometries=len(candidates),
                first_proxy=asdict(candidates[0][1]),
                decision="No directional veto. Compile to assess image quality.",
            )
        shifts = None
        if a.flex:
            j, shifts = suggest(j, a.flex, a.step)
        if a.independent:
            import json

            from .ownership import assign

            base = None
            if a.plate:
                verify(a.plate, deep=False)
                base = read(a.plate)
            labels = json.loads(a.owners.read_text()) if a.owners else None
            d = assign(j, base, labels)
        else:
            if a.plate or a.owners:
                raise ValueError("Use --plate and --owners only with --independent")
            d = design(j)
        if shifts is not None:
            d.stats["shifts_minutes"] = shifts
    else:
        # Reading a known local simulation rechecks every saved file hash.
        # Printing or exporting a design also reconstructs the SVG raster.
        if a.action in {
            "simulate",
            "stress",
            "weather",
            "photons",
            "aliases",
            "tour",
            "capacity",
            "motion",
            "align",
            "reduce",
        }:
            check_manifest(a.edition)
        else:
            verify(a.edition, deep=False)
        d = read(a.edition)
    if a.action == "mixer":
        from .mixer import optimize
        from .well_cad import make

        kwargs = {} if not a.ratios else {"ratios": a.ratios}
        detail = optimize(
            d,
            reflectance=a.reflectance,
            rim=a.rim,
            exit_transmit=a.exit_transmit,
            uniformity=a.uniformity,
            continuity=a.continuity,
            segments=a.segments,
            **kwargs,
        )
        return make(d, detail, a.out) if a.out else detail
    if a.action == "gate":
        from .gate import write_gate

        kwargs = {} if not a.fractions else {"fractions": a.fractions}
        return write_gate(d, a.out, minimum=a.minimum, **kwargs)
    if a.action == "tour":
        from .tour import itinerary

        answer = itinerary(
            d, a.track, a.longitude, lat=a.latitude, zone=a.zone, days=a.days, offset=a.offset
        )
        if a.out:
            with a.out.open("x", encoding="utf-8") as file:
                file.write(json_text(answer))
            return dict(result=str(a.out), centers=answer["centers"])
        return answer
    if a.action == "aliases":
        from .atlas import matches

        return matches(d, a.event - 1, a.at)
    if a.action == "gauge":
        from .gauge import write

        return write(d, a.out)
    if a.action == "align":
        from .gauge import readout

        return readout(d, a.readings, radius=a.radius)
    if a.action == "bench":
        from .bench import plan

        return plan(d, a.out)
    if a.action == "reduce":
        from .bench import reduce

        return reduce(
            d, a.observations, clear=a.clear, density=a.density, reference_min=a.reference_min
        )
    if a.action == "capacity":
        c = dict(d.stats["nominal_capacity" if a.nominal else "capacity"])
        if a.chains:
            import numpy as np

            from .chains import chain_bound

            H = d.H if a.nominal else d.train
            keys = sorted({e.track for e in d.job.events})
            c["chain_bounds"] = [
                chain_bound(H[np.array([e.track == k for e in d.job.events])], d.job.search.error)[
                    "upper"
                ]
                for k in keys
            ]
            c["upper"] = min(c["upper"], sum(c["chain_bounds"]))
        return c
    if a.action == "motion":
        from .motion import assess, scan, trajectory

        res = scan(d, a.scan, a.segments) if a.scan else assess(d, trajectory(d, a.segments))
        if a.out:
            with a.out.open("x", encoding="utf-8") as f:
                f.write(json_text(res))
            return dict(result=str(a.out))
        return res
    if a.action == "smooth":
        from .motion import smooth

        d = smooth(d, a.scan, a.segments)
    if a.action == "stress":
        res = dict(
            stress=stress(d, a.trials, a.seed, grid=a.grid, oversample=a.oversample),
            illumination=lighting_sweep(d),
        )
        if a.out:
            with a.out.open("x", encoding="utf-8") as f:
                f.write(json_text(res))
            return dict(result=str(a.out), passed=res["stress"]["passed"], trials=a.trials)
        return res
    if a.action == "photons":
        from .noise import assess

        result = assess(d, a.gain, a.dark, a.failure)
        if a.out:
            with a.out.open("x", encoding="utf-8") as stream:
                stream.write(json_text(result))
            return {k: v for k, v in result.items() if k != "sources"}
        return result
    if a.action == "weather":
        from .mixture import study

        result = study(d, a.sun_ratio, a.sky_ratio, a.steps)
        if a.out:
            with a.out.open("x", encoding="utf-8") as stream:
                stream.write(json_text(result))
            return {k: v for k, v in result["quality"].items() if k != "samples"}
        return result
    if a.action == "studio":
        from .studio import html

        source = html(d, a.edition, segments=a.segments)
        with a.out.open("x", encoding="utf-8") as f:
            f.write(source)
        return dict(studio=str(a.out))
    if a.action == "viewer":
        from .viewer import html

        page = html(d, a.edition, inserts={a.edition: a.insert})
        with a.out.open("x", encoding="utf-8") as f:
            f.write(page)
        return dict(viewer=str(a.out), insert=bool(a.insert))
    if a.action == "simulate":
        events = [x for x in d.job.events if x.track == a.track - 1]
        if not events:
            raise ValueError("Unknown track")
        site = Site("Custom", *a.site, a.zone) if a.site else events[0].site
        light = replace(
            d.job.light,
            **{
                key + "_lux": getattr(a, key)
                for key in ["direct", "diffuse", "viewer"]
                if getattr(a, key) is not None
            },
        )
        if a.overcast:
            from .render import render_sky

            if a.at is not None or a.direct is not None or a.dx or a.dy or a.count != 1:
                raise ValueError(
                    "The overcast study uses the fixed film and no direct beam or clock"
                )
            return render_sky(d, a.out, diffuse=a.diffuse, viewer=a.viewer, white=a.white)
        return render(
            d,
            site,
            a.at or events[0].utc,
            a.out,
            count=a.count,
            step=a.seconds,
            light=light,
            registration=(a.dx, a.dy),
            white=a.white,
        )
    if a.action == "duplex":
        import json

        from .duplex import duplex

        labels = json.loads(a.mapping.read_text(encoding="utf-8")) if a.mapping else None
        d = duplex(
            d,
            a.image,
            labels=labels,
            limit=a.limit,
            bridge=a.bridge,
            segments=a.segments,
            diffuse=a.diffuse,
            viewer=a.room,
            minimum=a.minimum,
        )
    if a.action == "cloud":
        d = cloud(
            d,
            a.image,
            dark=a.dark,
            bright=a.bright,
            diffuse=a.diffuse,
            viewer=a.room,
            limit=a.limit,
        )
    summary = dict(
        output=str(a.out),
        nominal=d.stats["nominal"],
        expected=d.stats["expected"],
        meets=d.stats["meets"],
        shifts_minutes=d.stats.get("shifts_minutes"),
    )
    if a.action == "smooth":
        summary["half_window_s"] = d.job.search.hold_seconds
    if a.out.exists() or a.out.is_symlink():
        raise FileExistsError("Output already exists. Specify a fresh directory")
    if not d.stats["meets"] and not a.allow_low_quality:
        raise Incompatible(
            "The explored designs missed the requested image limits. "
            "Change the geometry or schedule, or request --allow-low-quality to save a diagnostic.",
            [summary],
        )
    extra = {}
    if a.trials < 0:
        raise ValueError("Trials must be nonnegative")
    if a.trials:
        extra["stress"] = stress(d, a.trials, a.seed)
        extra["illumination"] = lighting_sweep(d)
        summary["passing_builds"] = extra["stress"]["passed"]
    if a.action == "duplex":
        b = d.stats["duplex"]["bounds"]
        summary["arbitrary_bits"] = b["source_bits"]
        summary["worst_contrast"] = {
            name: b[name]["min_ratio"] for name in ["nominal", "expected", "overcast"]
        }
    if a.action in ("cloud", "duplex"):
        summary["overcast"] = d.stats["cloud"]["overcast"]
    save(d, a.out, command=command, extra=extra)
    return summary


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        if getattr(a, "out", None) and (a.out.exists() or a.out.is_symlink()):
            raise FileExistsError(f"Output exists. Choose a new path: {a.out}")
        answer = run(a)
        print(json_text(answer), end="")
        return 3 if a.action in ("plan", "best-season") and answer["status"] == "blocked" else 0
    except Incompatible as exc:
        print(
            json_text(dict(status="incompatible", reason=str(exc), conflicts=exc.failures)),
            file=sys.stderr,
            end="",
        )
        return 3
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        OverflowError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"sunpost: {exc}", file=sys.stderr)
        return 2
