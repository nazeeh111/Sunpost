"""CLI for annual optical clocks, paper instruments and field observations."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image

from .annual_print import audit, design, read, save
from .bundle import new_directory
from .daylight import collision, minute, track_at
from .meridian import Annual
from .project import json_text
from .slab import SUNNY, direct, screen
from .solar import Site, instant, solar
from .witness import decode, read_image


def add_commands(sub, checker_args):
    def location(p):
        p.add_argument("--site", type=float, nargs=2, metavar=("LAT", "LON"), required=True)
        p.add_argument("--zone", default="UTC", help="IANA time zone")

    def output(p):
        p.add_argument("-o", "--out", type=Path, required=True)

    a = sub.add_parser(
        "annual", help="level refracting clocks with independent year-round solar-hour tracks"
    )
    ops = a.add_subparsers(dest="operation", required=True)
    p = ops.add_parser("compile", help="generate one upper and one lower film for both bands")
    p.add_argument("job", type=Path)
    output(p)
    checker_args(p)
    p = ops.add_parser(
        "check", help="recompute the annual enclosure and read back the printed bits"
    )
    p.add_argument("plate", type=Path)
    p.add_argument("--job", type=Path)
    checker_args(p)
    p = ops.add_parser(
        "simulate", help="predict one illumination, including outside the operating bands"
    )
    p.add_argument("plate", type=Path)
    location(p)
    p.add_argument("--at", required=True)
    p.add_argument("--direct", type=float, default=SUNNY.direct_lux)
    p.add_argument("--diffuse", type=float, default=SUNNY.diffuse_lux)
    p.add_argument("--viewer", type=float, default=SUNNY.viewer_lux)
    output(p)
    p = ops.add_parser("climate", help="compare hourly EnergyPlus illuminance scenarios")
    p.add_argument("plate", type=Path)
    p.add_argument("epw", type=Path)
    p.add_argument("--viewer", type=float, default=10.0)
    p.add_argument("--contrast", type=float, default=3.0)
    p = ops.add_parser(
        "read", help="decode the reference row and optionally test the rest of an image"
    )
    p.add_argument("plate", type=Path)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--readings", type=Path, help="JSON list of 18 linear readings")
    group.add_argument("--image", type=Path, help="cropped diffuser image, sRGB by default")
    p.add_argument("--linear", action="store_true", help="treat input gray values or RGB as linear")
    p.add_argument(
        "--corners",
        type=float,
        nargs=8,
        metavar="PX",
        help="active field TL TR BR BL, x,y from top left",
    )
    p.add_argument(
        "--epsilon",
        required=True,
        type=float,
        help="absolute linear error per reading. Images use 0–1 units",
    )
    p = ops.add_parser(
        "collision", help="seek a common solar direction for two latitudes on different days"
    )
    p.add_argument("latitudes", type=float, nargs=2)
    p.add_argument("--minute", type=float, default=0.0, help="solar minutes relative to noon")
    p = ops.add_parser("app", help="make a standalone Fieldbook for a compiled plate")
    p.add_argument("plate", type=Path)
    output(p)
    p = sub.add_parser(
        "field", help="print a solar clock and survey grid, export an in-band timetable"
    )
    location(p)
    p.add_argument(
        "--plate", type=Path, help="use an annual design. Default is the two-band Meridian example"
    )
    p.add_argument("--date", required=True, help="first local transit date YYYY-MM-DD")
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--height", type=float, default=40.0, help="post height in mm")
    output(p)
    p = sub.add_parser(
        "survey", help="infer latitude, true north and solar time from ordered shadow marks"
    )
    p.add_argument(
        "observations", type=Path, help="JSON with points, post height and error allowances"
    )
    p = sub.add_parser(
        "aim", help="locate north using a known site, timestamp and one measured shadow"
    )
    location(p)
    p.add_argument("--at", required=True)
    p.add_argument("--tip", type=float, nargs=2, required=True, metavar=("X", "Y"))
    p.add_argument("--height", type=float, default=40.0)
    p.add_argument("--mark-mm", type=float, default=0.4)
    p.add_argument("--angle-error", type=float, default=0.02)


def simulate(d, site, at, light=SUNNY):
    """Simulate even outside an appointment, without assigning a false time."""
    dt = instant(at, site.zone)
    sun = solar(site, dt)
    if sun.el <= sun.radius:
        raise ValueError("The solar disk is below or crossing the horizon")
    t = minute(dt, site.lon)
    track = track_at(d.cfg, site.lat)
    i = next((i for i, k in enumerate(d.cfg.minutes) if abs(t - k) <= d.cfg.hold_minutes), None)
    slot = (
        None
        if track is None or i is None
        else i + 1 + (len(d.cfg.minutes) if track == "south" else 0)
    )
    hit, mu, p = direct(d.cfg, d.cell, [sun.vector], [sun.radius])
    lum = screen(d.cfg, d.cell, d.frames, hit, mu, light=light)[0]
    report = dict(
        utc=dt.isoformat(),
        solar_minutes=t + 720,
        band=track,
        scheduled_slot=slot,
        direct_slot_fractions=hit[0],
        spot_um=p[0],
        luminance_cd_m2=lum,
        light=vars(light),
        elevation_deg=sun.el,
        azimuth_deg=sun.az,
    )
    if d.instrumented:
        report["reference"] = decode(lum[-1], 1e-8, d.frames[:, :-1], observed=lum[:-1])
    return report


def run_daily(a, command):
    if a.action == "survey":
        from .shadows import survey

        args = json.loads(a.observations.read_bytes())
        return survey(**args)
    if hasattr(a, "site"):
        site = Site("Station", *a.site, a.zone)
    if a.action == "aim":
        from .shadows import aim

        return aim(
            site, a.at, *a.tip, a.height, mark_mm=a.mark_mm, direction_error_deg=a.angle_error
        )
    if a.action == "field":
        from .fieldcard import kit

        cfg = read(a.plate).cfg if a.plate else Annual()
        return kit(cfg, site, a.date, a.days, a.out, height_mm=a.height)
    if a.operation == "compile":
        return save(design(a.job), a.out, command)
    if a.operation == "check":
        return audit(a.plate, command, a.job)
    if a.operation == "collision":
        return dict(witness=collision(*a.latitudes, minutes=a.minute))
    d = read(a.plate)
    if a.operation == "climate":
        from .climate import climate

        return climate(d, a.epw, viewer=a.viewer, ratio=a.contrast)
    if a.operation == "app":
        from .fieldbook import page

        raw = page(d)
        with a.out.open("x", encoding="utf-8") as f:
            f.write(raw)
        return dict(viewer=a.out.name, frames=len(d.frames))
    if a.operation == "read":
        if not d.instrumented:
            raise ValueError("Choose a plate with the 18-cell reference strip")
        if a.readings is not None:
            if a.corners or a.linear:
                raise ValueError("--linear and --corners are image options only")
            return decode(json.loads(a.readings.read_bytes()), a.epsilon, d.frames[:, :-1, :])
        corners = None if a.corners is None else np.array(a.corners).reshape(4, 2)
        return read_image(d, a.image, a.epsilon, corners, a.linear)
    if a.operation == "simulate":
        light = replace(SUNNY, direct_lux=a.direct, diffuse_lux=a.diffuse, viewer_lux=a.viewer)
        record = simulate(d, site, a.at, light)
        with new_directory(a.out) as folder:
            (folder / "exposure.json").write_text(json_text(record), encoding="utf-8")
            lum = record["luminance_cd_m2"]
            # A calibrated synthetic input for the reader, no gamma or autoscaling.
            ceiling = max(32.0, 2 * float(lum.max()))
            if not np.isfinite(ceiling):
                raise ValueError("Non-finite exposure")
            pixels = np.rint((lum / ceiling) * 65535).astype(np.uint16)
            image = Image.fromarray(pixels)
            image.resize((48 * image.width, 48 * image.height), Image.Resampling.NEAREST).save(
                folder / "linear.png"
            )
            (folder / "scale.json").write_text(
                json_text(dict(kind="synthetic", white_cd_m2=ceiling, linear=True)),
                encoding="utf-8",
            )
        return dict(
            utc=record["utc"],
            scheduled_slot=record["scheduled_slot"],
            minimum_cd_m2=float(lum.min()),
            maximum_cd_m2=float(lum.max()),
            sensor_scale=ceiling,
            readout=record.get("reference"),
        )
    raise ValueError("Unknown annual command")
