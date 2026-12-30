"""Independent scalar propagation through a top slit and the periodic slab.

A stress probe, not a proof for actual walls. The sky-side opening is a thin,
isolated slit. Discard wall reflections and propagation around its ends.
Repeat the resulting field at each entrance aperture, retain inter-aperture
interference, and integrate against the tile labels read from the PDF.
"""

import argparse
from pathlib import Path

import numpy as np
from meridian_wave import cap, perturb
from route_study import decode
from scipy.fft import fft, ifft, ifft2
from stop_study import parse
from wave_reference import disk

from sunpost.project import json_text


def roof(direction, wavelength, pitch, gap, depth, pupil, orders, *, samples, pad):
    """Spectrum incident on one aperture after a second upstream slit.

    Frequencies are cycles per µm. Remove the incident carrier. Propagate
    the horizontal slit spectrum, conserving the northward wave vector.
    """
    u, v, w = direction
    dx = pitch / samples
    length = pad * pitch
    f = np.fft.fftfreq(pad * samples, d=dx)
    kz2 = 1 - (u + wavelength * f) ** 2 - v * v
    phase = (2j * np.pi * depth / wavelength) * (np.sqrt(kz2.astype(complex)) - w)
    spectrum = gap / length * np.sinc(gap * f) * np.exp(phase + 1j * np.pi * f * dx)
    incident = ifft(spectrum) * len(f)
    j = np.arange(-samples // 2, samples // 2)
    x = (j + 0.5) * dx
    # Integrate fractional samples at the edges rather than widening the pupil.
    rect = np.clip((pupil / 2 - abs(x)) / dx + 0.5, 0, 1)
    illum = incident[j] * rect
    load = float(np.sum(abs(incident[j]) ** 2 * rect) * dx / pupil)
    coeff = fft(np.roll(illum, samples // 2)) / samples
    return coeff[orders] * np.exp(-1j * np.pi * orders / samples), load


def probe(layout, labels, vector, stop, settings, *, grow=0, shift=(0, 0), z_error=0):
    pitch = layout["pitch_um"]
    a, b = np.array(layout["aperture_um"]) + 2 * grow
    z = layout["thickness_um"] + z_error
    size = len(labels) * settings["tile_samples"]
    air = settings["air_samples"]
    if air < size or size % 2:
        raise ValueError("Use a sufficient number of modes and an even sheet grid")
    fx = np.fft.fftfreq(size, d=pitch / size)
    ky = fx[:, None]
    orders = np.rint(fx * pitch).astype(int)
    center = pitch * (0.5 - 0.5 / size)
    phase = np.exp(
        -2j
        * np.pi
        * (fx * (center + shift[0]) + ky * (center + layout["north_offset_um"] + shift[1]))
    )
    vcoef = np.sinc(b * ky) * b / pitch
    rays, weights = disk(vector, 0.272, settings["cap_order"])
    intensity = np.zeros((size, size))
    total = 0.0
    fill = a * b / (pitch * pitch)
    for (u, v, w), weight in zip(rays, weights):
        lam = settings["wavelength_nm"] / 1000
        if stop:
            height, wall = stop
            hcoef, load = roof(
                (u, v, w),
                lam,
                pitch,
                pitch - wall,
                height,
                a,
                orders,
                samples=air,
                pad=settings["air_pad"],
            )
        else:
            hcoef, load = np.sinc(a * fx) * a / pitch, 1.0
        index = settings["index"]
        k = np.sqrt(index**2 - u * u - v * v)
        modes = index**2 - (u + lam * fx) ** 2 - (v + lam * ky) ** 2
        if modes.min() <= 0:
            raise ValueError("Unexpected evanescent slab mode")
        slab = np.exp((2j * np.pi * z / lam) * (np.sqrt(modes) - k))
        field = hcoef * vcoef * phase * slab
        field[size // 2, :] = 0
        field[:, size // 2] = 0
        screen = ifft2(field) * size**2
        intensity += weight * (screen.real**2 + screen.imag**2) / fill
        total += weight * load
    # All powers relative to a uniformly illuminated opening, at fixed
    # incident angle. Fresnel entry coefficients are factored out.
    t = settings["tile_samples"]
    average = intensity.reshape(len(labels), t, len(labels), t).sum((1, 3)) / size**2
    powers = np.bincount(labels.ravel(), weights=average.ravel())
    return dict(incident=total, propagated=powers.sum(), slots=powers[1:], blank=powers[0])


def check(folder, quick=False):
    job, layout, labels, report = decode(folder)
    stop = parse(folder, layout, job)
    # Align the periodic samples to the unchanged physical entrance pupil.
    sx, sy = [v // layout["tile_um"] for v in layout["readout_offset_um"]]
    labels = np.roll(labels, (sy, sx), axis=(0, 1))
    slots = layout["appointments"]
    if len(slots) != 6 or not job["fins"]:
        raise ValueError("Use the Daylight reference stop")
    trials = []
    # Test the date-envelope corners, directing the spot away from its
    # assigned strip and toward the other latitude. Include index extremes.
    for j, slot in enumerate(slots):
        i = slot["track"] - 1
        s = 1 if i == 0 else -1
        lat = job["tracks"][i]["lat"]
        h = slot["hour"][0 if slot["frame"] == 1 else 1] / 20
        d = slot["declination"][i] / 20
        ray = perturb(cap(h, lat, d), -s * np.pi / 2, 0.42)
        trials.append((j + 1, ray, 700, 1.480 if i == 0 else 1.505, s * 80, (50, 57 * s), 12))
    # Controls outside the guard, and one illuminated center.
    for i in range(2):
        lat = job["tracks"][i]["lat"]
        trials.append((0, cap(14.25, lat, 23.4), 700, 1.480, 0, (0, 0), 0))
    trials.append((2, cap(0, 31.95, 23.4), 546.1, 1.4934, 0, (0, 0), 0))
    records = []
    if quick:
        trials = trials[::3]
    for slot, ray, lam, n, dz, shift, grow in trials:
        study = []
        settings = [(4, 4096, 4, 1)] if quick else [(8, 8192, 4, 1), (16, 16384, 6, 2)]
        if not quick and slot in (1, 0):
            settings.append((24, 32768, 8, 2))
        for mult, air, pad, order in settings:
            params = dict(
                tile_samples=mult,
                air_samples=air,
                air_pad=pad,
                cap_order=order,
                wavelength_nm=lam,
                index=n,
            )
            v = probe(layout, labels, ray, stop, params, grow=grow, shift=shift, z_error=dz)
            study.append(dict(**params, **v))
            print(
                slot,
                mult,
                round(v["incident"], 7),
                round(v["propagated"], 7),
                np.round(v["slots"], 7),
                flush=True,
            )
        final = study[-1]
        if slot and final["slots"][slot - 1] < 0.90:
            raise ValueError("Stress sample falls below the nominal 90 percent test")
        if not slot and final["incident"] > 0.1:
            raise ValueError("The sampled solar stop lets too much light through")
        records.append(
            dict(
                expected=slot,
                direction=ray,
                shift_um=shift,
                edge_growth_um=grow,
                depth_error_um=dz,
                orders=study,
            )
        )
    on = [s["orders"][-1]["slots"][s["expected"] - 1] for s in records if s["expected"]]
    blocked = [s["orders"][-1]["incident"] for s in records if not s["expected"]]
    return dict(
        simulated=True,
        quick=quick,
        pdf=report["pdf_sha256"],
        min_intended=min(on),
        max_blocked_aperture_load=max(blocked),
        blocked_note="The slab grid misses high transverse frequencies for blocked paths. Interpret incident loads only.",
        cases=records,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    result = check(a.folder, a.quick)
    with a.out.open("x", encoding="utf8") as f:
        f.write(json_text(result))
