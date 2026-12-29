"""Periodic pupil array. Lengths in millimetres, angles in degrees.

The finite-distance square pupil OTF is evaluated analytically. We integrate
over the extended source, spectral mixture and address squares before sampling.
See docs/optics.md for normalization, approximations and validation limits.
"""

from dataclasses import dataclass
from functools import lru_cache
from math import isfinite, pi, radians

import numpy as np
from scipy.special import j1

from .solar import Mount

# Approximate photopic mixture for design, not a measured spectrum.
SPECTRUM = ((0.00046, 0.08), (0.00055, 0.67), (0.00062, 0.25))


@dataclass(frozen=True)
class Plate:
    pitch: float
    cells: int
    gap: float
    aperture: float
    mount: Mount
    offset: tuple = (0.0, 0.0)  # front pupil displacement from rear pixel centre

    def __post_init__(self):
        if type(self.cells) is not int or not 4 <= self.cells <= 160:
            raise ValueError("cells must be an integer between 4 and 160 per axis")
        if not (
            0.2 <= self.pitch <= 50
            and 0.5 <= self.gap <= 250
            and 0.02 <= self.aperture < self.pitch
        ):
            raise ValueError("Invalid pitch, air gap or square opening (mm)")
        if len(self.offset) != 2 or not all(abs(x) <= self.pitch / 2 for x in self.offset):
            raise ValueError("Pupil offset must be within half a pitch")

    @property
    def feature(self):
        return self.pitch / self.cells

    @property
    def fill(self):
        return (self.aperture / self.pitch) ** 2

    def phase(self, q):
        return (np.asarray(q) * self.gap + np.asarray(self.offset) + self.pitch / 2) % self.pitch


@dataclass(frozen=True)
class Tolerance:
    """1 sigma independent normal errors, marginalized except where noted."""

    aim_deg: float = 0.10
    register_mm: float = 0.035
    gap_mm: float = 0.060
    aperture_mm: float = 0.012
    roll_deg: float = 0.055
    edge_mm: float = 0.008  # systematic rear opening growth/shrink, stress test only
    scale_ppm: float = 120.0  # differential pitch error, stress test only
    twist_deg: float = 0.015  # differential rotation, stress test only

    def __post_init__(self):
        if not all(isfinite(v) and v >= 0 for v in vars(self).values()):
            raise ValueError("Tolerances must be finite and nonnegative")


@dataclass(frozen=True)
class Lighting:
    direct_lux: float = 80000
    diffuse_lux: float = 12000
    viewer_lux: float = 130
    clear: float = 0.88
    optical_density: float = 4.0
    transmit: float = 0.48
    reflect: float = 0.30

    def __post_init__(self):
        if not all(isfinite(v) and v >= 0 for v in vars(self).values()):
            raise ValueError("Negative or non-finite light input")
        if not (
            0 < self.transmit <= 1
            and self.transmit + self.reflect <= 1
            and self.black < self.clear <= 1
        ):
            raise ValueError("Check clear/dark transmission and the diffuser's energy balance")

    @property
    def black(self):
        return 10.0 ** (-self.optical_density)

    def factors(self, mu, fill):
        """Return luminance coefficients for 1, cell-average openness, pupil throughput.

        Lambertian screen. Uniform sky illumination is a phase-averaged model.
        Units cd/m². A fully opaque print still has finite transmission.
        """
        b, d = self.black, self.clear - self.black
        v = np.maximum(0, np.asarray(mu)) * self.direct_lux
        t = self.transmit / pi
        flat = t * (v * b + self.diffuse_lux * (b + fill * d))
        return (
            self.viewer_lux * self.reflect / pi + flat * b + t * v * fill * d * b,
            flat * d,
            t * v * fill * d * d,
        )

    def luminance(self, signal, area, mu, fill):
        background, veil, gain = self.factors(mu, fill)
        return background[..., None] + veil[..., None] * area + gain[..., None] * signal


@lru_cache(maxsize=12)
def _frequencies(m, oversample):
    n = m * oversample
    f = np.fft.fftfreq(n) * n
    u, v = np.meshgrid(f, f)
    return u, v, np.sinc(u / m) * np.sinc(v / m)


def _jinc(x):
    return np.divide(2 * j1(x), x, out=np.ones_like(x), where=x != 0)


