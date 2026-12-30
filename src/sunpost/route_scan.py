"""Simulate the actual tiled mask without access to requested image intensities.

The same position inside each cell selects a column of bits. Compress equal
columns, then integrate the moving square pupil exactly over each bitmap
using bilinear evaluations of its summed-area table. Sky, spectrum and solar
disk use separate quadratures. This is a geometric prediction.
"""

import json
from dataclasses import dataclass, replace
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from PIL import Image

from .annual_print import svg
from .appointments import appointments, normalize, parse_time, site_at
from .bundle import fingerprints, new_directory
from .daylight import csv_text, exposure, transit
from .envelope import TILE
from .placement import Result, Work, available, illumination
from .project import json_text
from .route_print import make, paths, read_cells
from .slab import PMMA, SUNNY, disk, entrance
from .solar import Site, solar


def read(root):
    """Read a selected layout without re-running the time optimizer."""
    root = Path(root)
    if root.is_symlink() or any(p.is_symlink() or not p.is_file() for p in root.iterdir()):
        raise ValueError("Use a plain directory of regular print files")
    if not (root / "layout.json").is_file():
        raise ValueError("Scan a printed plan. Blocked requests have no films")
    if fingerprints(root) != json.loads((root / "sha256.json").read_bytes()):
        raise ValueError("The recorded plan has changed. Run check-plan")
    job = normalize(json.loads((root / "request.json").read_bytes()))
    layout = json.loads((root / "layout.json").read_bytes())
    profile = next((p for p in available(job) if p.priority == layout["profile"]), None)
    if type(layout["season"]) is not int or not job["season"] <= layout["season"] <= job["extend"]:
        raise ValueError("Season radius outside the request")
    frames = appointments(job, layout["season"])
    wanted = layout["appointments"]
    if profile is None or len(wanted) != len(frames):
        raise ValueError("Invalid stock or appointment count")
    choices = tuple(
        next((v for v in f.options if v.shift == r["shift"]), None) for f, r in zip(frames, wanted)
    )
    if any(v is None for v in choices):
        raise ValueError("Invalid appointment time")
    d = make(job, frames, Result(profile, choices, (), Work(), 0, season=layout["season"]))
    if json.loads(json_text(d.layout())) != layout or (root / "entrance.svg").read_bytes() != svg(
        d, True, polygons=paths
    ):
        raise ValueError("Invalid mask geometry")
    printed = read_cells(d, (root / "code.svg").read_bytes())
    if printed != d.cells:
        raise ValueError("Mask readback failed")
    return replace(d, cells=printed)


