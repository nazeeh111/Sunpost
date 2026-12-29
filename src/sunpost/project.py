"""Read dated location tracks and original artwork. No network or geocoder."""

import json
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from PIL import Image, ImageOps, ImageSequence

from .optics import Lighting, Plate, Tolerance
from .solar import Mount, Site, Sun, instant, solar


def required(mapping, key):
    if key not in mapping:
        raise ValueError(f"Missing field {key}")
    return mapping[key]


def known(mapping, keys):
    if not isinstance(mapping, dict):
        raise ValueError("Expected a JSON object")
    extra = mapping.keys() - set(keys)
    if extra:
        raise ValueError(f"Unknown field(s) {', '.join(sorted(extra))}")


def json_text(obj):
    def encode(x):
        if isinstance(x, np.ndarray):
            return x.tolist()
        if isinstance(x, np.generic):
            return x.item()
        raise TypeError(f"No JSON conversion for {type(x)}")

    return json.dumps(obj, indent=2, allow_nan=False, ensure_ascii=False, default=encode) + "\n"


@dataclass(frozen=True)
class Search:
    pitches: tuple = (2.4, 2.8, 3.2, 3.6)
    gaps: tuple = (8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0)
    apertures: tuple = (0.18, 0.25, 0.32, 0.40, 0.50)
    cells: int = 32
    rolls: tuple = tuple(range(0, 90, 5))
    normals: tuple = ()  # empty means common mean facing
    min_feature_mm: float = 0.065
    min_elevation_deg: float = 10.0
    max_incidence_deg: float = 36.0
    error: float = 0.12  # per-channel normalized error for capacity, mean class error for job
    contrast: float = 3.0
    hold_seconds: float = 45.0  # on either side of each requested instant
    shortlist: int = 20
    max_plate_mm: tuple = (188.0, 250.0)

    def __post_init__(self):
        if not all(
            len(v) > 0 and np.isfinite(v).all()
            for v in (self.pitches, self.gaps, self.apertures, self.rolls)
        ):
            raise ValueError("Empty or non-finite search grid")
        if not (
            0 < self.error < 0.5
            and 1 <= self.contrast <= 10000
            and 0 <= self.hold_seconds <= 1800
            and 0 < self.min_feature_mm
            and 0 < self.max_incidence_deg < 70
            and 2 <= self.min_elevation_deg < 90
            and type(self.shortlist) is int
            and self.shortlist >= 1
        ):
            raise ValueError("Invalid search limits")
        if len(self.max_plate_mm) != 2 or not all(0 < v <= 5000 for v in self.max_plate_mm):
            raise ValueError("Supply maximum mask width and height, in mm")
        for normal in self.normals:
            if len(normal) != 2:
                raise ValueError("Expected normals as [azimuth, elevation] in degrees")
            Mount(*normal)
        for a in self.apertures:
            for p in self.pitches:
                for z in self.gaps:
                    Plate(p, self.cells, z, a, Mount(0, 90))


@dataclass(frozen=True)
class Event:
    site: Site
    utc: str
    label: str
    sun: Sun
    track: int
    frame: int

    @property
    def local(self):
        return instant(self.utc).astimezone(ZoneInfo(self.site.zone)).isoformat()

    @property
    def tag(self):
        return f"{self.site.name} {self.local}"


@dataclass
class Job:
    title: str
    events: list
    targets: np.ndarray  # [frame,y,x], fraction of direct all-open signal
    search: Search = field(default_factory=Search)
    light: Lighting = field(default_factory=Lighting)
    tol: Tolerance = field(default_factory=Tolerance)
    inputs: dict = field(default_factory=dict)

    @property
    def size(self):
        return self.targets.shape[2], self.targets.shape[1]

    @property
    def vectors(self):
        return np.array([e.sun.vector for e in self.events])

    @property
    def radii(self):
        return np.array([e.sun.radius for e in self.events])

    @property
    def binary(self):
        return bool(((self.targets == 0) | (self.targets == 1)).all())

    @property
    def y(self):
        return self.targets.reshape(len(self.events), -1)

    def sample(self, seconds=0):
        if not seconds:
            return self.vectors, self.radii
        suns = [solar(e.site, instant(e.utc) + timedelta(seconds=seconds)) for e in self.events]
        return np.array([s.vector for s in suns]), np.array([s.radius for s in suns])

    def metadata(self):
        return dict(
            title=self.title,
            size=self.size,
            events=[asdict(e) for e in self.events],
            light=asdict(self.light),
            tol=asdict(self.tol),
            search=asdict(self.search),
            inputs=self.inputs,
        )


