"""A portable editor for the independent source bits of a paired plate.

A source pixel is a vector of bits. The light at that pixel is an affine
function of those bits. This file precomputes the operator, never a movie.
The browser also receives the exact film mapping and fixed drawing template.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .cloud import irradiance
from .motion import field
from .optics import kernels
from .project import json_text
from .solar import instant, solar
from .stress import _table


def operator(d):
    """One row per event and one per sky pixel. Last column is the offset."""
    j, p = d.job, d.plate
    k, n = d.H.shape
    roles = np.array(d.stats["duplex"]["mapping"])
    off = (roles < 0).astype(float)
    # A positive index prints a frame bit, a negative one prints its inverse.
    # Column 0 is the independent sky still, and the last column is constant.
    A = np.zeros((n, k + 2))
    A[np.arange(n), abs(roles)] = np.where(roles < 0, -1.0, 1.0)
    A[:, -1] = off

    def direct(H, mu):
        bg, veil, gain = j.light.factors(mu, p.fill)
        L = gain[:, None] * (H @ A) + veil[:, None] * A.mean(axis=0)
        L[:, -1] += bg
        return L

    rows = direct(d.H, p.mount.project(j.vectors)[1])
    hw = _table(irradiance(d), p.cells)
    layer = d.stats["cloud"]
    light = j.light
    scale = light.transmit * layer["diffuse_lux"] / (np.pi * n)
    sky = scale * (light.clear - light.black) * (hw @ A)
    sky[:, -1] += light.reflect * layer["viewer_lux"] / np.pi + scale * hw.sum(1) * light.black
    return rows, sky, direct


def coefficients(d, segments):
    """Propagate intermediate times independently of the targets on the plate."""
    j, p = d.job, d.plate
    rows, sky, direct = operator(d)
    tracks = []
    for i, e in enumerate(j.events):
        if len(tracks) == e.track:
            tracks.append(dict(name=e.site.name, zone=e.site.zone, frames=[], samples=[]))
        track = tracks[e.track]
        track["frames"].append(i + 1)
        at = instant(e.utc)
        track["samples"].append(dict(utc=e.utc, light=rows[i]))
        if i + 1 < len(j.events) and j.events[i + 1].track == e.track and segments > 1:
            other = j.events[i + 1]
            span = instant(other.utc) - at
            times = [at + span * (t / segments) for t in range(1, segments)]
            sources = [solar(e.site, t) for t in times]
            try:
                q, mu = field(j, p, [s.vector for s in sources])
                matrix = kernels(p, q, [s.radius for s in sources], oversample=3)
                levels = direct(matrix, mu)
            except ValueError:
                # A valid set of appointments can straddle nighttime.
                # Never substitute a made-up image for an unsupported interval.
                levels = [None] * len(times)
            track["samples"].extend(
                dict(utc=t.isoformat(), light=row) for t, row in zip(times, levels)
            )
    return tracks, sky


def art(d):
    source = np.vstack((np.ravel(d.stats["cloud"]["target"]), d.job.y))
    return ["".join("1" if x else "0" for x in row) for row in source]


def recipe(d):
    """An input file using the actual searched geometry and UTC appointments."""
    p, j = d.plate, d.job
    tracks = []
    for i, e in enumerate(j.events):
        if len(tracks) == e.track:
            tracks.append(dict(site=asdict(e.site), label=e.label, times=[], frames=[]))
        tracks[-1]["times"].append(e.utc)
        tracks[-1]["frames"].append(f"frames/{i + 1}.pgm")
    search = asdict(j.search)
    search.update(
        normals=[[p.mount.az, p.mount.el]],
        rolls=[p.mount.roll],
        pitches=[p.pitch],
        apertures=[p.aperture],
        gaps=[p.gap],
        cells=p.cells,
        shortlist=1,
    )
    return dict(
        title=j.title,
        size=j.size,
        tracks=tracks,
        search=search,
        lighting=asdict(j.light),
        tolerance=asdict(j.tol),
    )


def templates(d, folder):
    from .viewer import FILMS

    p = d.plate
    root = folder / "fabrication"
    content = {}
    for name in FILMS:
        if name not in ["rear.svg", "film-pair.pdf"]:
            content["fabrication/" + name] = base64.b64encode((root / name).read_bytes()).decode(
                "ascii"
            )
    schedule = io.StringIO(newline="")
    with (folder / "schedule.csv").open(encoding="utf8", newline="") as f:
        csv.writer(schedule).writerows(row[:14] for row in csv.reader(f))
    content["schedule.csv"] = base64.b64encode(schedule.getvalue().encode()).decode("ascii")
    source = (root / "rear.svg").read_text(encoding="utf8")
    prefix, rest = source.split('<g id="openings" fill="white">\n')
    join = "</g>\n"
    tail = join + rest.split(join, 1)[1]
    head = prefix + '<g id="openings" fill="white">\n'
    from .optics import pad_counts

    px, py = pad_counts(p, p.mount.project(d.job.vectors)[0])
    return dict(
        fixed=content,
        begin=head,
        end=tail,
        step=p.feature,
        x0=4 + px * p.pitch,
        y0=4 + py * p.pitch,
        width=(d.job.size[0] + 2 * px) * p.pitch + 8,
    )


def payload(d, folder, segments=12):
    if "duplex" not in d.stats:
        raise ValueError("Studio needs an independently paired duplex plate")
    if type(segments) is not int or not 1 <= segments <= 60:
        raise ValueError("Use between 1 and 60 subdivisions")
    j = d.job
    settings = recipe(d)
    labels = d.stats["duplex"]["mapping"]
    sky = d.stats["cloud"]
    tag = hashlib.sha256(
        json_text([labels, settings["size"], [e.utc for e in j.events], asdict(d.plate)]).encode()
    ).hexdigest()
    tracks, overcast = coefficients(d, segments)
    layer = j.light
    white = float(sum(layer.factors(1, d.plate.fill)))
    # One common exposure for all possible replacement stills. An affine
    # row's maximum on the binary cube is its offset plus positive slopes.
    sky_white = float(np.max(overcast[:, -1] + np.maximum(0, overcast[:, :-1]).sum(1)))
    return dict(
        id=tag,
        title=j.title,
        width=j.size[0],
        height=j.size[1],
        cells=d.plate.cells,
        segments=segments,
        tracks=tracks,
        roles=labels,
        source=art(d),
        sky=overcast,
        print=templates(d, folder),
        job=settings,
        lighting=dict(
            white=white,
            skyWhite=sky_white,
            direct=layer.direct_lux,
            front=layer.diffuse_lux,
            viewer=layer.viewer_lux,
            sky=sky["diffuse_lux"],
            room=sky["viewer_lux"],
        ),
        minimum=d.stats["duplex"]["minimum"],
    )


def html(d, folder, segments=12):
    root = Path(__file__).parent
    dataset = payload(d, Path(folder), segments)

    def load(name):
        return (root / name).read_text(encoding="utf-8")

    from .project import json_text

    obj = json.loads(json_text(dataset))
    raw = json.dumps(obj, separators=(",", ":"), allow_nan=False, ensure_ascii=True).replace(
        "<", "\\u003c"
    )
    font = base64.b64encode((root / "InterVariable.woff2").read_bytes()).decode("ascii")
    page = load("studio.html").replace("%%FONT%%", font).replace("%%OFL%%", load("Inter-OFL.txt"))
    page = page.replace("%%PRESS%%", load("press.js")).replace("%%CONTROL%%", load("studio.js"))
    return page.replace("%%DATA%%", raw)
