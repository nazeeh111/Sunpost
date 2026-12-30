"""Closed ray bounds and a finite manufacturing catalogue for the planner.

Units are 1/20 degree, micrometres and parts per million. The same bounded
integer products are exact in JavaScript. No trig or root decisions depend
on binary floating point. See docs/planning.md for the contracted model.
"""

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import isqrt

from .meridian import Annual, _ceil, _partition, _sin, _sky_reach, _slit_bound

UNIT = 10**6
DEG = 20
TILE = 200
FLOOR = 342021  # strictly above sin(20 degrees)
CONE = 12567  # upper bound for 0.72 degrees in radians
ALLOW = Annual().allowance
ZERR = 80
INDEX = (1480000, 1505000)

# Direct normal lux, incident diffuse lux, viewer-side lux, contrast.
LIGHTS = {
    "hood": (85000, 2000, 1, 3),
    "booth": (85000, 6000, 5, 3),
    "outdoor": (85000, 9000, 200, 3),
    "optics": None,
}

# Lower width limits come from the Fresnel guard. Larger pupils trade
# address density for brightness. Each is a real mask option, in µm.
STOCK = {
    6000: (250, 340, 440, 560, 760),
    8000: (290, 360, 480, 640, 820),
    10000: (320, 400, 500, 650, 820, 1050),
    12000: (350, 440, 600, 800, 1000),
    16000: (400, 480, 650, 900, 1200),
}


@lru_cache(maxsize=None)
def sine(t):
    # Reflect any signed hour into the monotone branch of sine.
    t = (t + 1800) % 7200 - 1800
    if t > 1800:
        t = 3600 - t
    a, b = _sin(50 * t)
    return a // 1000, _ceil(b, 1000)


@lru_cache(maxsize=8192)
def trig(lo, hi):
    def bounds(a, b):
        # Test both extrema even for a local clock window crossing midnight.
        lower = -UNIT if a + (-1800 - a) % 7200 <= b else min(sine(a)[0], sine(b)[0])
        upper = UNIT if a + (1800 - a) % 7200 <= b else max(sine(a)[1], sine(b)[1])
        return lower, upper

    return bounds(lo, hi), bounds(lo + 1800, hi + 1800)


def _mul(a, b):
    v = a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1]
    return min(v) // UNIT, _ceil(max(v), UNIT)


def _ratio(a, b, k, high_k):
    return a * UNIT // (k if a < 0 else high_k), _ceil(b * UNIT, high_k if b < 0 else k)


@lru_cache(maxsize=256)
def _grid(lo, hi):
    return tuple(trig(a, b) for a, b in _partition(lo, hi, DEG))


@dataclass(frozen=True)
class Rays:
    cosine: int
    boxes: tuple