@dataclass
class Pattern:
    p: object
    shape: tuple
    words: np.ndarray
    ids: np.ndarray
    integral: np.ndarray
    area: np.ndarray

    def sample(self, x, y):
        """Evaluate the area integral from the top left, in tile units."""
        n = self.p.side
        if self.p.pad:
            kx, x = np.divmod(x, n)
            ky, y = np.divmod(y, n)
        else:
            x = np.clip(x, 0, n)
            y = np.clip(y, 0, n)
        i = np.minimum(x.astype(int), n - 1)
        j = np.minimum(y.astype(int), n - 1)
        a = x - i
        b = y - j
        s = self.integral
        base = (
            (1 - a) * (1 - b) * s[:, j, i]
            + a * (1 - b) * s[:, j, i + 1]
            + (1 - a) * b * s[:, j + 1, i]
            + a * b * s[:, j + 1, i + 1]
        )
        if not self.p.pad:
            return base
        # Integral of a periodically continued bitmap. The identity holds
        # on both sides of the origin, including negative floor quotients.
        col = (1 - b) * s[:, j, n] + b * s[:, j + 1, n]
        row = (1 - a) * s[:, n, i] + a * s[:, n, i + 1]
        total = s[:, n, n].reshape((-1,) + (1,) * np.ndim(x))
        return base + kx * col + ky * row + kx * ky * total

    def square(self, x, y, half=None):
        n = self.p.side
        widths = (self.p.half, self.p.hy) if half is None else np.broadcast_to(half, (2,))
        a, b = [v / TILE for v in widths]
        if not np.isfinite([a, b]).all() or min(a, b) <= 0:
            raise ValueError("Use two positive pupil half widths")
        sx, sy = self.p.origin
        u, v = np.broadcast_arrays(
            (np.asarray(x) - sx) / TILE + n / 2, (np.asarray(y) + self.p.phase - sy) / TILE + n / 2
        )
        edge = (self.p.pad + 0.5) * n
        if np.any((np.abs(u - n / 2) > edge - a) | (np.abs(v - n / 2) > edge - b)):
            raise ValueError("This perturbation exceeds the entrance apron")
        w = (
            self.sample(u + a, v + b)
            - self.sample(u - a, v + b)
            - self.sample(u + a, v - b)
            + self.sample(u - a, v - b)
        ) / (4 * a * b)
        return np.clip(w, 0, 1)

    def gated(self, x, y, east, north, stop):
        """Actual geometric clear fraction under the side fins.

        The transmitted horizontal span can shrink continuously to zero.
        Account for the two end caps where the active field sees them
        uniformly. Decline an observation with a spatially varying shadow.
        """
        n = self.p.side
        width = self.p.pitch / 2 - stop["wall_um"] / 2
        a, b = self.p.half, self.p.hy
        left = np.maximum(-a, east - width)
        r = np.minimum(a, east + width)
        ok = left < r
        # An output point whose backward extension crosses an end wall
        # cannot see sky. Compare the full central display with that stop.
        border = 10000 + self.p.pad * self.p.pitch - stop["wall_um"]
        height = self.shape[0] * self.p.pitch
        sx, sy = self.p.origin
        offset = y + north - sy
        off = np.abs(offset) >= height + border
        partial = ok & ~off & (np.abs(offset) > border)
        if np.any(partial):
            raise ValueError(
                "End caps shade only part of this field. The uniform-screen scan is unavailable at this angle"
            )
        ok = ok & ~off
        r = np.where(ok, r, 0)
        left = np.where(ok, left, 0)
        x0 = (x + left - sx) / TILE + n / 2
        x1 = (x + r - sx) / TILE + n / 2
        y0 = (y + self.p.phase - sy - b) / TILE + n / 2
        y1 = y0 + 2 * b / TILE
        power = (
            (self.sample(x1, y1) - self.sample(x0, y1) - self.sample(x1, y0) + self.sample(x0, y0))
            * TILE**2
            / (4 * a * b)
        )
        return np.clip(power, 0, 1)

    def direct(
        self,
        vectors,
        radii,
        order=2,
        *,
        thickness=None,
        shift=(0, 0),
        half=None,
        bands=PMMA,
        stop=None,
    ):
        """Return class powers normalized by direct flux. Includes one interface."""
        v = np.asarray(vectors, float).reshape(-1, 3)
        rad = np.broadcast_to(radii, (len(v),))
        z = self.p.z if thickness is None else thickness
        if not np.isfinite(z) or z <= 0 or not np.isfinite(shift).all() or np.shape(shift) != (2,):
            raise ValueError("Use a finite shift and thickness")
        batches = []
        size = max(1, 131072 // (4 * order * order * len(self.words)))
        for start in range(0, len(v), size):
            points, weight = disk(v[start : start + size], rad[start : start + size], order)
            mu = points[..., 2]
            if np.any(mu <= 0):
                raise ValueError("Use a disk fully above the horizon")
            total = np.zeros((len(self.words), len(points)))
            flux = np.zeros(len(points))
            for _, n, power in bands:
                gain = power * weight * mu * entrance(mu, n)
                k = -z / np.sqrt(n * n - 1 + mu * mu)
                x = points[..., 0] * k + shift[0]
                y = points[..., 1] * k + shift[1]
                if stop is None:
                    hit = self.square(x, y, half)
                else:
                    if half is not None or thickness is not None or any(shift):
                        raise ValueError("Use the nominal sheet when simulating the physical stop")
                    ray = -stop["height_um"] / mu
                    hit = self.gated(x, y, ray * points[..., 0], ray * points[..., 1], stop)
                total += np.sum(hit * gain, axis=2)
                flux += gain.sum(1)
            batches.append((total.T / flux[:, None], flux))
        if not batches:
            return np.zeros((0, len(self.words))), np.zeros(0)
        a, b = map(np.concatenate, zip(*batches))
        if np.max(a.sum(1)) > 1 + 1e-8 or (stop is None and np.min(a.sum(1)) < 1 - 1e-8):
            raise ArithmeticError("Direct energy did not close")
        return a, b

    def sky(self, order=2):
        """Finite pupil, uniform radiance, Gauss integration within each tile."""
        if not 1 <= order <= 6:
            raise ValueError("Use quadrature orders 1 through 6")
        n = self.p.side
        z = self.p.z
        t = TILE / z
        copies = 1 + 2 * self.p.pad
        # Integrate over each pupil translate. Cells outside the reachable
        # entrance disk contribute zero after the inverse Snell transform.
        q = (np.arange(n * copies) - n * copies / 2 + 0.5) * t
        nodes, weights = np.polynomial.legendre.leggauss(order)
        dx = (nodes[:, None] * t / 2 - nodes[None, :] * self.p.half / z).ravel() + self.p.origin[
            0
        ] / z
        dy = (nodes[:, None] * t / 2 - nodes[None, :] * self.p.hy / z).ravel() + (
            self.p.origin[1] - self.p.phase
        ) / z
        a = np.outer(weights, weights).ravel() / 4
        density = np.zeros((n * copies, n * copies))
        for v, u in zip(dx, a):
            for w, b in zip(dy, a):
                rr = (q[None, :] + v) ** 2 + (q[:, None] + w) ** 2
                for _, index, wt in PMMA:
                    mu2 = 1 - index**2 * rr / (1 + rr)
                    transmission = entrance(np.sqrt(np.maximum(mu2, 0)), index)
                    density += (
                        wt * u * b * t * t * transmission * index**2 / (np.pi * (1 + rr) ** 2)
                    )
        period = density.reshape(copies, n, copies, n).sum(axis=(0, 2))
        return np.bincount(self.ids.ravel(), weights=period.ravel(), minlength=len(self.words))

    def screen(self, hit, flux, light=SUNNY, sky=None):
        """Cell-averaged luminance for each exposure, including screen reflections."""
        k = self.sky() if sky is None else sky
        b = light.black
        c = light.clear - b
        f = 4 * self.p.half * self.p.hy / self.p.pitch**2
        direct = light.direct_lux * flux[:, None]
        diffuse = light.diffuse_lux
        common = b * (b + f * c) * (direct + diffuse * k.sum())
        gain = b * c * self.area * (direct + diffuse * k.sum()) + f * c * c * (
            direct * hit + diffuse * k
        )
        energy = common + gain @ self.words
        return ((energy * light.transmit + light.reflect * light.viewer_lux) / np.pi).reshape(
            -1, *self.shape
        )


def pattern(p, size, cells):
    """Input is a sequence of physical per-pixel openings, never the source movies."""
    n = p.side
    length = (n * n + 7) // 8
    raw = np.frombuffer(b"".join(int(m).to_bytes(length, "little") for m in cells), np.uint8)
    bitmap = np.unpackbits(raw.reshape(-1, length), axis=1, count=n * n, bitorder="little")
    keys, labels = np.unique(np.packbits(bitmap.T, axis=1), axis=0, return_inverse=True)
    words = np.unpackbits(keys, axis=1, count=len(cells)).astype(float)
    if len(words) > 65:
        raise ValueError("Unexpected number of distinct printed columns")
    ids = labels.reshape(n, n)
    maps = ids == np.arange(len(keys))[:, None, None]
    integral = np.pad(
        maps.cumsum(1, dtype=np.int32).cumsum(2, dtype=np.int32), ((0, 0), (1, 0), (1, 0))
    )
    return Pattern(p, tuple(reversed(size)), words, ids, integral, maps.mean(axis=(1, 2)))


def preview_light(job):
    values = illumination(job)
    if values is None:
        return SUNNY, 3
    D, S, V, R = values
    return replace(SUNNY, direct_lux=D, diffuse_lux=S, viewer_lux=V), R


def _classes(d, pattern):
    groups = {}
    for i, f in enumerate(d.frames):
        groups.setdefault(f.word, []).append(i + 1)
    return [groups.get("".join(map(str, row.astype(int))), []) for row in pattern.words]


def _addressed(d, site, ms, stamp, slots):
    for index in slots:
        f, o = d.frames[index - 1], d.choices[index - 1]
        track = d.job["tracks"][f.track]
        if abs(site.lat - track["lat"]) > track["radius"] + 1e-12:
            continue
        if track["date"] == "annual" and abs(ms - o.at) <= d.job["hold"]:
            return True
        if track["date"] != "annual" and abs(site.lon - track["lon"]) < 1e-9:
            if track["clock"] == "solar":
                if (
                    abs(ms - o.at) <= d.job["hold"]
                    and -d.season * 86400 - 3600
                    < (stamp - o.utc).total_seconds()
                    < (d.season + d.job.get("run_days", 1) - 1) * 86400 + 3600
                ):
                    return True
            elif abs((stamp - o.utc).total_seconds()) <= d.job["hold"] * 60:
                return True
    return False


def scan(d, site, day, *, step=1, light=None, ratio=None, threshold=0.9):
    if type(step) is not int or not 1 <= step <= 60 or not 0.5 < threshold <= 1:
        raise ValueError("Use a step of 1–60 minutes and a hit threshold above 0.5 through 1")
    default, target = preview_light(d.job)
    light = default if light is None else light
    ratio = target if ratio is None else ratio
    if not 1 < ratio < 10000:
        raise ValueError("Use contrast greater than one")
    noon = transit(site, day)
    zone = ZoneInfo(site.zone)
    points = []
    # Center the regular samples on transit and exclude the branch cut at midnight.
    for t in range(-(719 // step) * step, 720, step):
        stamp = exposure(site, noon, t)
        sun = solar(site, stamp)
        if sun.el > sun.radius:
            points.append((t + 720, stamp, sun))
    model = pattern(d.p, d.job["size"], d.cells)
    groups = _classes(d, model)
    from .fins import certificate

    stop = certificate(d)
    hit, flux = model.direct(
        [s.vector for _, _, s in points], [s.radius for _, _, s in points], stop=stop
    )
    predicted = model.screen(hit, flux, light)
    rows = []
    bands = []
    local = {
        f.track
        for f, o in zip(d.frames, d.choices)
        if abs(d.job["tracks"][f.track]["lat"] - site.lat)
        <= d.job["tracks"][f.track]["radius"] + 1e-10
        and (
            d.job["tracks"][f.track]["date"] == "annual"
            or (
                abs(d.job["tracks"][f.track]["lon"] - site.lon) < 1e-9
                and -86400 * (d.season + 0.5)
                < (noon - o.utc).total_seconds()
                < 86400 * (d.season + d.job.get("run_days", 1) - 0.5)
            )
        )
    }
    guard = tuple(map(parse_time, d.job["guard"])) if d.job["guard"] else None
    for i, (minute, stamp, sun) in enumerate(points):
        k = int(hit[i].argmax())
        v = hit[i, k]
        ids = groups[k] if v + 1e-10 >= threshold else []
        word = model.words[k].astype(bool)
        measured = predicted[i].ravel()
        contrast = None
        if ids and word.any() and not word.all():
            contrast = float(measured[word].min() / max(1e-12, measured[~word].max()))
        clear = contrast is not None and contrast >= ratio
        addressed = _addressed(d, site, minute, stamp, ids)
        kind = (
            ("scheduled" if addressed else "extra")
            if clear
            else ("dim or flat" if ids else "mixed or blank")
        )
        other = bool(clear and local and all(d.frames[q - 1].track not in local for q in ids))
        inside = bool(local and guard and guard[0] <= minute <= guard[1])
        name = " ".join(map(str, ids))
        wall = stamp.astimezone(zone).isoformat(timespec="seconds")
        row = dict(
            solar_minute=minute,
            local=wall,
            elevation_deg=round(sun.el, 5),
            matching_slots=name,
            power_fraction=round(float(v), 9),
            contrast=None if contrast is None else round(contrast, 6),
            classification=kind,
            other_track=other,
            inside_guard=inside,
        )
        rows.append(row)
        if clear:
            if (
                not bands
                or bands[-1]["slots"] != ids
                or bands[-1]["kind"] != kind
                or bands[-1]["last_solar_minute"] != minute - step
            ):
                bands.append(
                    dict(slots=ids, kind=kind, first_solar_minute=minute, first_local=wall)
                )
            bands[-1].update(last_solar_minute=minute, last_local=wall)
    report = dict(
        model="disk and aperture quadrature on the SVG masks, uniform diffuse radiance",
        stop=stop,
        sky_and_ink="unshaded load retained even when side fins block direct paths",
        day=day,
        location=dict(lat=site.lat, lon=site.lon, zone=site.zone),
        step_min=step,
        min_power_fraction=threshold,
        minimum_contrast=ratio,
        lighting=vars(light),
        daylight_samples=len(points),
        shown_samples=sum(r["classification"] == "scheduled" for r in rows),
        extra_samples=sum(r["classification"] == "extra" for r in rows),
        foreign_samples=sum(r["other_track"] for r in rows),
        protected_samples=sum(r["inside_guard"] for r in rows),
        foreign_within_guard=sum(r["inside_guard"] and r["other_track"] for r in rows),
        visible_runs=bands,
    )
    return report, rows, predicted


def contact(predicted, limit=16):
    """A sparse strip for inspecting a scan. The same exposure applies to every image."""
    if len(predicted) == 0:
        return None
    n, h, w = predicted.shape
    keep = np.rint(np.linspace(0, n - 1, min(n, limit))).astype(int)
    samples = predicted[keep]
    a = np.sqrt(np.maximum(0, samples) / max(1e-8, float(np.max(predicted))))
    grid = np.zeros((h + 2, len(keep) * (w + 1) + 1))
    for i, c in enumerate(a):
        grid[1:-1, i * (w + 1) + 1 : i * (w + 1) + 1 + w] = c
    raw = (grid[..., None] * np.array([255, 209, 121])).astype(np.uint8)
    return Image.fromarray(raw).resize(
        (grid.shape[1] * 8, grid.shape[0] * 8), Image.Resampling.NEAREST
    )


def run_scan(a):
    d = read(a.folder)
    if a.track is not None:
        if not 1 <= a.track <= len(d.job["tracks"]):
            raise ValueError("Track number is outside this plan")
        site = site_at(d.job["tracks"][a.track - 1])
        if a.zone:
            raise ValueError("Use --zone with --site only")
    else:
        site = Site("Scan", *a.site, a.zone or "UTC")
    light, ratio = preview_light(d.job)
    if a.lux is not None:
        D, S, V = a.lux
        light = replace(light, direct_lux=D, diffuse_lux=S, viewer_lux=V)
    report, rows, images = scan(
        d, site, a.date, step=a.step, light=light, ratio=ratio if a.contrast is None else a.contrast
    )
    with new_directory(a.out) as root:
        (root / "scan.json").write_text(json_text(report), encoding="utf8")
        if rows:
            (root / "readings.csv").write_bytes(csv_text(rows).encode())
            np.save(root / "luminance.npy", images, allow_pickle=False)
            contact(images).save(root / "day.png")
    return report
