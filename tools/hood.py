"""A passive shade for both Lighthouse rear prints under bounded ambient radiance.

All dimensions are millimetres. This is an illumination and clearance analysis,
not a protective viewing device, structural calculation or safety certification.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from math import atan, degrees, pi, radians, sqrt
from pathlib import Path

import numpy as np
from fade_bound import ACCEL, projected
from path_speed import study

from sunpost.bundle import check_manifest, read
from sunpost.optics import pad_counts
from sunpost.project import json_text


@dataclass(frozen=True)
class Assumptions:
    exterior_pi_L: float = 40000.0
    wall_reflectance: float = 0.02
    port_diameter: float = 10.0
    radius_error: float = 0.25
    dimension_error: float = 1.0
    center_error: float = 1.0
    beam_allowance_deg: float = 0.25
    beam_clearance_mm: float = 8.0
    limiting_angle_deg: float = 23.0
    ambient_reserve: float = 0.05
    board_mm: float = 3.0

    def __post_init__(self):
        if (
            not all(np.isfinite(v) and v >= 0 for v in vars(self).values())
            or self.port_diameter <= 2 * self.radius_error
            or self.wall_reflectance >= 0.5
            or self.ambient_reserve >= 1
            or self.board_mm <= 0
            or self.limiting_angle_deg >= 90
        ):
            raise ValueError("Invalid shade parameters")


def screen_data(d):
    j, p = d.job, d.plate
    w, h = j.size
    pad = pad_counts(p, p.mount.project(j.vectors)[0])
    image = np.array(j.size) * p.pitch
    film = (np.array(j.size) + 2 * pad) * p.pitch + 8
    light = j.light
    sky = d.stats["cloud"]
    # Every full pixel averages one input pupil period. An all-clear back
    # plate bounds its emission for any positive pattern. A finite front only
    # decreases the ideal geometric sky integral.
    coeff = light.transmit * light.clear * (light.black + p.fill * (light.clear - light.black))
    caps = dict(sun=coeff * (light.direct_lux + light.diffuse_lux), sky=coeff * sky["diffuse_lux"])
    return dict(
        image=image,
        film=film,
        exitance=caps,
        reflect=light.reflect,
        pitch=p.pitch,
        presets=dict(sun=light.viewer_lux, sky=sky["viewer_lux"]),
    )


def visibility(d):
    # Change the uniform pedestal into an arbitrary field between zero
    # and an unknown ceiling. Each class may occupy its worst position.
    b = d.stats["duplex"]["bounds"]
    j = d.job
    k = j.light.reflect / pi
    if k <= 0:
        raise ValueError("Use a positive screen reflectance for this study")
    result = {}
    for key in ["nominal", "expected", "overcast"]:
        is_sky = key == "overcast"
        V = d.stats["cloud"]["viewer_lux"] if is_sky else j.light.viewer_lux
        ratio = d.stats["duplex"]["minimum"] if is_sky else j.search.contrast
        lo = np.array(b[key]["weakest_white_cd"]) - k * V
        hi = np.array(b[key]["strongest_black_cd"]) - k * V
        result[key] = dict(
            needed=ratio, cap=float(np.min((lo / ratio - hi) / k)), white=lo, black=hi
        )
    return result


def beam_envelope(d, params):
    """Vertical projections of the geometric beam for the specified schedule only."""
    check = study(d, step=6)
    p = d.plate
    intervals = []
    for arc in check["arcs"]:
        h, q, r, b = projected(d.job, p, arc["event"], 120)
        # A ray in the spherical cap has incidence cosine at least m-angle
        # and projected-slope derivative at most (m-angle)^-2 per radian.
        angle = b["r_max"] + radians(params.beam_allowance_deg)
        m = arc["min_cosine"] - angle
        if m <= 0:
            raise ValueError("The beam can leave the incident hemisphere")
        delta = ACCEL * h * h / 8 + angle / m**2
        intervals.append((q[:, 1].min() - delta, q[:, 1].max() + delta))
    return np.array(intervals)


def screen_multiplier(margin, pitch, depth):
    # A side-wall point sees a subset of the half hemisphere facing the
    # screen. Compare the kernel within each pixel to the pixel average.
    return max(
        (1 + sqrt(2) * pitch / depth) ** 4,
        0.5 * (1 + pitch / margin) * (1 + sqrt(2) * pitch / margin) ** 4,
    )


def leakage(depth, side_distance, radius, reflectance, exterior, screen_rho, multiplier, emission):
    """Upper estimate on every screen point, with all diffuse wall returns."""
    if min(depth, side_distance, radius) <= 0:
        raise ValueError("The port or screen overlaps a side")
    if not (
        0 <= reflectance < 1
        and 0 <= screen_rho <= 1
        and exterior >= 0
        and emission >= 0
        and multiplier >= 1
    ):
        raise ValueError("Invalid radiance limits")
    denom = 1 - reflectance * (1 + screen_rho)
    if denom <= 0:
        raise ValueError("The multiple-bounce majorant is not contractive")
    direct = exterior * (radius / depth) ** 2
    walls = max(direct, 0.5 * exterior * (radius / side_distance) ** 2)
    self_return = reflectance * multiplier * emission / denom
    stray = reflectance * (walls + screen_rho * direct) / denom
    return dict(
        direct=direct,
        wall_direct=walls,
        emission_return=self_return,
        exterior_return=stray,
        ceiling=direct + self_return + stray,
    )


def geometry(dims, params, arcs, width, height, length, y):
    w, h = dims["image"]
    r = params.port_diameter / 2 + params.radius_error
    de = params.dimension_error
    ce = params.center_error
    m = min((width - de - w) / 2 - ce, (height - de - h) / 2 - ce)
    depth = length - de
    port = min((width - de) / 2 - ce, (height - de) / 2 - abs(y) - ce) - r
    if min(m, depth, port) <= 0:
        return None
    gap = min(width - dims["film"][0], height - dims["film"][1]) / 2
    if gap < 10:
        return None
    far = np.hypot(w / 2 + 2 * ce, h / 2 + abs(y) + 2 * ce) + r
    theta = degrees(atan(far / depth))
    if theta > params.limiting_angle_deg:
        return None
    # Both source and port center may move by ce. Check every daylight arc.
    screen_ext = h / 2 + 2 * ce
    low = arcs[:, 0] * length - abs(arcs[:, 0]) * de - screen_ext
    high = arcs[:, 1] * length + abs(arcs[:, 1]) * de + screen_ext
    clearance = float(np.max(np.stack([low - (y + r), y - r - high]), axis=0).min())
    if clearance < params.beam_clearance_mm:
        return None
    mult = screen_multiplier(m, dims["pitch"], depth)
    data = {
        key: leakage(
            depth,
            port,
            r,
            params.wall_reflectance,
            params.exterior_pi_L,
            dims["reflect"],
            mult,
            power,
        )
        for key, power in dims["exitance"].items()
    }
    return dict(
        width=width,
        height=height,
        depth=length,
        port_y=y,
        volume_l=width * height * length / 1e6,
        min_wall_margin=m,
        min_port_side=port,
        max_angle_deg=theta,
        vertical_clearance_mm=clearance,
        multiplier=mult,
        lighting=data,
    )


def evaluate(d, v, params=Assumptions()):
    dims = screen_data(d)
    if d.job.metadata() != v.job.metadata() or d.plate != v.plate:
        raise ValueError("Need identical mounting, screen, timing and lighting")
    sets = [visibility(x) for x in (d, v)]
    arcs = beam_envelope(d, params)
    target = {
        "sun": min(
            dims["presets"]["sun"], *(s[k]["cap"] for s in sets for k in ["nominal", "expected"])
        ),
        "sky": min(dims["presets"]["sky"], *(s["overcast"]["cap"] for s in sets)),
    }
    if min(target.values()) <= 0:
        raise ValueError("Too little separation even in the dark")
    scores = []
    searched = 0
    # Enumerate every integer vertical position in the chosen candidate
    # interval. All feasible centers with a given box have the same volume.
    for length in range(380, 631, 10):
        # Pre-cull only beam obstructions, independent of width and height.
        de, ce = params.dimension_error, params.center_error
        r = params.port_diameter / 2 + params.radius_error
        span = dims["image"][1] / 2 + 2 * ce
        lo = arcs[:, 0] * length - abs(arcs[:, 0]) * de - span
        hi = arcs[:, 1] * length + abs(arcs[:, 1]) * de + span
        offsets = np.arange(-125, 126)[:, None]
        viable = np.maximum(lo - (offsets + r), offsets - r - hi).min(1) >= params.beam_clearance_mm
        for width in range(295, 361, 5):
            for height in range(210, 331, 5):
                searched += len(viable)
                for y in offsets[viable, 0]:
                    p = geometry(dims, params, arcs, width, height, length, int(y))
                    if p is None:
                        continue
                    load = max(p["lighting"][k]["ceiling"] / cap for k, cap in target.items())
                    if load <= 1 - params.ambient_reserve:
                        scores.append(
                            (
                                p["volume_l"],
                                load,
                                -p["vertical_clearance_mm"],
                                width,
                                height,
                                int(y),
                                p,
                            )
                        )
    if not scores:
        raise ValueError("No passing size within the specified design space")
    best = min(scores, key=lambda t: t[:-1])[-1]
    for s in sets:
        for mode, row in s.items():
            V = best["lighting"]["sky" if mode == "overcast" else "sun"]["ceiling"]
            row["min_ratio"] = float(
                np.min(row.pop("white") / (row.pop("black") + dims["reflect"] * V / pi))
            )
    sensitivity = []
    for rho in [0.01, 0.02, 0.03, 0.04, 0.06]:
        for exterior in [20000, 40000, 60000, 80000]:
            table = {
                key: leakage(
                    best["depth"] - params.dimension_error,
                    best["min_port_side"],
                    r,
                    rho,
                    exterior,
                    dims["reflect"],
                    best["multiplier"],
                    power,
                )["ceiling"]
                for key, power in dims["exitance"].items()
            }
            sensitivity.append(
                dict(
                    wall_rho=rho,
                    exterior_pi_L=exterior,
                    **table,
                    meets=all(table[k] <= target[k] for k in table),
                )
            )
    return dict(
        assumed=asdict(params),
        screen=dims,
        arcs=arcs,
        trials=searched,
        feasible=len(scores),
        targets=target,
        selected=best,
        margins=dict(original=sets[0], revised=sets[1]),
        sensitivity=sensitivity,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("original", type=Path)
    p.add_argument("revised", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    reports = [check_manifest(f)["report.json"] for f in (args.original, args.revised)]
    result = evaluate(read(args.original), read(args.revised))
    result["reports"] = reports
    with args.out.open("x") as out:
        out.write(json_text(result))
    print(result["selected"], flush=True)
