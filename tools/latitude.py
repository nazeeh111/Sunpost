"""A sufficient geographic and date band for an entire movie on a fixed plate.

This extends an all-word, time and registration bound. A change of site mostly
translates the spot. Its residual effect on the shape is paid for separately.
Coordinates are geographic degrees. Internal angle derivatives use radians.
"""

from __future__ import annotations

import argparse
import json
from datetime import timedelta
from math import ceil, cos, degrees, pi, radians, sin
from pathlib import Path

import numpy as np
from check_fade import complete, records, replay, validate
from fade_bound import grid, limits
from path_speed import study, terms, unrefracted

from sunpost.bundle import check_manifest, digest, read
from sunpost.project import json_text
from sunpost.solar import instant
from sunpost.tour import equatorial


def rotation():
    """Derivative bounds for the continuous solar-hour-angle function."""
    _, inv_r, lon, eps, _, nut, t = terms()
    v = eps.rotation() * lon.rotation()
    c = cos(eps.value)
    if c <= 0.9:
        raise ValueError("Unexpected obliquity")
    ra_rate = v.first / c
    ra_acc = v.second / c + 2 * ra_rate**2
    dec_acc = (v.second + v.first**2) / c
    # Sidereal term is strictly linear, apart from two very small
    # polynomials and the nutation term.
    sidereal = radians(360.98564736629) / 86400.0
    extra = radians(1.0) * (0.000387933 * t * t + 1 / 38710000 * t * t * t) + nut * eps.rotation()
    return dict(
        min_rate=sidereal - extra.first - ra_rate,
        max_rate=sidereal + extra.first + ra_rate,
        hour_acceleration=extra.second + ra_acc,
        declination_acceleration=dec_acc,
        radius_acceleration=unrefracted()[1].second,
        maximum_parallax=sin(radians(8.794 / 3600)) * inv_r.value,
    )


def window(center, T, rates, days, clock):
    # The nearest culmination is no more than half a revolution away.
    # Reserve clock seconds for nearest-second rounding or imperfect timing.
    travel = (abs(days) + 0.5) * 2 * pi / rates["min_rate"]
    horizon = T + travel + clock
    step = 300
    n = ceil(horizon / step)
    sky = np.array([equatorial(center + timedelta(seconds=i * step)) for i in range(-n, n + 1)])
    # Enclose both members of every paired observation by the range over
    # this entire interval. The Newton interpolation error is paid twice.
    declination = np.ptp(sky[:, 1]) + rates["declination_acceleration"] * step * step / 4 + 1e-10
    radius = np.ptp(sky[:, 2]) + rates["radius_acceleration"] * step * step / 4 + 1.0e-12
    angle = rates["hour_acceleration"] * travel * T + rates["max_rate"] * clock + 5e-9
    return dict(
        days=days,
        anchor_utc=center.isoformat(),
        max_transport_s=travel,
        half_show_s=T,
        half_window_s=horizon,
        grid_seconds=step,
        extra_clock_s=clock,
        deviation_hour=angle,
        deviation_dec=declination,
        deviation_radius=radius,
    )


def refraction_check(site, low, high):
    """The same refraction map at both endpoints cannot stretch these arcs."""
    if not (10 < low <= high < 88):
        raise ValueError("Polar, low or zenith arcs not covered")
    k = radians(1.02 / 60) * (site.pressure / 1010) * 283 / (273 + site.temperature)
    # On the considered elevation interval x'=1-10.3/(e+5.11)^2
    # lies in (0,1). The azimuth scale factor is cos(e+ref)/cos(e).
    if k / sin(radians(low)) ** 2 >= 1 or high + 10.3 / (low + 5.11) >= 90:
        raise ValueError("Refraction range is not established")


