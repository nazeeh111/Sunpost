"""Generate an offline, self-contained optical instrument. No keyframe lookup."""

import base64
import json
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np

from .atlas import viewer_sites
from .optics import pad_counts

FILMS = (
    "front.svg",
    "rear.svg",
    "film-pair.pdf",
    "spacer.stl",
    "spacer.dxf",
    "seats.csv",
    "base.svg",
    "BUILD.md",
)
ACCESSORY = ("wells.dxf", "wells.stl", "BUILD.md", "mixer.json", "sha256.json")


def packed(a):
    return base64.b64encode(np.packbits(a.ravel(), bitorder="little")).decode("ascii")


def diffuser(d, folder):
    """Embed per-tile flux coefficients, with a small output grid for magnification."""
    from .bundle import fingerprints
    from .mixer import Mixer, center, transport

    if "cloud" in d.stats:
        raise ValueError("This insert changes the illumination of the overcast picture")
    if not folder:
        return None
    path = Path(folder)
    if fingerprints(path) != json.loads((path / "sha256.json").read_text()):
        raise ValueError("Screen insert files changed")
    plan = json.loads((path / "mixer.json").read_text())
    src = plan["source"]
    p = d.plate
    if (
        src["rear_bitmap_sha256"] != sha256(d.mask.raster().tobytes()).hexdigest()
        or src["pixels"] != list(d.job.size)
        or p.pitch != src["plate_pitch"]
    ):
        raise ValueError("The insert was designed for a different film")
    chosen = plan["selected"]
    info = chosen["model"]
    obj = Mixer(**{k: info[k] for k in ["rim", "reflectance", "height", "exit_transmit"]})
    n = obj.clear(p)
    K, _ = transport(p, obj, images=chosen["image_radius"], order=chosen["quadrature"])
    gain = np.zeros((p.cells, p.cells))
    center(p, obj, gain)[:] = K.sum(axis=0).reshape(n, n) * obj.exit_transmit
    # Area-average the output of the lambertian model over at most 10x10 bins.
    z = min(n, 10)
    edges = np.linspace(0, n, z + 1)
    x = np.arange(n)
    S = np.maximum(0, np.minimum(edges[1:, None], x + 1) - np.maximum(edges[:-1, None], x)) * z / n
    view = np.kron(S, S) @ K * obj.exit_transmit
    if not np.allclose(view.mean(axis=0) * n * n, K.sum(axis=0) * obj.exit_transmit):
        raise ArithmeticError("Resampling changed the well's power")
    return dict(
        gain=gain.ravel().tolist(),
        model=info,
        summary=chosen["nominal"],
        detail=base64.b64encode(view.astype("<f4").tobytes()).decode("ascii"),
        bins=z,
    )


def data(d, *, insert=None):
    p, j, m = d.plate, d.job, d.mask
    evs = []
    for e in j.events:
        evs.append(
            dict(
                id=e.track,
                site=asdict(e.site),
                label=e.label,
                iso=e.utc,
                local=e.local,
                az=e.sun.az,
                el=e.sun.el,
                radius=e.sun.radius,
            )
        )
    ps = pad_counts(p, p.mount.project(j.vectors)[0])
    layer = d.stats.get("cloud")
    if layer:
        layer = {k: layer[k] for k in ["diffuse_lux", "viewer_lux", "luminance", "overcast"]}
    return dict(
        title=j.title,
        basis=p.mount.basis().tolist(),
        plate=asdict(p),
        size=list(j.size),
        pad=ps.tolist(),
        events=evs,
        repeats=viewer_sites(d),
        minEl=j.search.min_elevation_deg,
        maxInc=j.search.max_incidence_deg,
        light=asdict(j.light),
        patterns=packed(m.patterns),
        count=len(m.patterns),
        index=m.index.ravel().tolist(),
        summary=d.stats["nominal"],
        allowed=j.search.error,
        threshold=j.search.contrast,
        capacity=[d.stats["capacity"][k] for k in ("lower", "upper")],
        mix=diffuser(d, insert) if insert else None,
        cloud=layer,
        white=max(1, float(sum(j.light.factors(1, p.fill)))),
    )


def printable(folder, *, insert=None):
    """Package the enumerated build files only. Never scoop up unrelated local files."""
    buffer = BytesIO()
    files = [("schedule.csv", folder / "schedule.csv")]
    files.extend(("fabrication/" + name, folder / "fabrication" / name) for name in sorted(FILMS))
    if insert:
        files.extend(("insert/" + name, Path(insert) / name) for name in ACCESSORY)
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as z:
        for name, path in files:
            k = ZipInfo(name)
            k.compress_type = ZIP_DEFLATED
            z.writestr(k, path.read_bytes())
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def html(d, folder=None, *, more=(), label=None, inserts=None):
    root = Path(__file__).parent
    lib = []
    for model, path, name in [(d, folder, label or d.job.title), *more]:
        insert = (inserts or {}).get(path)
        lib.append(
            dict(
                name=name,
                film=data(model, insert=insert),
                download=printable(path, insert=insert) if path else None,
            )
        )
    atlas = json.loads((root / "land.json").read_text())
    template = (root / "viewer.html").read_text(encoding="utf-8")
    template += "\n".join(
        (root / v).read_text(encoding="utf-8") for v in ["engine.js", "map.js", "view.js"]
    )
    template += "\n</script></body></html>\n"
    blob = json.dumps(
        dict(editions=lib, land=atlas["polygons"]),
        separators=(",", ":"),
        allow_nan=False,
        ensure_ascii=True,
    ).replace("<", "\\u003c")
    font = base64.b64encode((root / "InterVariable.woff2").read_bytes()).decode("ascii")
    license = (root / "Inter-OFL.txt").read_text(encoding="utf-8")
    return template.replace("%%INTER%%", font).replace("%%OFL%%", license).replace("%%DATA%%", blob)
