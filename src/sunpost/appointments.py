"""Read a movie request and convert each permitted time to a solar interval."""

import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageSequence

from .annual_print import _titles
from .daylight import exposure, minute, transit
from .envelope import DEG, LIGHTS, PERIODS, STOCK, Rays, rays
from .project import known, read_image, required
from .solar import Site, instant
from .tour import equatorial


def _int(n, lo, hi, name):
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError(f"Use an integer from {lo} to {hi} for {name}")
    return n


def _real(n, lo, hi, name):
    if type(n) not in (int, float) or not lo <= n <= hi:
        raise ValueError(f"Use a number from {lo} to {hi} for {name}")
    return n


def _bool(v, field):
    if type(v) is not bool:
        raise ValueError(f"Set {field} to true or false")
    return v


def _day(day):
    d = date.fromisoformat(day)
    if day != d.isoformat() or not 1902 <= d.year <= 2098:
        raise ValueError("Use a transit date YYYY-MM-DD in 1902–2098")
    return day


def parse_time(at):
    if (
        not isinstance(at, str)
        or len(at) != 5
        or at[2] != ":"
        or not (at[:2] + at[3:]).isascii()
        or not (at[:2] + at[3:]).isdigit()
    ):
        raise ValueError("Use a 24-hour HH:MM time")
    h, m = int(at[:2]), int(at[3:])
    if h >= 24 or m >= 60:
        raise ValueError("Time is outside the specified day")
    return h * 60 + m


def clock(n):
    return f"{n // 60:02}:{n % 60:02}"


def _words(inputs, size, mode, root):
    files = inputs if isinstance(inputs, list) else [inputs]
    out = []
    for data in files:
        if not isinstance(data, str) or not data:
            raise ValueError("Use image paths or flattened binary frames")
        if not set(data) - {"0", "1"}:
            if len(data) != size[0] * size[1]:
                raise ValueError(
                    "The flat binary image does not match the selected width and height"
                )
            out.append(data)
            continue
        if root is None or Path(data).is_absolute():
            raise ValueError("Use an image beside the job or inside its directory")
        p = (root / data).resolve()
        if not p.is_relative_to(root) or p.suffix.lower() not in (
            ".png",
            ".gif",
            ".jpg",
            ".jpeg",
            ".webp",
            ".tif",
            ".tiff",
            ".ppm",
            ".pgm",
            ".pbm",
            ".bmp",
        ):
            raise ValueError("Use supported images inside the job directory")
        with Image.open(p) as movie:
            for frame in ImageSequence.Iterator(movie):
                if len(out) >= 64:
                    raise ValueError("Use up to 64 frames per plan")
                bits = read_image(frame, size, mode).astype("uint8")
                out.append("".join(map(str, bits.ravel())))
    if not out:
        raise ValueError("Every location needs a movie or at least one frame")
    return out


def _pair(data, lo, hi, name):
    if type(data) is not list or len(data) != 2:
        raise ValueError(f"Supply {name} as [width, height]")
    return [_int(v, lo, hi, name) for v in data]


