"""Annual angular addresses for two opposed latitude bands on a level solid.

Coordinates are micrometres as seen from below. X increases east, Y north.
A separator is 1000*x = offset_nm + slope_milli*abs(y).  The enclosures use
integer or rational arithmetic. Only diagnostics use floating point.
"""

from dataclasses import asdict, dataclass
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from itertools import product
from math import isqrt

import numpy as np

# Outward-rounded trigonometric enclosures. pi lies between these two decimals.
Q = 10**9
_PI = Fraction(314159265358979323846, 10**20)
_SEASON = 23500  # millidegrees, either sign


def _ceil(a, b):
    return -((-a) // b)


@lru_cache(maxsize=8192)
def _sin(mdeg):
    """Enclose sin(angle) in billionths. Input in [-90, 90] degrees."""
    if not -90000 <= mdeg <= 90000:
        raise ValueError("Angle outside the monotone sine interval")
    if mdeg < 0:
        lo, hi = _sin(-mdeg)
        return -hi, -lo
    if mdeg in (0, 90000):
        return (0, 0) if mdeg == 0 else (Q, Q)
    # At x <= pi/2 the alternating terms decrease. Sum through x^19,
    # then add x^21 for an upper bound. Add a unit for pi truncation.
    x = _PI * mdeg / 180000
    term = partial = x
    for k in range(2, 20, 2):
        term *= -x * x / (k * (k + 1))
        partial += term
    upper = partial - term * x * x / (20 * 21)
    return max(0, int(partial * Q)), min(Q, -((-upper * Q) // 1) + 1)


def _trig(lo, hi):
    sine = _sin(lo)[0], _sin(hi)[1]
    largest = max(abs(lo), abs(hi))
    smallest = 0 if lo <= 0 <= hi else min(abs(lo), abs(hi))
    return sine, (_sin(90000 - largest)[0], _sin(90000 - smallest)[1])


def _mul(a, b):
    vals = (a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1])
    return min(vals) // Q, _ceil(max(vals), Q)


def _partition(lo, hi, step):
    if lo == hi:
        yield lo, hi
    for p in range(lo, hi, step):
        yield p, min(p + step, hi)


@dataclass(frozen=True)
class Annual:
    """One construction. Tolerances are simultaneous hard bounds, not sigmas."""

    latitude_mdeg: tuple = (31500, 37500)
    minutes: tuple = (-120, -60, 0, 60, 120)
    hold_minutes: int = 5
    thickness_um: int = 10000
    thickness_error_um: int = 80
    index_ppm: tuple = (1480000, 1505000)
    cone_mdeg: int = 720
    shift_um: int = 45
    source_edge_um: int = 12
    code_edge_um: int = 12
    reserve_um: int = 10
    min_feature_um: int = 180
    isolated: bool = True

    def __post_init__(self):
        for name in ("latitude_mdeg", "minutes", "index_ppm"):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        lo, hi = self.latitude_mdeg
        n, m = self.index_ppm
        scalars = [v for k, v in vars(self).items() if k != "isolated" and not isinstance(v, tuple)]
        if (
            any(type(v) is not int for v in [*scalars, lo, hi, n, m, *self.minutes])
            or type(self.isolated) is not bool
        ):
            raise ValueError("Use integers in the indicated units and a Boolean isolation flag")
        if not (0 <= lo <= hi <= 65000 and hi - lo <= 25000):
            raise ValueError("Choose an absolute latitude interval of at most 25 degrees")
        if not (1 <= len(self.minutes) <= 17 and 0 <= self.hold_minutes <= 30):
            raise ValueError("Use 1 to 17 times and hold half-widths of 0 to 30 minutes")
        if max(map(abs, self.minutes)) + self.hold_minutes > 300 or any(
            y - x <= 2 * self.hold_minutes for x, y in zip(self.minutes, self.minutes[1:])
        ):
            raise ValueError("Use increasing, disjoint windows within 5 solar hours of noon")
        if not (1000000 <= n <= m <= 2200000 and (not self.isolated or n >= 1150000)):
            raise ValueError("Check refractive indices. All-sky isolation requires n at least 1.15")
        if not (
            2000 <= self.thickness_um <= 50000
            and 0 <= self.thickness_error_um <= self.thickness_um // 10
        ):
            raise ValueError("Use 2–50 mm stock with thickness error up to ten percent")
        if not (
            300 <= self.cone_mdeg <= 5000
            and 40 <= self.min_feature_um <= 10000
            and 0 <= min(self.shift_um, self.source_edge_um, self.code_edge_um, self.reserve_um)
            and self.allowance <= self.thickness_um // 2
            and 2 * max(self.source_edge_um, self.code_edge_um) < self.min_feature_um
        ):
            raise ValueError("Check angular, printing and registration allowances")

    @property
    def allowance(self):
        return self.shift_um + self.source_edge_um + self.code_edge_um + self.reserve_um

    @property
    def radius(self):
        # |s - s0| <= angular separation in radians. Use the upper pi bound.
        x = (self.cone_mdeg * Q) * (_PI + Fraction(1, 10**20)) / 180000
        return _ceil(x.numerator, x.denominator)


def _project(v, low_k, high_k, cfg):
    """Outward interval for z*v/k, in micrometres."""
    z, dz = cfg.thickness_um, cfg.thickness_error_um
    lower, u = v
    return (
        lower * (z + dz) // low_k if lower < 0 else lower * (z - dz) // high_k,
        _ceil(u * (z - dz), high_k) if u < 0 else _ceil(u * (z + dz), low_k),
    )


def _ray_boxes(cfg, step):
    """Bounds for all rays in the northern band. Reflect y and declination for south."""
    e = cfg.radius
    n0, n1 = (v * 1000 for v in cfg.index_ppm)
    z0 = n0 * n0 - Q * Q
    z1 = n1 * n1 - Q * Q

    def grid(lo, hi):
        return [_trig(a, b) for a, b in _partition(lo, hi, step)]

    lat = grid(*cfg.latitude_mdeg)
    season = grid(-_SEASON, _SEASON)
    for index, t in enumerate(cfg.minutes):
        hour = grid((t - cfg.hold_minutes) * 250, (t + cfg.hold_minutes) * 250)
        for (sp, cp), (sd, cd), (sh, ch) in product(lat, season, hour):
            ux = _mul(cd, sh)
            meridian = _mul(cd, ch)
            one, two = _mul(sp, meridian), _mul(cp, sd)
            uy = (one[0] - two[1], one[1] - two[0])
            a, b = _mul(cp, meridian), _mul(sp, sd)
            lower = a[0] + b[0] - e
            upper = min(Q, a[1] + b[1] + e)
            # Enforce the same 20-degree floor as the channel theorem.
            if lower < _sin(20000)[1]:
                raise ValueError(
                    "A window reaches low Sun. Narrow the latitude band or shorten the day"
                )
            k0 = isqrt(z0 + lower * lower)
            k1 = isqrt(z1 + upper * upper) + 1
            x = _project((ux[0] - e, ux[1] + e), k0, k1, cfg)
            y = _project((uy[0] - e, uy[1] + e), k0, k1, cfg)
            yield index, *x, *y, lower


@lru_cache(maxsize=6)
def boxes(cfg, step=1000):
    """Closed boxes in the order slot, x0, x1, y0, y1, min incidence cosine."""
    if type(step) is not int or not 250 <= step <= 5000:
        raise ValueError("Use subdivisions of 250 to 5000 millidegrees")
    count = _ceil(_SEASON * 2, step) * max(
        1, _ceil(cfg.latitude_mdeg[1] - cfg.latitude_mdeg[0], step)
    )
    count *= len(cfg.minutes) * max(1, _ceil(cfg.hold_minutes * 500, step))
    if count > 750000:
        raise ValueError("Too many interval boxes. Increase the angular step or narrow the design")
    result = np.array(list(_ray_boxes(cfg, step)), dtype=np.int64)
    result.setflags(write=False)
    return result


@dataclass(frozen=True)
class Cell:
    # Front opening half widths and rear code rectangle half widths.
    half_um: tuple
    extent_um: tuple
    pitch_um: tuple
    cuts: tuple  # offset in nm and slope in 1/1000

    @property
    def fill(self):
        a, b = self.half_um
        w, h = self.pitch_um
        return 4 * a * b / (w * h)

    def boundaries(self):
        x = self.extent_um[0] * 1000
        return ((-x, 0), *self.cuts, (x, 0))

    def trapezoids(self):
        """Vertices in integer nanometres, slot order then y reflection."""
        h = self.extent_um[1]
        out = []
        bounds = self.boundaries()
        for sign in (1, -1):
            for (a, s), (b, t) in zip(bounds, bounds[1:]):
                out.append(
                    ((a, 0), (b, 0), (b + t * h, sign * h * 1000), (a + s * h, sign * h * 1000))
                )
        return tuple(out)


def _support(rows, slopes, upper):
    """Exact support of all outer boxes, along x-s*y, in nm."""
    x = rows[:, 2 if upper else 1] * 1000
    values = []
    for table in np.array_split(slopes, max(1, len(slopes) // 48)):
        s = table[:, None]
        y = np.where((s >= 0) == upper, rows[:, 3], rows[:, 4])
        r = x - s * y
        values.extend((r.max(1) if upper else r.min(1)).tolist())
    return np.array(values, dtype=np.int64)


def _sky_reach(cfg):
    # Absolute lateral displacement at the horizon, independent of azimuth.
    n = cfg.index_ppm[0]
    if n <= 1000000:
        return None
    return _ceil((cfg.thickness_um + cfg.thickness_error_um) * 1000000, isqrt(n * n - 10**12))


def _pitch(cfg, extent, radius):
    sky = _sky_reach(cfg) if cfg.isolated else 0
    raw = max(2 * extent + cfg.min_feature_um, sky + radius + extent + 1)
    return _ceil(raw, 20) * 20


def optimize(cfg, *, step=1000, parallel=False):
    """Maximize open fraction in a discrete family. Recheck every boundary.

    For each pupil height use the best available per-boundary clearance.
    Slopes outside the bank, different divider objectives and nonrectangular
    openings could do better.
    """
    R = boxes(cfg, step)
    slots = [R[R[:, 0] == i] for i in range(len(cfg.minutes))]
    angles = np.array([0]) if parallel else np.arange(-600, 601, 3, dtype=np.int64)
    banks = []
    for L, U in zip(slots, slots[1:]):
        lo = _support(L, angles, True)
        hi = _support(U, angles, False)
        banks.append((lo, hi))
    xmin = int(R[:, 1].min())
    xmax = int(R[:, 2].max())
    y0 = int(R[:, 3].min())
    y1 = int(R[:, 4].max())
    cost = cfg.allowance
    smallest = _ceil(cfg.min_feature_um, 20) * 10
    if y0 < cost + smallest + 1:
        raise ValueError(
            "North and south share a ray or lack a printable gap. Move farther from the tropics, reduce the span, or improve alignment"
        )
    # Keep openings bounded even for a single static message.
    half_limit = cfg.thickness_um // 2
    best = None
    tried = 0
    for b in range(smallest, min(y0 - cost, half_limit + 1), 10):
        by = b + cost
        ax = half_limit + cost
        cuts = []
        for lo, hi in banks:
            slack = hi - lo - 2 * by * abs(angles)
            j = int(slack.argmax())
            ax = min(ax, (int(slack[j]) - 2) // 2000)
            cuts.append((int((lo[j] + hi[j]) // 2), int(angles[j])))
        a = (ax - cost) // 10 * 10
        if a < smallest:
            continue
        ax = a + cost
        X = max(abs(xmin), abs(xmax)) + ax + 1
        Y = y1 + by + 1
        W, H = _pitch(cfg, X, ax), _pitch(cfg, Y, by)
        cell = Cell((a, b), (X, Y), (W, H), tuple(cuts))
        if _narrowest(cell) < 1000 * cfg.min_feature_um:
            continue
        tried += 1
        key = (Fraction(a * b, W * H), min(a, b))
        if best is None or key > best[0]:
            best = key, cell
    if best is None:
        raise ValueError(
            "No printable set of dividers. Increase time spacing, reduce hold or use thicker measured stock"
        )
    cell = best[1]
    report = certificate(cfg, cell, step=step)
    report.update(heights_feasible=tried, slope_bank_size=len(angles))
    return cell, report


def _narrowest(cell):
    return min(min(p[1][0] - p[0][0], p[2][0] - p[3][0]) for p in cell.trapezoids())


def inequalities(cfg, cell, R):
    """Signed margins in nanometres for four half-planes per uncertain footprint."""
    ax, by = [a + cfg.allowance for a in cell.half_um]
    boundaries = np.array(cell.boundaries(), dtype=np.int64)
    rows = R[:, 0]
    a, s = boundaries[rows].T
    b, t = boundaries[rows + 1].T
    lo = R[:, 3] - by
    hi = R[:, 4] + by
    return np.column_stack(
        (
            1000 * (R[:, 1] - ax) - a - np.maximum(s * lo, s * hi),
            b + np.minimum(t * lo, t * hi) - 1000 * (R[:, 2] + ax),
            1000 * lo,
            1000 * (cell.extent_um[1] - hi),
        )
    )


def certificate(cfg, cell, *, step=1000):
    """Recompute containment with strict positive slack in each half-plane."""
    if len(cell.cuts) != len(cfg.minutes) - 1:
        raise ValueError("Missing or extra cut")
    seq = (*cell.half_um, *cell.extent_um, *cell.pitch_um)
    if len(seq) != 6 or any(type(a) is not int or not 0 < a < 2000000 for a in seq):
        raise ValueError("Invalid cell dimensions")
    if any(type(a) is not int or abs(a) > 2_000_000_000 for row in cell.cuts for a in row):
        raise ValueError("Invalid line parameter")
    if min(2000 * min(cell.half_um), _narrowest(cell)) < 1000 * cfg.min_feature_um:
        raise ValueError("An opening is narrower than the process limit")
    reach = _sky_reach(cfg)
    isolation = []
    for p, m, h in zip(cell.pitch_um, cell.extent_um, cell.half_um):
        if p - 2 * m < cfg.min_feature_um:
            raise ValueError("A code window crosses the pitch boundary")
        if reach is not None:
            isolation.append(p - m - reach - h - cfg.allowance)
    if cfg.isolated and (not isolation or min(isolation) <= 0):
        raise ValueError("Another pupil could illuminate this code")
    R = boxes(cfg, step)
    margin = inequalities(cfg, cell, R)
    if int(margin.min()) <= 0:
        raise ValueError("A ray box crosses an assigned boundary")
    return dict(
        interval_mdeg=step,
        north_boxes=len(R),
        reflected_boxes=len(R),
        min_cos_ppb=int(R[:, 5].min()),
        minimum_required_elevation_deg=20,
        limits_um=[[int(R[:, i].min()), int(R[:, i + 1].max())] for i in (1, 3)],
        minimum_excess_nm=margin.min(0).tolist(),
        nearest_foreign_ray_margin_um=isolation if reach is not None else None,
        isolated=bool(isolation and min(isolation) > 0),
        boxes_sha256=sha256(R.astype("<i8").tobytes()).hexdigest(),
        geometry=asdict(cell),
        open_fraction=cell.fill,
    )


def _uproot(x, scale=Q):
    """Integer ceiling of scale*sqrt(x) for a nonnegative Fraction."""
    n = scale * scale * x.numerator
    r = isqrt(n // x.denominator)
    return r + int(r * r * x.denominator < n)


def _log_upper(x):
    """Positive log bound from a range reduction and the atanh series."""
    if x <= 1:
        return Fraction(0)
    k = max(0, x.numerator.bit_length() - x.denominator.bit_length())
    if x < 2**k:
        k -= 1
    # u in [0,1/3), so use a geometric majorant after the seventh power.
    u = (x - 2**k) / (x + 2**k)
    return k * Fraction(693148, 10**6) + 2 * (
        u + u**3 / 3 + u**5 / 5 + u**7 / 7 + u**9 / (9 * (1 - u * u))
    )


def spill_bound(cfg, cell, *, step=1000, wavelength_nm=(430, 700)):
    """Per-axis Fresnel tail bounds in ppb. See docs/meridian-theory.md.

    Use only for the documented regular array, incoherent between holes,
    quadratic oblique phase and contact-screen measurement. A full support
    rectangle for every possible direct ray is checked before use.
    """
    info = certificate(cfg, cell, step=step)
    return _slit_bound(cfg, cell.half_um, info, wavelength_nm, 2 * len(cfg.minutes))


def _slit_bound(cfg, half_um, info, wavelength_nm, count, *, shear_max=None):
    """Shared optical budget for a rectangular pupil with complete geometric support."""
    l0, l1 = wavelength_nm
    if not (type(l0) is type(l1) is int and 100 <= l0 <= l1 <= 3000):
        raise ValueError("Supply ordered wavelengths in nanometres")
    z = cfg.thickness_um
    dz = cfg.thickness_error_um
    low = z - dz
    n0, n1 = cfg.index_ppm
    k = isqrt((n0 * 1000) ** 2 - Q**2 + info["min_cos_ppb"] ** 2)
    # All dimensional quantities in micrometres. K has units of µm².
    K = Fraction(l1 * (z + dz) * Q, 1000 * k)
    K_low = Fraction(l0 * low * 1000, n1)
    slopes = [Fraction(max(abs(a), abs(b)), low) for a, b in info["limits_um"]]
    widths = [2 * (a - cfg.source_edge_um) for a in half_um]
    wide = [2 * (a + cfg.source_edge_um) for a in half_um]
    cross = slopes[0] * slopes[1] if shear_max is None else shear_max
    shear = K * cross / (widths[0] * widths[1])
    logs = []
    for r, a, b in zip(slopes, widths, wide):
        D = K * (1 + r * r) / (a * a)
        small = K_low / (b * b)
        # Decimal majorants for 1/(pi sqrt(2)), 1/pi², 5/pi³ and pi.
        main = Fraction(225080, 10**6) * Fraction(_uproot(D), Q)
        main += Fraction(101322, 10**6) * D + Fraction(161260, 10**6) * D * D
        extra = (
            Fraction(101322, 10**6) * shear * (1 + 2 * _log_upper(Fraction(31416, 10000) / small))
        )

        def upper(v):
            return _ceil(v.numerator * Q, v.denominator)

        logs.append(dict(fresnel_ppb=upper(main), obliquity_ppb=upper(extra), D_upper_ppb=upper(D)))
    error = min(Q, sum(i["fresnel_ppb"] + i["obliquity_ppb"] for i in logs))
    return dict(
        wavelength_nm=list(wavelength_nm),
        axis=logs,
        miss_ppb=error,
        minimum_hit_ppb=Q - error,
        arbitrary_binary_frames=count,
    )