def _spectrum(plate, slopes, radii, oversample, tol, spectral, aim_model="tangent"):
    """Fourier coefficients on one period before registration/phase and binning."""
    q = np.asarray(slopes, dtype=float).reshape(-1, 2)
    u, v, square = _frequencies(plate.cells, oversample)
    x, y = u / plate.pitch, v / plate.pitch
    h, k = q[:, 0, None, None], q[:, 1, None, None]
    dot = x * h + y * k
    b = plate.gap * np.sqrt(1 + h * h + k * k)
    # Oblique quadratic expansion of the angular-spectrum phase about chief ray.
    dx, dy = b * (x + h * dot), b * (y + k * dot)
    aperture = plate.aperture
    weight = np.zeros_like(dx)
    for wave, fraction in spectral:
        wx = np.maximum(aperture - abs(wave * dx), 0)
        wy = np.maximum(aperture - abs(wave * dy), 0)
        weight += fraction * (wx * wy / aperture**2) * np.sinc(wx * x) * np.sinc(wy * y)
    f2 = x * x + y * y
    metric = b * b * (f2 + dot * dot)
    radius = np.deg2rad(np.asarray(radii, dtype=float).reshape(-1, 1, 1))
    weight *= _jinc(2 * pi * radius * np.sqrt(metric)) * square
    if aim_model not in ("tangent", "mount"):
        raise ValueError("Choose tangent-plane or mount-axis pointing (tangent or mount)")
    if tol is not None:
        # The design default is a slightly wider tangent-plane prior.
        # Use mount for infinitesimal rotations about plate right and down.
        pointing = (
            metric
            if aim_model == "tangent"
            else plate.gap**2 * (f2 + (2 + h * h + k * k) * dot * dot)
        )
        variance = (
            tol.register_mm**2 * f2
            + radians(tol.aim_deg) ** 2 * pointing
            + tol.gap_mm**2 * dot * dot
            + (plate.gap * radians(tol.roll_deg)) ** 2 * (k * x - h * y) ** 2
        )
        weight *= np.exp(-2 * pi * pi * variance)
    return weight


def _fold(weight, phase, plate, oversample, diagnostics=None):
    """Integrate intensity over printable tiles by the alias-sum form of inverse DFT."""
    m = plate.cells
    u, v, _ = _frequencies(m, oversample)
    phase = (np.atleast_2d(phase) - 0.5 * plate.feature) / plate.pitch
    shift = phase[:, 0, None, None] * u + phase[:, 1, None, None] * v
    spectra = weight * np.exp(-2j * pi * shift)
    # Symmetric end points at Nyquist are implicit in taking the real part.
    bins = spectra.reshape(len(phase), oversample, m, oversample, m).sum(axis=(1, 3))
    mass = np.fft.ifft2(bins).real.reshape(len(phase), -1)
    if diagnostics is not None:
        diagnostics.extend(np.maximum(-mass, 0).sum(axis=1).tolist())
    mass = np.maximum(mass, 0)
    return mass / mass.sum(axis=1, keepdims=True)


def kernels(
    plate,
    q,
    radii,
    *,
    tol=None,
    oversample=3,
    registration=(0, 0),
    spectral=SPECTRUM,
    diagnostics=None,
    aim_model="tangent",
):
    """Return K × M² pupil probabilities, y-major. A point source has radius 0.

    λ=0 gives the geometric limit. Registration is a front-plate shift in mm
    relative to the rear, either a two-vector or one vector per observation.
    With tolerances, 'tangent' uses an isotropic angular design spread and
    'mount' linearizes physical plate-axis rotations as in the stress model.
    """
    q = np.asarray(q, dtype=float).reshape(-1, 2)
    radii = np.broadcast_to(np.asarray(radii, dtype=float), (len(q),))
    if len(q) == 0 or not np.all(np.isfinite(q)) or not np.all((radii >= 0) & (radii < 5)):
        raise ValueError("Supply finite slopes and source radii in degrees")
    if not (isinstance(oversample, int) and 1 <= oversample <= 20):
        raise ValueError("Invalid frequency truncation")
    if any(w < 0 or c < 0 for w, c in spectral) or not np.isclose(sum(c for _, c in spectral), 1):
        raise ValueError("Invalid spectrum")
    if not np.isfinite(registration).all():
        raise ValueError("A finite aperture shift is required")
    centres = plate.phase(q) + np.asarray(registration)
    result = []
    size = max(1, 400000 // (plate.cells * oversample) ** 2)
    for i in range(0, len(q), size):
        sl = slice(i, i + size)
        spec = _spectrum(plate, q[sl], radii[sl], oversample, tol, spectral, aim_model)
        result.append(_fold(spec, centres[sl], plate, oversample, diagnostics))
    return np.concatenate(result)


def wrapped(dist, pitch):
    """Shortest signed displacement along each axis on the repeated pattern."""
    return (dist + 0.5 * pitch) % pitch - 0.5 * pitch


def pad_counts(plate, slopes):
    """Extra whole periods on each side, including a spare for diffraction."""
    shift = np.abs(plate.gap * np.asarray(slopes) + np.asarray(plate.offset))
    return np.ceil(shift.max(axis=0) / plate.pitch).astype(int) + 1


def vignette(plate, slopes, pads):
    """Fast conservative centre-range flag, not an edge-illumination model."""
    shift = np.abs(plate.gap * np.asarray(slopes) + np.asarray(plate.offset))
    return np.any(shift > (np.asarray(pads) - 0.5) * plate.pitch, axis=-1)