@lru_cache(maxsize=2048)
def rays(latitude, dec, hour, aligned=False):
    """All refraction slopes in a latitude × season × hour box, plus aim cone."""
    bound = UNIT
    result = []
    slices = _grid(*dec)
    if aligned:
        # A fixed partition makes seasonal expansion monotone. Split at
        # each degree boundary without shrinking any previously used cell.
        ends = [dec[0], *range((dec[0] // DEG + 1) * DEG, dec[1], DEG), dec[1]]
        slices = tuple(trig(a, b) for a, b in zip(ends, ends[1:]))
    for sp, cp in _grid(*latitude):
        for sd, cd in slices:
            for sh, ch in _grid(*hour):
                x = _mul(cd, sh)
                r = _mul(cd, ch)
                a, b = _mul(cp, r), _mul(sp, sd)
                low = a[0] + b[0] - CONE
                high = min(UNIT, a[1] + b[1] + CONE)
                if low < FLOOR:
                    return Rays(low, ())
                bound = min(bound, low)
                s, t = _mul(sp, r), _mul(cp, sd)
                k = isqrt(INDEX[0] ** 2 - UNIT**2 + low**2)
                high_k = isqrt(INDEX[1] ** 2 - UNIT**2 + high**2) + 1
                u = _ratio(x[0] - CONE, x[1] + CONE, k, high_k)
                v = _ratio(s[0] - t[1] - CONE, s[1] - t[0] + CONE, k, high_k)
                result.append((*u, *v))
    return Rays(bound, tuple(result))


def _viewer_margin(profile, light, mu):
    """Lower bound for bright / contrast - dark times pi, scaled to one cell.

    OD at least 4.2, clear .88, diffuser .48/.30. mu is in millionths.
    A negative result means the sufficient budget has not been met.
    """
    D, S, V, R = light
    b = Fraction(64, UNIT)
    c = Fraction(88, 100)
    f = Fraction(4 * (profile.half - 12) * (profile.hy - 12), profile.pitch**2)
    e = Fraction(profile.miss, 10**9)
    k = isqrt(INDEX[1] ** 2 - UNIT**2 + mu**2) + 1
    entrance = 1 - Fraction(k - mu, k + mu) ** 2
    leak = b * c / f
    dark = leak + c * (b + c * e)
    bright = (c - b) ** 2 * (1 - e)
    sky = leak + c**2
    beam = D * Fraction(mu, UNIT) * entrance
    return Fraction(48, 100) * f * (beam * (bright / R - dark) - sky * S) - Fraction(30 * V, 100)


@dataclass(frozen=True)
class Profile:
    z: int
    half: int
    pitch: int
    miss: int
    isolation: int
    priority: int
    hy: int
    pad: int = 0
    phase: int = 0
    floor: int = FLOOR
    origin: tuple = (0, 0)

    def size_um(self, size):
        return [(v + 2 * self.pad) * self.pitch + 20000 for v in size]

    @property
    def side(self):
        return self.pitch // TILE

    def threshold(self, light):
        if light is None:
            return self.floor
        return max(self.floor, _threshold(self, light))

    def headroom(self, light, mu):
        if light is None:
            return None
        return float(_viewer_margin(self, light, mu) / Fraction(3, 10))


@lru_cache(maxsize=4096)
def _threshold(p, light):
    D, S, V, R = light
    if not all(type(a) is int and 0 <= a <= 300000 for a in (D, S, V, R)) or not (2 <= R <= 1000):
        raise ValueError(
            "Use integer direct, diffuse and viewer lux from 0 to 300000 and contrast 2 to 1000"
        )
    if D <= 0 or _viewer_margin(p, light, UNIT) < 0:
        return UNIT + 1
    lo, hi = FLOOR - 1, UNIT
    while hi - lo > 1:
        mid = (hi + lo) // 2
        if _viewer_margin(p, light, mid) >= 0:
            hi = mid
        else:
            lo = mid
    return hi


def optics(z, half, hy=None, floor=FLOOR):
    cfg = Annual(thickness_um=z)
    # qx² + qy² <= (1 - mu²)/(n² - 1 + mu²). Hence |qx qy| <= r² / 2.
    r2 = Fraction(UNIT**2 - floor**2, INDEX[0] ** 2 - UNIT**2 + floor**2)
    lo = z - ZERR
    extent = isqrt(r2.numerator * lo * lo // r2.denominator) + 1
    info = dict(min_cos_ppb=floor * 1000, limits_um=([0, extent], [0, extent]))
    return _slit_bound(
        cfg, (half, half if hy is None else hy), info, (430, 700), None, shear_max=r2 / 2
    )


@lru_cache(maxsize=1)
def catalogue():
    out = []
    for z, widths in STOCK.items():
        cfg = Annual(thickness_um=z)
        for a in widths:
            spill = optics(z, a)["miss_ppb"]
            if spill > 100000000:
                raise ArithmeticError("Catalogue pupil outside the direct power limit")
            edge = _sky_reach(cfg) + a + ALLOW
            # A full dark tile beyond the worst direct or grazing geometric footprint.
            pitch = 2 * TILE * (_ceil(edge + 1, TILE) + 1)
            score = Fraction((a - 12) ** 2 * (10**9 - spill), pitch**2)
            out.append((score, pitch, z, a, spill, pitch // 2 - edge))
    out.sort(key=lambda r: (-r[0], r[1], r[2], r[3]))
    return tuple(
        Profile(z, a, p, spill, guard, i, a) for i, (_, p, z, a, spill, guard) in enumerate(out)
    )


def _foot(a, b, z, r):
    return (
        a * (z + ZERR if a < 0 else z - ZERR) // UNIT - r,
        _ceil(b * (z - ZERR if b < 0 else z + ZERR), UNIT) + r,
    )


def footprints(p, bundle):
    """Expanded geometric rectangles in µm. Includes a 10 µm extra reserve."""
    z, r = p.z, p.half + ALLOW
    result = []
    for a, b, c, d in bundle.boxes:
        top, bottom = _foot(c, d, z, p.hy + ALLOW)
        left, right = _foot(a, b, z, r)
        sx, sy = p.origin
        result.append((left - sx, right - sx, top + p.phase - sy, bottom + p.phase - sy))
    return tuple(result)


def coverage(p, bundle):
    """Rasterize closed rectangles. The hull on each scan line is intentional."""
    n = p.side
    if p.pad:
        return union(p, bundle, spans=True)
    left = [n] * n
    right = [-1] * n
    rows = []
    for a, b, c, d in footprints(p, bundle):
        # Include the opposite tile at an exact boundary as well.
        x0, x1 = n // 2 + (a - 1) // TILE, n // 2 + b // TILE
        y0, y1 = n // 2 + (c - 1) // TILE, n // 2 + d // TILE
        if min(x0, y0) < 1 or max(x1, y1) > n - 2:
            raise ArithmeticError("Expanded footprint leaves the reserved print area")
        for i in range(y0, y1 + 1):
            if x0 < left[i]:
                left[i] = x0
            if x1 > right[i]:
                right[i] = x1
    mask = 0
    for y, (a, b) in enumerate(zip(left, right)):
        if a <= b:
            rows.append((y, a, b + 1))
            mask |= ((1 << (b - a + 1)) - 1) << (y * n + a)
    return mask, tuple(rows)


# Repeating apertures. Each row gives depth, x/y half widths, pitch and
# the minimum cosine used to prove the oblique diffraction allowance.
# A small vertical translation lets the compiler move a seam away from a
# critical image without changing the stock or the requested time.
PERIODS = (
    (6000, 340, 340, 5200, FLOOR),
    (8000, 360, 360, 6000, FLOOR),
    (10000, 400, 400, 7200, FLOOR),
    (12000, 440, 440, 8400, FLOOR),
    (16000, 480, 480, 9600, FLOOR),
    (25000, 750, 210, 8800, 900000),
    (25000, 750, 210, 11600, 900000),
    (30000, 1000, 220, 10800, 900000),
    (30000, 1000, 220, 13600, 900000),
    (35000, 1000, 240, 12000, 900000),
    (35000, 1000, 240, 15600, 900000),
    (40000, 1000, 260, 12800, 900000),
    (40000, 1300, 250, 17600, 900000),
    (45000, 1300, 260, 14800, 900000),
    (45000, 1300, 260, 19600, 900000),
    (50000, 1300, 280, 16000, 900000),
    (50000, 1300, 280, 22000, 900000),
    (25000, 500, 230, 13600, 900000),
    (30000, 650, 240, 14800, 900000),
    (35000, 800, 250, 13600, 900000),
    (40000, 650, 290, 12400, 900000),
)


@lru_cache(maxsize=1)
def periodic():
    out = []
    for z, a, b, p, floor in PERIODS:
        spill = optics(z, a, b, floor)["miss_ppb"]
        if spill > 10**8:
            raise ArithmeticError(f"Periodic optical budget exceeded at {z}, {a}, {b}")
        score = Fraction((a - 12) * (b - 12) * (10**9 - spill), p * p)
        reach = _sky_reach(Annual(thickness_um=z))
        for dy in (0,) if floor == FLOOR else (0, -50, 50, -100):
            edge = reach + max(a, b + abs(dy)) + ALLOW
            pad = _ceil(edge + TILE + 1 - p // 2, p)
            remaining = (pad * p + p // 2) - edge
            out.append((score, p, z, a, spill, remaining, b, pad, dy, floor))
    out.sort(key=lambda r: (-r[0], r[1], r[2]))
    return tuple(
        Profile(z, a, p, spill, g, i + len(catalogue()), b, k, dy, m)
        for i, (_, p, z, a, spill, g, b, k, dy, m) in enumerate(out)
    )


def profiles(family):
    return periodic() if family == "periodic" else catalogue()


def _wrap(a, b, n):
    """Inclusive interval modulo n, split into one or two half-open ranges."""
    length = min(n, b - a + 1)
    start = a % n
    stop = start + length
    if stop > n:
        return ((start, n), (0, stop - n))
    return ((start, stop),)


def pieces(p, box):
    """Closed expanded footprint -> finite pupil translates on the tile lattice."""
    n = p.side
    a, b, c, d = box
    left = n // 2 + (a - 1) // TILE
    right = n // 2 + b // TILE
    top = n // 2 + (c - 1) // TILE
    bottom = n // 2 + d // TILE
    if min(left, top) < -p.pad * n or max(right, bottom) >= (p.pad + 1) * n:
        raise ValueError("A ray exceeds the printed entrance apron")
    for x0, x1 in _wrap(left, right, n):
        for y0, y1 in _wrap(top, bottom, n):
            yield x0, x1, y0, y1


def union(p, bundle, *, spans=False):
    """Exact union of tile boxes, with no gap filling across a period seam."""
    n = p.side
    bars = [0] * n
    for box in footprints(p, bundle):
        for a, b, c, d in pieces(p, box):
            strip = ((1 << (b - a)) - 1) << a
            for k in range(c, d):
                bars[k] |= strip
    result = 0
    for x in reversed(bars):
        result = (result << n) | x
    if not spans:
        return result
    rows = []
    for k, m in enumerate(bars):
        while m:
            a = (m & -m).bit_length() - 1
            v = m >> a
            b = a + ((v + 1) & -(v + 1)).bit_length() - 1
            rows.append((k, a, b))
            m ^= ((1 << (b - a)) - 1) << a
    return result, tuple(rows)


@lru_cache(maxsize=256)
def _seams(p):
    n = p.side
    row = (1 << n) - 1
    col = ((1 << (n * n)) - 1) // row
    lines = []
    for k in range(-n // 2, n // 2 + 1):
        if abs(k) * TILE + TILE >= p.isolation:
            continue
        two = (1 << (k % n)) | (1 << ((k - 1) % n))
        horizontal = (row << ((k % n) * n)) | (row << (((k - 1) % n) * n))
        lines.append((k, col * two, horizontal))
    return sorted(lines, key=lambda t: (abs(t[0]), t[0]))


def readout(p, union_mask):
    """Choose pixel boundaries flanked by one unused tile on each side."""
    if not p.pad:
        return (0, 0)
    lines = _seams(p)
    x = next((v for v, col, _ in lines if not union_mask & col), None)
    y = next((v for v, _, row in lines if not union_mask & row), None)
    return None if x is None or y is None else (x, y)


def translate(p, mask, offset):
    """Change the active pixel origin, retaining physical angular addresses."""
    if offset == (0, 0):
        return mask
    n = p.side
    a, b = offset[0] % n, offset[1] % n
    row = (1 << n) - 1
    out = 0
    for y in range(n):
        stripe = (mask >> (y * n)) & row
        moved = ((stripe >> a) | (stripe << (n - a))) & row
        out |= moved << (((y - b) % n) * n)
    return out