def constants(d, envelope, rates, maximum_radius_change=1e-5):
    p = d.plate
    smax = envelope["box_mm"] / p.gap
    x, y, f, v, u, tile = grid(p)
    roles = np.asarray(d.stats["duplex"]["mapping"])
    # Integrate derivative envelopes along a straight line between
    # the two pairs of shape parameters, independently of the spot phase.
    table = []
    for optical, arc in zip(envelope["transitions"], rates["arcs"], strict=True):
        i = optical["event"]
        assert arc["event"] == i and optical["diagnostics"]["box_mm"] == envelope["box_mm"]
        site = d.job.events[i - 1].site
        refraction_check(site, arc["min_geometric_deg"] - 1, arc["max_geometric_deg"] + 1)
        a = optical["limits"]
        rlo, rhi = a["r_min"] - maximum_radius_change, a["r_max"] + maximum_radius_change
        xhi = a["q_max"] + smax
        d_q = limits(p, x, y, f, xhi, 1.0, rlo, rhi, radius_rate=0.0)[1]
        d_r = limits(p, x, y, f, xhi, 0.0, rlo, rhi, radius_rate=1.0)[1]
        mask = np.stack([roles == i, roles == i + 1]).reshape(2, p.cells, p.cells)
        left, right = np.fft.ifft2(mask)[:, v, u] * tile
        code = np.abs(np.stack([left, right, left + right]))
        shape_q = np.einsum("ij,j->i", code, d_q)
        shape_r = np.einsum("ij,j->i", code, d_r)
        table.append(
            dict(
                event=i,
                track=d.job.events[i - 1].track + 1,
                cosine=arc["min_cosine"],
                min_elevation=arc["min_geometric_deg"],
                q_rate=shape_q,
                radius_rate=shape_r,
            )
        )
    return table


def corridor(d, envelope, per_arc, window, rates, lat, slip):
    """Return a sufficient change of each lower envelope, or no claim."""
    if min(lat, slip) < 0:
        raise ValueError("Use nonnegative half-widths")
    g = d.plate.gap
    delta_radius = window["deviation_radius"]
    if delta_radius > 1.0e-5:
        return None
    par = sin(radians(8.794 / 3600)) * delta_radius / radians(0.266563)
    angle = (radians(lat) + window["deviation_dec"] + window["deviation_hour"] + par) / (
        1 - rates["maximum_parallax"]
    )
    if angle > radians(1.0):
        return None
    widths = []
    penalties = []
    for row in per_arc:
        m = row["cosine"] - angle
        if m <= 0 or m < cos(radians(d.job.search.max_incidence_deg)):
            return None
        if row["min_elevation"] - degrees(angle) < d.job.search.min_elevation_deg:
            return None
        ds = angle / m**2
        mm = ds * g + slip
        if mm > envelope["box_mm"]:
            return None
        widths.append(mm)
        penalties.append(
            np.asarray(row["q_rate"]) * ds + np.asarray(row["radius_rate"]) * delta_radius + 1.0e-9
        )
    return np.vstack(penalties), dict(
        half_width_deg=lat,
        extra_shift_mm=slip,
        apparent_angle_deg=degrees(angle),
        largest_combined_shift_mm=max(widths),
        largest_shape_loss=float(np.max(penalties)),
    )