def normalize(obj, root=None):
    """Normalize to a portable, path-free request with binary frames."""
    known(
        obj,
        (
            "title",
            "size",
            "mode",
            "hold",
            "step",
            "move",
            "light",
            "max_mm",
            "tracks",
            "stock_mm",
            "sample_date",
            "share",
            "family",
            "guard",
            "season",
            "extend",
            "run_days",
            "fins",
        ),
    )
    size = _pair(required(obj, "size"), 1, 128, "size")
    mode = obj.get("mode", "binary")
    if mode not in ("binary", "dither"):
        raise ValueError("Use binary or dithered images")
    light = obj.get("light", "hood")
    if type(light) is list:
        if len(light) != 4:
            raise ValueError("Light needs [direct, diffuse, viewer, contrast]")
        for v in light[:3]:
            _int(v, 0, 300000, "lux")
        _int(light[3], 2, 1000, "contrast")
    elif not isinstance(light, str) or light not in LIGHTS:
        raise ValueError("Choose hood, booth, outdoor, optics or a four-number light budget")
    step = _int(obj.get("step", 10), 1, 120, "step")
    move = _int(obj.get("move", 0), 0, 360, "move")
    family = obj.get("family", "isolated")
    if family not in ("periodic", "isolated"):
        raise ValueError("Select the isolated or periodic aperture family")
    depths = sorted(STOCK) if family == "isolated" else sorted({r[0] for r in PERIODS})
    stock = obj.get("stock_mm", [q // 1000 for q in depths])
    if (
        type(stock) is not list
        or not stock
        or any(type(a) is not int or 1000 * a not in depths for a in stock)
        or len(set(stock)) != len(stock)
    ):
        raise ValueError(f"Available sheet thicknesses in mm are {[z // 1000 for z in depths]}")
    guard = obj.get("guard")
    if guard is not None:
        if (
            type(guard) is not list
            or len(guard) != 2
            or not 360 <= parse_time(guard[0]) < parse_time(guard[1]) <= 1080
        ):
            raise ValueError(
                "Set guard to [start, end] in increasing solar time from 06:00 to 18:00"
            )
    fins = _bool(obj.get("fins", False), "fins")
    if fins and (
        not guard or sum(map(parse_time, guard)) != 1440 or not 540 <= parse_time(guard[0]) <= 710
    ):
        raise ValueError(
            "The solar stop needs a protected interval centered on noon, ±10 to ±180 minutes"
        )
    season = _int(obj.get("season", 0), 0, 183, "season")
    extend = _int(obj.get("extend", season), season, 183, "extend")
    data = dict(
        title=_titles(obj.get("title", "Solar screening")),
        size=size,
        hold=_int(obj.get("hold", 3), 1, 10, "hold"),
        step=step,
        move=move,
        light=light,
        max_mm=_pair(obj.get("max_mm", [600, 450]), 32, 2500, "max_mm"),
        stock_mm=sorted(stock),
        sample_date=_day(obj.get("sample_date", "2027-03-20")),
        family=family,
        guard=guard,
        season=season,
        extend=extend,
        fins=fins,
        share=_bool(obj.get("share", False), "share"),
        tracks=[],
    )
    if "run_days" in obj:
        if extend:
            raise ValueError("Choose either a fixed run from a start date or a symmetric season")
        data["run_days"] = _int(obj["run_days"], 1, 366, "run_days")
    tracks = required(obj, "tracks")
    if type(tracks) is not list or not tracks:
        raise ValueError("Add at least one track")
    count = 0
    effort = 0
    for item in tracks:
        known(
            item,
            (
                "name",
                "lat",
                "lon",
                "zone",
                "radius",
                "date",
                "clock",
                "times",
                "start",
                "every",
                "frames",
                "move",
                "rigid",
            ),
        )
        site = Site(
            _titles(required(item, "name")),
            _real(required(item, "lat"), -90, 90, "latitude"),
            _real(item.get("lon", 0), -180, 180, "longitude"),
            item.get("zone", "UTC"),
        )
        r = _real(item.get("radius", 0), 0, 5, "latitude radius")
        if fins and abs(site.lat) + r > 45:
            raise ValueError("The all-day stop is certified within 45° of the equator")
        if abs(site.lat) + r > 90:
            raise ValueError("The full latitude interval must fit between the poles")
        dt = item.get("date", "annual")
        if dt != "annual":
            _day(dt)
        use = item.get("clock", "solar")
        if use not in ("solar", "local") or (use == "local" and dt == "annual"):
            raise ValueError(
                "Use apparent solar time for annual tracks. Local wall times require a specific date"
            )
        if use == "local" and (guard or extend or "run_days" in data):
            raise ValueError("Use solar time for protected hours and seasonal programs")
        if use == "local" and ("lon" not in item or "zone" not in item):
            raise ValueError("Specify longitude and IANA zone for local clock requests")
        frames = _words(required(item, "frames"), tuple(size), mode, root)
        count += len(frames)
        if count > 64 or count * size[0] * size[1] > 150000:
            raise ValueError("Use up to 64 appointments and 150000 image bits per job")
        if "times" in item:
            if "start" in item or "every" in item:
                raise ValueError("Give either explicit times or a start and cadence")
            times = item["times"]
            if type(times) is not list or len(times) != len(frames):
                raise ValueError("Supply one time per animation frame")
            ms = [parse_time(t) for t in times]
        else:
            start = parse_time(required(item, "start"))
            delta = _int(item.get("every", 60), 1, 1439, "every")
            ms = [start + i * delta for i in range(len(frames))]
        if any(x >= y for x, y in zip(ms, ms[1:])) or ms[-1] >= 1440:
            raise ValueError("Use increasing times within one day")
        m = _int(item.get("move", move), 0, 360, "move")
        if m // step > 60:
            raise ValueError("Use at most 60 steps on either side of each appointment")
        effort += (
            len(frames)
            * (2 * (m // step) + 1)
            * max(1, math.ceil(2 * r + 0.1))
            * (47 if dt == "annual" else 1)
            * math.ceil(data["hold"] / 2)
        )
        data["tracks"].append(
            dict(
                name=site.name,
                lat=site.lat,
                lon=site.lon,
                zone=site.zone,
                radius=r,
                date=dt,
                clock=use,
                times=[clock(t) for t in ms],
                frames=frames,
                move=m,
                rigid=_bool(item.get("rigid", False), "rigid"),
            )
        )
    if (extend or "run_days" in data) and not any(t["date"] != "annual" for t in data["tracks"]):
        raise ValueError("Season extension applies to dated tracks")
    if effort > 800000:
        raise ValueError(
            "Large interval search. Increase the step or narrow the move or latitude range"
        )
    return data


def load(path):
    path = Path(path).resolve()
    return normalize(json.loads(path.read_bytes()), path.parent)


def site_at(track):
    return Site(track["name"], track["lat"], track["lon"], track["zone"])


@dataclass(frozen=True)
class Option:
    shift: int
    at: int
    latitude: tuple
    declination: tuple
    hour: tuple
    bundle: Rays
    utc: datetime | None


@dataclass(frozen=True)
class Frame:
    track: int
    index: int
    word: str
    target: int
    rigid: bool
    options: tuple
    sweep: Rays | None = None


def _coordinate(x):
    # The printed contract uses these enclosing lattice ticks explicitly.
    return math.floor(x * DEG), math.ceil(x * DEG)


def _instant(track, site, day, t, noon):
    if track["clock"] == "local":
        return instant(f"{day}T{clock(t)}:00", site.zone)
    return exposure(site, noon, t - 720)


@lru_cache(maxsize=8192)
def _midday(site, day):
    x = transit(site, day)
    return x, math.degrees(equatorial(x)[1]) * DEG


def date_span(day, radius, run_days=None):
    center = date.fromisoformat(day)
    window = range(run_days) if run_days is not None else range(-radius, radius + 1)
    return [(center + timedelta(days=k)).isoformat() for k in window]


def season_box(site, day, radius, run_days=None):
    values = [_midday(site, dt)[1] for dt in date_span(day, radius, run_days)]
    return math.floor(min(values)) - 3, math.ceil(max(values)) + 3


def appointments(job, radius=None):
    hold = job["hold"]
    length = job["season"] if radius is None else radius
    guard = tuple(map(parse_time, job["guard"])) if job["guard"] else None
    result = []
    for i, tr in enumerate(job["tracks"]):
        site = site_at(tr)
        radius = tr["radius"]
        lat = _coordinate(site.lat - radius)[0], _coordinate(site.lat + radius)[1]
        year = tr["date"] == "annual"
        local = tr["clock"] == "local"
        dt = job["sample_date"] if year else tr["date"]
        noon = None if local else _midday(site, dt)[0]
        season = (-470, 470) if year else None
        if not year and (job["extend"] or guard or job.get("run_days")):
            season = season_box(site, dt, length, job.get("run_days"))
        sweep = None if not guard else rays(lat, season, tuple((m - 720) * 5 for m in guard), True)

        @lru_cache(maxsize=None)
        def choice(t):
            if not hold <= t < 1440 - hold or (
                guard and not guard[0] + hold <= t <= guard[1] - hold
            ):
                return None
            try:
                stamp = _instant(tr, site, dt, t, noon)
            except ValueError:
                return None
            hour = (t - 720) * 5
            h0 = h1 = hour
            if local:
                # Require one unambiguous offset throughout the appointment.
                for x in (-hold, hold):
                    try:
                        edge = _instant(tr, site, dt, t + x, noon)
                    except ValueError:
                        return None
                    if edge - stamp != timedelta(minutes=x):
                        return None
                center = minute(stamp, site.lon) * 5
                h0, h1 = math.floor(center) - 1, math.ceil(center) + 1
            hour = h0 - 5 * hold, h1 + 5 * hold
            dec = season
            if dec is None:
                x = math.degrees(equatorial(stamp)[1]) * DEG
                dec = math.floor(x) - 2, math.ceil(x) + 2
            return (
                lat,
                dec,
                hour,
                rays(lat, dec, hour, bool(guard or job["extend"] or job.get("run_days"))),
                stamp,
            )

        bound = tr["move"] // job["step"]
        shifts = [0] + [sign * k * job["step"] for k in range(1, bound + 1) for sign in (-1, 1)]
        for j, (at, bits) in enumerate(zip(tr["times"], tr["frames"])):
            t = parse_time(at)
            options = []
            for d in shifts:
                spec = choice(t + d)
                if spec is not None:
                    options.append(Option(d, t + d, *spec))
            result.append(Frame(i, j, bits, t, tr["rigid"], tuple(options), sweep))
    return tuple(result)


def when(job, frame, choice, day=None):
    """Return a scheduled local and UTC interval for a selected option."""
    track = job["tracks"][frame.track]
    site = site_at(track)
    zone = ZoneInfo(site.zone)
    hold = job["hold"]
    dt = day or (job["sample_date"] if track["date"] == "annual" else track["date"])
    noon = None if track["clock"] == "local" else _midday(site, dt)[0]
    stamp = choice.utc if day is None else _instant(track, site, dt, choice.at, noon)
    a = _instant(track, site, dt, choice.at - hold, noon)
    b = _instant(track, site, dt, choice.at + hold, noon)
    if a.microsecond:
        a += timedelta(seconds=1)
    a = a.replace(microsecond=0)
    b = b.replace(microsecond=0)
    if track["clock"] == "solar":
        if minute(a, site.lon) < choice.at - hold - 720:
            a += timedelta(seconds=1)
        if minute(b, site.lon) > choice.at + hold - 720:
            b -= timedelta(seconds=1)
    if not a < stamp < b:
        raise ValueError("Invalid rounded exposure")
    return dict(
        track=frame.track + 1,
        frame=frame.index + 1,
        date=dt,
        repeats=track["date"] == "annual",
        basis=track["clock"],
        requested=clock(frame.target),
        scheduled=clock(choice.at),
        shift_min=choice.shift,
        solar_minute=round(720 + minute(stamp, site.lon)),
        start_utc=a.isoformat(),
        center_utc=stamp.isoformat(),
        end_utc=b.isoformat(),
        start_local=a.astimezone(zone).isoformat(),
        center_local=stamp.astimezone(zone).isoformat(),
        end_local=b.astimezone(zone).isoformat(),
        zone=site.zone,
    )
