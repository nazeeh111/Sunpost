"""Visible contrast across a convex mixture of two specified illumination fields."""

import numpy as np

from .studio import operator


def margins(direct, cloud, fraction):
    """Worst white and black at each scheduled exposure over every input word.

    When a coefficient is negative it contributes to a lower, not upper,
    envelope. The requested bit is then fixed. All other bits remain free.
    """
    if not np.isfinite(fraction) or not 0 <= fraction <= 1:
        raise ValueError("Sun weight must be between zero and one")
    n = len(direct)
    if direct.shape != (n, n + 2) or cloud.ndim != 2 or cloud.shape[1] != n + 2:
        raise ValueError("Invalid exposure operators")
    # Each row encodes one event, each optical output pixel uses a different
    # diffuse field. Keep one exposure in memory regardless of image size.
    sky = (1 - fraction) * cloud
    values = np.empty((n, 2, 2))
    for i, row in enumerate(direct):
        mix = sky + fraction * row
        lo = mix[:, -1] + np.minimum(mix[:, :-1], 0.0).sum(1)
        hi = mix[:, -1] + np.maximum(mix[:, :-1], 0.0).sum(1)
        for j, col in enumerate([i + 1, 0]):
            term = np.maximum(mix[:, col], 0.0)
            values[i, j, 0] = min(lo + term)
            values[i, j, 1] = max(hi - term)
    return values


def limits(direct, cloud, required, steps=20):
    """Endpoints of the contrast intervals adjoining complete sun and overcast."""
    if type(steps) is not int or steps < 1:
        raise ValueError("Use a positive number of subdivisions")
    if not np.isfinite(required).all() or len(required) != 2 or min(required) < 1:
        raise ValueError("Two finite ratios of at least one are required")
    cache = {}

    def calculate(x):
        if x not in cache:
            v = margins(direct, cloud, x)
            if np.min(v[:, :, 1]) <= 0:
                raise ValueError("Positive black readings are required")
            cache[x] = (v[:, :, 0] / v[:, :, 1]).min(0)
        return cache[x]

    def endpoint(channel, good, bad):
        target = required[channel]
        if calculate(good)[channel] < target:
            return None
        if calculate(bad)[channel] >= target:
            return bad
        # The inequality white >= target * black is a superlevel of a
        # concave function of x, hence the feasible part is an interval.
        for _ in range(22):
            mid = 0.5 * (good + bad)
            if calculate(mid)[channel] >= target:
                good = mid
            else:
                bad = mid
        return good

    light = endpoint(0, 1.0, 0.0)
    shade = endpoint(1, 0.0, 1.0)
    rows = []
    for x in np.linspace(0.0, 1.0, steps + 1):
        a, b = calculate(x)
        rows.append(dict(sun_weight=float(x), sun_ratio=a, sky_ratio=b))
    return dict(
        minimum_sun_weight=light,
        maximum_cloud_mode_sun_weight=shade,
        required_sun_ratio=required[0],
        required_sky_ratio=required[1],
        samples=rows,
    )


def study(d, sun_ratio=None, sky_ratio=None, steps=20):
    if not "duplex" in d.stats:
        raise ValueError("Use a paired design")
    direct, cloud, _ = operator(d)
    a = d.job.light
    b = d.stats["cloud"]
    target = [
        d.job.search.contrast if sun_ratio is None else sun_ratio,
        d.stats["duplex"]["minimum"] if sky_ratio is None else sky_ratio,
    ]
    fields = dict(
        order=["direct_normal_lux", "diffuse_front_lux", "viewer_lux"],
        sun=[a.direct_lux, a.diffuse_lux, a.viewer_lux],
        cloud=[0, b["diffuse_lux"], b["viewer_lux"]],
    )
    return dict(
        presets=fields,
        quality=limits(direct, cloud, target, steps),
        separation=limits(direct, cloud, [1.0, 1.0], 1),
    )