def evaluate(d, manifest, artifact, fade, lat, slip, clock, cmd=None):
    if "box_mm" not in artifact:
        raise ValueError("This extension needs a registration-square bound")
    parents = complete(d, artifact, manifest)
    for k in ("unit", "common_fade", "common_error", "phase_numerators", "phase_denominator"):
        if fade[k] != parents[k]:
            raise ValueError("Incorrect parent fade")
    job = d.job
    intervals = []
    for track in sorted(set(e.track for e in job.events)):
        S = [e for e in job.events if e.track == track]
        if len(S) < 2 or not all(e.site == S[0].site for e in S):
            raise ValueError("Use a set of fixed-site movies")
        intervals.append((instant(S[0].utc), instant(S[-1].utc)))
    if len(set(intervals)) != 1:
        raise ValueError("Study assumes simultaneous equal-length reels")
    start, stop = intervals[0]
    T = (stop - start).total_seconds() / 2
    if T <= 0 or clock < 0 or max(abs(e.site.lat) for e in job.events) + lat > 90:
        raise ValueError("Invalid requested band")
    center = start + timedelta(seconds=T)
    controls = rotation()
    path = study(d)
    assert artifact["acceleration"] >= path["maximum_acceleration_bound"]
    assert artifact["radius_rate"] >= path["radius"]["first"]
    Q = artifact["unit"]
    C = validate([o["knots"] for o in artifact["transitions"]], Q)
    table = constants(d, artifact, path)

    def test(W, a, reg):
        bound = corridor(d, artifact, table, W, controls, a, reg)
        if bound is None:
            return None
        costs, info = bound
        loss = np.ceil(Q * costs).astype(np.int64)
        numbers = C - loss[:, None, :]
        z = np.asarray(fade["common_fade"], dtype=np.int64)
        A, B, U = numbers.min(0).T
        err = int(max((Q - U).max(), (Q - A - z).max(), (z - B).max()))
        if 10 * err > Q:
            return None
        return dict(**info, budget=err, per_transition_loss=loss), numbers

    scenarios = []
    for days in range(6):
        W = window(center, T, controls, days, clock)
        widths = []
        for shift in [0.0, 0.001, 0.002, 0.003, 0.004, 0.005, 0.006, 0.008]:
            low, high = 0.0, 0.1
            if test(W, low, shift) is None:
                widths.append(None)
                continue
            for _ in range(20):
                x = (low + high) / 2
                if test(W, x, shift) is None:
                    high = x
                else:
                    low = x
            widths.append(low)
        scenarios.append(dict(window=W, latitude_half_width_by_shift=widths))
    chosen = scenarios[0]["window"]
    result = test(chosen, lat, slip)
    print(
        "Latitude trade",
        [(r["window"]["days"], r["latitude_half_width_by_shift"]) for r in scenarios],
        flush=True,
    )
    if result is None:
        raise ValueError("This requested band exceeds the verified envelope")
    receipt, curves = result
    comparison = records(curves, Q, dict(error=receipt["budget"], fade=fade["common_fade"]))
    return dict(
        assumption="The idealized plate is moved once. Apply one constant time shift per longitude. Pressure and temperature retained.",
        rates=controls,
        constants=table,
        shift_grid_mm=[0.0, 0.001, 0.002, 0.003, 0.004, 0.005, 0.006, 0.008],
        scenarios=scenarios,
        unit=Q,
        band=receipt,
        clock_s=clock,
        window=chosen,
        rattle=replay(comparison, cmd),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plate", type=Path)
    p.add_argument("envelope", type=Path)
    p.add_argument("fade", type=Path)
    p.add_argument("--lat", type=float, default=0.02, help="latitude half-width in degrees")
    p.add_argument(
        "--shift", type=float, default=0.001, help="additional registration error per axis, mm"
    )
    p.add_argument("--clock", type=float, default=1.0, help="time error in seconds")
    p.add_argument("--runner", type=Path)
    p.add_argument("--rattle", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    if not __debug__:
        raise SystemExit("Assertions required")
    if a.out.exists():
        raise FileExistsError(a.out)
    cmd = (
        ([str(a.runner.resolve())] if a.runner else []) + [str(a.rattle.resolve())]
        if a.rattle
        else None
    )
    artifact = json.loads(a.envelope.read_text())
    fade = json.loads(a.fade.read_text())
    if digest(a.envelope) != fade["curves_sha256"]:
        raise ValueError("Mismatched curves")
    data = evaluate(
        read(a.plate), check_manifest(a.plate), artifact, fade, a.lat, a.shift, a.clock, cmd
    )
    data.update(curves_sha256=digest(a.envelope), fade_sha256=digest(a.fade))
    with a.out.open("x") as out:
        out.write(json_text(data))
    print(data["band"]["budget"], data["rattle"], flush=True)