def as_job(meta, targets):
    events = []
    for item in meta["events"]:
        e = item.copy()
        e.update(site=Site(**e["site"]), sun=Sun(**e["sun"]))
        events.append(Event(**e))
    return Job(
        meta["title"],
        events,
        targets,
        Search(**meta["search"]),
        Lighting(**meta["light"]),
        Tolerance(**meta["tol"]),
        meta["inputs"],
    )


def read_image(image, size, mode):
    """Unpremultiplied RGB is decoded as sRGB, with transparency over black."""
    rgba = ImageOps.exif_transpose(image).convert("RGBA")
    rgb = np.asarray(rgba, dtype=float) / 255.0
    c = rgb[:, :, :3]
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lum = (c @ np.array([0.2126, 0.7152, 0.0722])) * rgb[:, :, 3]
    picture = Image.fromarray(lum.astype(np.float32))
    # Letterbox, never silently stretch an image.
    resized = ImageOps.pad(picture, size, method=Image.Resampling.LANCZOS, color=0)
    a = np.clip(np.array(resized, dtype=float), 0, 1)
    if mode == "binary":
        return (a >= 0.5).astype(float)
    if mode == "dither":
        grey = Image.fromarray(np.rint(255 * a).astype(np.uint8))
        return np.array(grey.convert("1"), dtype=float)
    if mode == "gray":
        return np.rint(255 * a) / 255
    raise ValueError("mode must be binary, dither or gray")


def load(path):
    path = Path(path)
    spec = json.loads(path.read_text(encoding="utf-8"))
    known(spec, ["title", "size", "tracks", "mode", "lighting", "tolerance", "search"])
    size = tuple(required(spec, "size"))
    if len(size) != 2 or not all(type(x) is int and 1 <= x <= 1024 for x in size):
        raise ValueError("size must be [width, height] in pixels, both 1–1024")
    title = required(spec, "title")
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 140
        or any(ord(c) < 32 for c in title)
    ):
        raise ValueError("Give the display a short title")
    search = Search(**spec.get("search", {}))
    tol = Tolerance(**spec.get("tolerance", {}))
    light = Lighting(**spec.get("lighting", {}))
    if 2 * tol.edge_mm >= search.min_feature_mm:
        raise ValueError("Twice the edge bias must be less than the printable feature")
    images, events = [], []
    sources = {path.name: sha256(path.read_bytes()).hexdigest()}
    tracks = required(spec, "tracks")
    if not isinstance(tracks, list):
        raise ValueError("Tracks must be an array")
    for n, track in enumerate(tracks):
        known(track, ["site", "label", "frames", "times", "start", "minutes"])
        site = Site(**required(track, "site"))
        files = required(track, "frames")
        if isinstance(files, str):
            files = [files]
        if not files or not isinstance(files, list):
            raise ValueError("Each track needs a frame path or a list of frame paths")
        frames = []
        for name in files:
            if not isinstance(name, str) or Path(name).is_absolute():
                raise ValueError("Use a relative image path inside the job directory")
            p = (path.parent / name).resolve()
            if not p.is_relative_to(path.parent.resolve()) or p.suffix.lower() not in (
                ".png",
                ".gif",
                ".jpg",
                ".jpeg",
                ".tif",
                ".tiff",
                ".bmp",
                ".webp",
                ".pgm",
                ".pbm",
                ".ppm",
            ):
                raise ValueError(f"Use an image inside the job directory: {name}")
            sources[name] = sha256(p.read_bytes()).hexdigest()
            with Image.open(p) as im:
                for f in ImageSequence.Iterator(im):
                    frames.append(read_image(f, size, spec.get("mode", "binary")))
        if "times" in track:
            if "start" in track or "minutes" in track:
                raise ValueError("Use explicit times or an interval")
            if not isinstance(track["times"], list):
                raise ValueError("Explicit times must be a list")
            times = [instant(t, site.zone) for t in track["times"]]
        else:
            start = instant(required(track, "start"), site.zone)
            minutes = float(track.get("minutes", 0))
            times = [start + timedelta(minutes=j * minutes) for j in range(len(frames))]
        if len(times) != len(frames) or any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError(f"{site.name} needs one increasing instant per frame")
        for i, (time, img) in enumerate(zip(times, frames)):
            sun = solar(site, time)
            if sun.el < search.min_elevation_deg:
                raise ValueError(
                    f"Low or absent Sun at {site.name} {time.isoformat()} "
                    f"({sun.el:.2f}°), minimum {search.min_elevation_deg}°"
                )
            label = track.get("label", site.name)
            if not isinstance(label, str) or len(label) > 120 or any(ord(c) < 32 for c in label):
                raise ValueError("Use a short track label")
            events.append(Event(site, time.isoformat(), label, sun, n, i))
            images.append(img)
    if not events:
        raise ValueError("Supply at least one track")
    return Job(title, events, np.array(images), search, light, tol, sources)
