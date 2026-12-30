"""Recover a local coordinate frame from ordered shadow tips on level paper.

The sheet has +x right, +y toward its marked top. A vertical post of height
h at the origin gives a direction proportional to (-x, -y, h). No clock,
civil date, location or external service is required by the circle fit.
"""

from math import asin, atan2, cos, degrees, hypot, isfinite, radians, sin

import numpy as np

from .solar import solar


def _tangent_polygon(rows, axis, east, meridian, errors, drift, minimum=0.0):
    # Reflect the possible pole to k >= 0, then write it as
    # x*east+y*meridian+k*axis. Absolute declination differences are unchanged.
    # Independent strip relaxations are conservative even when the unknown
    # error vectors and the unknown k are shared across constraints.
    poly = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    for i, u in enumerate(rows):
        for j, v in enumerate(rows[:i]):
            a = float((u - v) @ east)
            b = float((u - v) @ meridian)
            projection = float((u - v) @ axis)
            for sign in (1, -1):
                c = sign * projection
                cap = errors[i] + errors[j] + drift + 2e-12 - min(minimum * c, c)
                out = []
                point = poly[-1]
                prev = sign * (a * point[0] + b * point[1]) - cap
                for end in poly:
                    cur = sign * (a * end[0] + b * end[1]) - cap
                    if (cur > 0) != (prev > 0):
                        w = prev / (prev - cur)
                        out.append(
                            (point[0] + w * (end[0] - point[0]), point[1] + w * (end[1] - point[1]))
                        )
                    if cur <= 0:
                        out.append(end)
                    point, prev = end, cur
                if not out:
                    raise ValueError("No pole fits the declared measurement limits")
                poly = out
    radius = max(hypot(x, y) for x, y in poly) + 2e-10
    return min(1.0, radius), poly


def _pole_fit(rows):
    # Cross-platform eigenvector sign is arbitrary. Chronological order fixes
    # it, conditional on monotone solar hour angle increments under 180°.
    _, sv, rotation = np.linalg.svd(rows - rows.mean(0), full_matrices=False)
    if sv[1] < 1e-6 or sv[1] < 1.2 * sv[2]:
        raise ValueError("Too little curvature. Space the marks farther apart on the same day")
    pole = rotation[2]
    pair = np.cross(rows[:-1], rows[1:])
    if pair.sum(0) @ pole > 0:
        pole = -pole
    return pole, sv, pair


