"""Bundle the live optical model, schedules, paper tools and film editor offline."""

import base64
import json
from dataclasses import asdict
from pathlib import Path

from .annual_print import MARGIN, _marks, instructions, svg
from .envelope import LIGHTS, catalogue, periodic, sine
from .meridian import spill_bound
from .slab import SUNNY, areas, sky, spectrum
from .witness import PARITY, PROBES

CODE = Path(__file__).parent
PRESETS = [
    ("Amman", 31.95, 35.93, "Asia/Amman"),
    ("Blacksburg", 37.23, -80.41, "America/New_York"),
    ("Los Angeles", 34.0522, -118.2437, "America/Los_Angeles"),
    ("Tokyo", 35.6762, 139.6503, "Asia/Tokyo"),
    ("Cape Town", -33.9249, 18.4241, "Africa/Johannesburg"),
    ("Sydney", -33.8688, 151.2093, "Australia/Sydney"),
    ("Santiago", -33.4489, -70.6693, "America/Santiago"),
    ("Buenos Aires", -34.6037, -58.3816, "America/Argentina/Buenos_Aires"),
]


def _text(filename):
    return (CODE / filename).read_text(encoding="utf8")


def _source(filename, start, end):
    s = _text(filename)
    a = s.index(start)
    return s[a : s.index(end, a)]


def planner():
    return dict(
        presets=json.loads(_text("routes.json")),
        trigonometry=[sine(i) for i in range(1801)],
        stocks=[
            dict(**asdict(p), thresholds={k: p.threshold(light) for k, light in LIGHTS.items()})
            for p in (*catalogue(), *periodic())
        ],
        lights=LIGHTS,
    )


def model(d):
    sky_power, sky_transmission = sky(d.cfg, d.cell)
    height, width = d.frames.shape[1:]
    if d.frames.size > 400000:
        raise ValueError("Select a smaller print for the interactive editor")
    return dict(
        planner=planner(),
        title=d.title,
        sites=[dict(name=k, lat=lat, lon=lon, zone=z) for k, lat, lon, z in PRESETS],
        config=asdict(d.cfg),
        cell=asdict(d.cell),
        bands=spectrum(d.cfg),
        fill=d.cell.fill,
        sky=sky_power.tolist(),
        skyT=sky_transmission,
        areas=areas(d.cell).tolist(),
        lighting=asdict(SUNNY),
        width=width,
        height=height - int(d.instrumented),
        strip=d.instrumented,
        frames=["".join(str(v) for v in original.ravel()) for original in d.frames],
        parity=PARITY.tolist(),
        probes=PROBES.tolist(),
        # Include the front plate exactly as printed. The underside is rebuilt on demand.
        entrance=svg(d, True).decode("ascii"),
        marks=_marks(*d.dimensions_nm),
        traps=d.cell.trapezoids(),
        margin=MARGIN,
        dimensions=d.dimensions_nm,
        instructions=instructions(d),
        miss=spill_bound(d.cfg, d.cell, step=d.step)["miss_ppb"] / 1e9,
        step=d.step,
    )


def page(d):
    data = json.dumps(model(d), separators=(",", ":"), ensure_ascii=True, allow_nan=False).replace(
        "<", "\\u003c"
    )
    font = base64.b64encode((CODE / "InterVariable.woff2").read_bytes()).decode("ascii")
    javascript = (
        _text("field_model.js")
        .replace("/* SOLAR */", _source("engine.js", "function sun(", "function jinc("))
        .replace("/* EQUATOR */", _source("tour.js", "function celestial(", "function offset("))
        .replace("/* ZIP */", _source("press.js", "  const utf8=", "  function source(rows)"))
    )
    # Replace data last so that a user-supplied title can never inject template slots.
    return (
        _text("fieldbook.html")
        .replace("%%FONT%%", font)
        .replace("%%LICENSE%%", _text("Inter-OFL.txt"))
        .replace(
            "%%MODEL%%",
            javascript
            + "\n"
            + _text("route_model.js")
            + "\n"
            + _text("route_view.js")
            + "\n"
            + _text("photo.js"),
        )
        .replace("%%CONTROLS%%", _text("field_ui.js"))
        .replace("%%INPUT%%", data)
    )
