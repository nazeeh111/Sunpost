"""Optical information bounds for an ideal Poisson counter with specified gain.

Gain converts cd/m² of scene luminance to mean photoelectrons in one pixel
exposure. It includes collection area, solid angle, spectrum, and duration.
No particular camera or observer is assumed.
"""

from math import ceil, exp, log, log1p

import numpy as np
from scipy.special import gammainc, gammaincc, gammainccinv, gammaincinv


def capacity(low, high):
    """A divergence-radius and an entropy bound for one count, in bits."""
    if not (0 <= low <= high and np.isfinite(high)):
        raise ValueError("Expected ordered finite counts")
    if high == low:
        return 0.0
    if low:
        # Solve D(P_low || P_q) = D(P_high || P_q) for the reference mean q.
        r = (high - low) / high
        if r < 1.0e-6:
            # A simpler (and slightly looser) valid bound avoids cancellation.
            return (high - low) ** 2 / (4 * low * log(2.0))
        q = high * exp(-1.0 - low / (high - low) * log(low / high))
        radius = low * log(low / q) + q - low
    else:
        radius = high / exp(1.0)
    entropy = log1p(high) + high * log1p(1.0 / high)
    return max(0.0, min(radius, entropy) / log(2.0))


def errors(k, dark, bright):
    """The detector says white exactly when the integer count is >= k."""
    if k < 1 or int(k) != k or not 0 <= dark < bright or not np.isfinite(bright):
        raise ValueError("Positive integer threshold and ordered nonnegative means required")
    return float(gammainc(k, dark)), float(gammaincc(k, bright))


def single(dark, bright):
    """Best threshold for the two worst means with equal input priors."""
    if dark >= bright:
        raise ValueError("No brightness gap")
    k = 1 if dark == 0 else max(1, ceil((bright - dark) / log(bright / dark)))
    fp, fn = errors(k, dark, bright)
    return dict(threshold=k, false_white=fp, false_black=fn, equal_prior_error=0.5 * (fp + fn))


def required_gain(black, white, background, error, *, limit=65536):
    """Minimum gain for some integer threshold meeting both class budgets.

    For any k the admissible interval is explicit. Its left end increases
    with k. Return the first nonempty one. Independent exposures can select
    their own gain. This is not a common-exposure feasibility test.
    """
    if not (
        0 <= black < white
        and np.isfinite(white)
        and 0 <= background
        and np.isfinite(background)
        and 0 < error < 0.5
    ):
        raise ValueError("Expected a positive signal gap, finite dark current and 0<error<1/2")
    for start in range(1, limit + 1, 256):
        k = np.arange(start, min(start + 256, limit + 1))
        lo = np.maximum(0.0, (gammainccinv(k, error) - background) / white)
        upper = gammaincinv(k, error) - background
        good = np.flatnonzero(black * lo <= upper)
        if good.size:
            i = int(good[0])
            a = float(lo[i])
            left = a * black + background
            right = a * white + background
            fp, fn = errors(int(k[i]), left, right)
            if max(fp, fn) > error * (1 + 1e-7):
                raise ArithmeticError("Threshold failed forward check")
            return dict(
                threshold=int(k[i]),
                gain=a,
                black_mean=left,
                white_mean=right,
                false_white=fp,
                false_black=fn,
            )
    raise ValueError("No passing threshold within the specified count search")


def assess(d, gain, background=0.0, failure=0.05):
    if "duplex" not in d.stats:
        raise ValueError("Poisson worst-word study needs a paired plate")
    if not (
        0 < gain and 0 <= background and np.isfinite([gain, background]).all() and 0 < failure < 0.5
    ):
        raise ValueError("Use a positive gain, nonnegative dark count and 0<failure<1/2")
    proof = d.stats["duplex"]["bounds"]
    n = proof["source_bits"]
    tolerance = failure / n
    rows = []
    for key, value in enumerate([*range(len(d.H)), None]):
        sky = value is None
        row = proof["overcast" if sky else "nominal"]
        black = row["strongest_black_cd"] if sky else row["strongest_black_cd"][value]
        white = row["weakest_white_cd"] if sky else row["weakest_white_cd"][value]
        trial = single(gain * black + background, gain * white + background)
        req = required_gain(black, white, background, tolerance)
        rows.append(
            dict(
                source="overcast" if sky else f"event {key + 1}",
                black_cd=black,
                white_cd=white,
                at_supplied_gain=trial,
                per_exposure_requirement=req,
            )
        )
    # For a general storage bound, allow any binary or fractional film on this
    # fixed entrance sheet. Black and white sheet extremes bound every input.
    from .cloud import irradiance

    j, p = d.job, d.plate
    mu = p.mount.project(j.vectors)[1]
    bg, veil, power = j.light.factors(mu, p.fill)
    sunny = [
        capacity(gain * lo + background, gain * hi + background)
        for lo, hi in zip(bg, bg + veil + power)
    ]
    sky = d.stats["cloud"]
    incident = irradiance(d).reshape(j.size[1], p.cells, j.size[0], p.cells).mean((1, 3))
    scale = incident * sky["diffuse_lux"] * j.light.transmit / np.pi
    flat = j.light.reflect * sky["viewer_lux"] / np.pi
    cloudy = [
        capacity(
            gain * (flat + v * j.light.black) + background,
            gain * (flat + v * j.light.clear) + background,
        )
        for v in scale.ravel()
    ]
    total = sum(sunny) * int(np.prod(j.size)) + sum(cloudy)
    # Fano's inequality in its binary form. Any bit error probability <=
    # tolerance implies this bound on the number of independent source bits.
    hb = -(tolerance * log(tolerance) + (1 - tolerance) * log1p(-tolerance)) / log(2.0)
    return dict(
        gain_electrons_per_cd_m2=gain,
        dark_electrons=background,
        original_bits=n,
        desired_probability_any_error=failure,
        class_error=tolerance,
        information_upper_bits=total,
        independent_bit_upper=min(n * p.cells**2 // (len(d.H) + 1), total / (1 - hb)),
        largest_equal_prior_sunny_error=max(
            x["at_supplied_gain"]["equal_prior_error"] for x in rows[:-1]
        ),
        largest_required_sunny_gain=max(x["per_exposure_requirement"]["gain"] for x in rows[:-1]),
        overcast_required_gain=rows[-1]["per_exposure_requirement"]["gain"],
        sources=rows,
    )