def survey(
    points,
    height_mm=40.0,
    *,
    mark_mm=0.4,
    height_error_mm=0.15,
    ray_error_deg=0.1,
    declination_span_deg=0.2,
):
    """Fit a small circle. Uncertainty uses hard errors and a seasonal drift limit.

    Mark error is Euclidean tip error, including error of the origin. External
    ray error includes leveling, post lean, parallax, refraction and reading
    bias not counted in mark_mm. No automatic outlier deletion.
    """
    tips = np.asarray(points, dtype=float)
    if (
        tips.ndim != 2
        or tips.shape[1] != 2
        or not 3 <= len(tips) <= 80
        or not np.isfinite(tips).all()
    ):
        raise ValueError("Enter 3–80 ordered pairs of finite millimetre coordinates")
    if not (
        0 < height_mm <= 10000
        and 0 <= mark_mm < height_mm / 2
        and 0 <= height_error_mm < height_mm / 2
        and 0 <= ray_error_deg <= 10
        and 0 <= declination_span_deg <= 2
    ):
        raise ValueError("Check the post height and nonnegative uncertainty budgets")
    raw = np.column_stack([-tips, np.full(len(tips), height_mm)])
    size = np.linalg.norm(raw, axis=1)
    if np.any(size > height_mm * 12):
        raise ValueError("Very low Sun. Take the marks nearer noon")
    rows = raw / size[:, None]
    pole, sv, pair = _pole_fit(rows)
    horiz = hypot(*pole[:2])
    if horiz < 1e-5:
        raise ValueError("No horizontal pole projection. North is unresolved")
    north = np.r_[pole[:2] / horiz, 0.0]
    east = np.array([north[1], -north[0], 0.0])
    meridian = np.cross(east, pole)
    angles = np.rad2deg(np.arctan2(-(rows @ east), rows @ meridian))
    order = np.diff(np.unwrap(np.radians(angles)))
    span = degrees(float(order.sum()))
    if order.min() <= 0 or span >= 180:
        raise ValueError("Use a single ordered sweep strictly shorter than twelve solar hours")
    errors = np.arcsin(hypot(mark_mm, height_error_mm) / size) + radians(ray_error_deg)
    drift = radians(declination_span_deg)
    radius, poly = _tangent_polygon(rows, pole, east, meridian, errors, drift)
    for _ in range(2):
        if radius >= 1.0:
            break
        minimum = max(0.0, (1 - radius**2) ** 0.5 - 1e-10)
        radius, poly = _tangent_polygon(rows, pole, east, meridian, errors, drift, minimum)
    floor = max(0.0, (1 - radius**2) ** 0.5 - 1e-10)
    angle = asin(radius)
    chord = 2 * sin(angle / 2)
    # Is the opposite pole inconsistent with at least one ordered pair?
    slack = -pair @ pole - np.linalg.norm(pair, axis=1) * chord - errors[:-1] - errors[1:]
    oriented = radius < 1 and slack.max() > 0
    lat = degrees(atan2(pole[2], horiz))
    heading = degrees(atan2(north[0], north[1])) % 360
    dec = np.rad2deg(np.arcsin(np.clip(rows @ pole, -1, 1)))
    # Reject inconsistent observations only when excluded even after allowing
    # any pole in the conservative cap. A residual flag is diagnostic.
    residual = np.abs(dec - np.median(dec))
    if oriented and np.any(np.abs(dec) > 23.5 + np.degrees(errors) + degrees(angle)):
        raise ValueError(
            "The inferred declination is outside the seasonal range. Check the measurements"
        )
    lat_error = degrees(angle) if oriented else None
    yaw_error = None
    interval = [-90.0, 90.0]
    if oriented:
        # The horizontal bearing has tangent x/(k*cos(lat)-y*sin(lat)).
        # For k replaced by a common lower bound the two linear-fractional
        # extrema occur at polygon vertices when all denominators are positive.
        if all(floor * horiz - y * pole[2] > 1e-8 for _, y in poly):
            yaw_error = degrees(
                max(atan2(abs(x), floor * horiz - y * pole[2]) for x, y in poly) + 1e-9
            )
        zs = [y * horiz + k * pole[2] for _, y in poly for k in (floor, 1.0)]
        interval = [
            degrees(asin(max(-1.0, min(zs) - 1e-9))),
            degrees(asin(min(1.0, max(zs) + 1e-9))),
        ]
        interval = [max(lat - lat_error, interval[0]), min(lat + lat_error, interval[1])]
    warning = []
    if not oriented:
        warning.append("The pole sign or angular extent is unresolved")
    if yaw_error is None or yaw_error > 5 or not oriented or lat_error > 5:
        warning.append(
            "Too uncertain for placement. Use a longer arc, a taller post or better leveling"
        )
    if residual.max() > declination_span_deg + 2 * degrees(errors.max()) + 0.001:
        warning.append("Large residual. Check every mark and the post")
    if abs(float(np.median(dec))) > 23.5:
        warning.append("Estimated declination exceeds the seasonal range")
    return dict(
        latitude_deg=lat,
        north_clockwise_from_top_deg=heading,
        estimated_declination_deg=float(np.median(dec)),
        max_declination_residual_deg=float(residual.max()),
        solar_minutes=((angles * 4 + 720) % 1440).tolist(),
        sweep_deg=span,
        condition=float(sv[0] / sv[1]),
        pole_angle_limit_deg=lat_error,
        north_error_limit_deg=yaw_error,
        latitude_interval_deg=interval,
        valid_orientation=bool(oriented),
        warnings=warning,
        assumptions=dict(
            height_mm=height_mm,
            mark_mm=mark_mm,
            height_error_mm=height_error_mm,
            ray_error_deg=ray_error_deg,
            declination_span_deg=declination_span_deg,
        ),
    )


def aim(site, when, x_mm, y_mm, height_mm=40.0, *, mark_mm=0.4, direction_error_deg=0.02):
    """Clockwise heading of true north on paper from one timestamped tip."""
    if not (
        isfinite(x_mm)
        and isfinite(y_mm)
        and 0 < height_mm <= 10000
        and 0 <= mark_mm < height_mm
        and 0 <= direction_error_deg <= 10
    ):
        raise ValueError("Check coordinates, height and error budgets")
    sun = solar(site, when)
    norm = hypot(x_mm, y_mm)
    elev = radians(sun.el)
    if sun.el < 10 or norm <= mark_mm or cos(elev) <= sin(radians(direction_error_deg)):
        raise ValueError(
            "Use a distinct shadow with the Sun well above the horizon and away from zenith"
        )
    observed = degrees(atan2(-x_mm, -y_mm))
    yaw = (observed - sun.az) % 360
    error = degrees(asin(mark_mm / norm) + asin(sin(radians(direction_error_deg)) / cos(elev)))
    expected = height_mm * cos(elev) / sin(elev)
    return dict(
        north_clockwise_from_top_deg=yaw,
        uncertainty_deg=error,
        expected_mm=expected,
        measured_mm=norm,
        length_difference_mm=norm - expected,
        sun_elevation_deg=sun.el,
        sun_azimuth_deg=sun.az,
    )


def shadow(vector, height_mm=40.0, north_deg=0.0):
    """Forward calculation on a board, used for templates and synthetic controls."""
    east, north, up = vector
    if up <= 0 or not (0 < height_mm <= 10000 and isfinite(north_deg)):
        raise ValueError("Check shadow height and solar elevation")
    a = radians(north_deg)
    return (
        -height_mm * np.array([east * cos(a) + north * sin(a), north * cos(a) - east * sin(a)]) / up
    )
