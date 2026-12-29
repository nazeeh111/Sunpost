"""Optional third layer for suppressing repeated spatial phases.

The linear design problem controls power reaching the code sheet. It does not
describe the distribution after diffraction at the gate. See tools/gate_wave.py
for a separate two-stage propagation test.
"""

from dataclasses import replace

import numpy as np
from scipy.optimize import linprog

from .atlas import matches
from .bundle import fingerprints, new_directory
from .fabricate import art_svg, layout, rectangles, ring_stl
from .optics import kernels
from .project import json_text
from .solar import instant, solar


def samples(d, segments=4):
    if segments < 1:
        raise ValueError("Use at least one time segment")
    j, p = d.job, d.plate
    alias = []
    times = []
    centers = []
    for i, e in enumerate(j.events):
        alias += [
            dict(event=i + 1, **s) for s in matches(d, i, evaluate=False) if not s["same_site"]
        ]
        start = instant(e.utc)
        centers.append(len(times))
        times.append(e.sun)
        if i + 1 < len(j.events) and j.events[i + 1].track == e.track:
            duration = instant(j.events[i + 1].utc) - start
            for u in range(1, segments):
                times.append(solar(e.site, start + duration * (u / segments)))
    if not alias:
        raise ValueError("This schedule has no alternate grid positions in the supported field")
    if any(s.el < j.search.min_elevation_deg for s in times):
        raise ValueError("An intermediate time is outside the daylight model")
    intended, mu = p.mount.project(np.array([s.vector for s in times]))
    if min(mu) < np.cos(np.deg2rad(j.search.max_incidence_deg)):
        raise ValueError("An intermediate time is outside the incidence model")
    return intended, np.array([s.radius for s in times]), centers, alias


def optimize(
    d,
    *,
    fractions=(
        0.15,
        0.20,
        0.25,
        0.30,
        1 / 3,
        0.36,
        0.4,
        0.44,
        0.48,
        0.5,
        0.55,
        0.60,
        0.65,
        2 / 3,
        0.7,
        0.75,
        0.8,
        0.85,
    ),
    minimum=0.94,
    segments=4,
    registration=0.045,
):
    """Minimize average undesired transmission subject to per-sample flux floors."""
    if not 0 < minimum < 1 or not fractions or any(not 0 < f < 1 for f in fractions):
        raise ValueError("Gate depth fractions and minimum must be between zero and one")
    if "cloud" in d.stats:
        raise ValueError("A gate would change the diffuse picture. Use the directional pair")
    j, p = d.job, d.plate
    Q, r, centers, others = samples(d, segments)
    A = np.array([s["q"] for s in others])
    R = np.array([j.radii[s["event"] - 1] for s in others])
    tol = replace(j.tol, register_mm=registration, gap_mm=0.05)
    candidates = []
    for frac in fractions:
        pg = replace(p, gap=p.gap * frac)
        useful = kernels(pg, Q, r, oversample=2, tol=tol)
        repeats = kernels(pg, A, R, oversample=2, tol=tol)
        c = repeats.mean(0) + 0.003 / (p.cells * p.cells)
        sol = linprog(
            c, A_ub=-useful, b_ub=-np.full(len(Q), minimum), bounds=(0, 1), method="highs"
        )
        if not sol.success:
            raise ValueError(f"Gate optimization failed at depth {frac}: {sol.message}")
        # Round fractional tiles up. Keep the feasible side of the relaxed constraint.
        mask = sol.x > 1e-8
        acc = useful @ mask
        leak = repeats @ mask
        if acc.min() < minimum - 1e-6:
            raise ArithmeticError("Gate rounding broke the throughput constraint")
        candidates.append(
            (
                dict(
                    fraction=frac,
                    relaxed_lower=float(sol.fun),
                    rounded_objective=float(c @ mask),
                    open_fraction=float(mask.mean()),
                    target_min=float(acc.min()),
                    target_mean=float(acc.mean()),
                    alias_mean=float(leak.mean()),
                ),
                mask,
            )
        )
    candidates.sort(key=lambda x: x[0]["rounded_objective"])
    chosen, gate = candidates[0]
    pg = replace(p, gap=p.gap * chosen["fraction"])

    # Test independently at the higher frequency limit and with/without assembly errors.
    def check(q, rad, t=None):
        return kernels(pg, q, rad, oversample=5, tol=t) @ gate

    nominal = check(Q, r)
    marginal = check(Q, r, tol)
    leaks = check(A, R)
    mean_leaks = check(A, R, tol)
    for row, a, b in zip(others, leaks, mean_leaks):
        row.update(nominal_open=float(a), expected_open=float(b))

    def metrics(raw):
        return dict(
            min=float(raw.min()),
            mean=float(raw.mean()),
            median=float(np.median(raw)),
            max=float(raw.max()),
            below_one_tenth=int((raw < 0.1).sum()),
            above_nine_tenths=int((raw > 0.9).sum()),
        )

    return dict(
        fraction=chosen["fraction"],
        distance_mm=pg.gap,
        goal=minimum,
        register_mm=registration,
        segments=segments,
        open_pattern=gate.reshape(p.cells, p.cells).astype(int),
        intended=len(Q),
        repeats=len(A),
        target=metrics(nominal),
        target_expected=metrics(marginal),
        target_event_open=nominal[centers],
        aliases=metrics(leaks),
        aliases_expected=metrics(mean_leaks),
        minimum_met=bool(marginal.min() + 1e-6 >= minimum),
        candidates=[x[0] for x in candidates],
        locations=others,
    )


def write_gate(d, folder, **kwargs):
    plan = optimize(d, **kwargs)
    p = d.plate
    L = layout(d)
    with new_directory(folder) as root:
        bitmap = np.tile(plan["open_pattern"], (L.ny, L.nx))
        geometry = np.array(list(rectangles(bitmap, p.feature, 4, 4)))
        svg = art_svg(replace(L, front=geometry), True).replace("Front pupils", "Intermediate gate")
        (root / "gate.svg").write_text(svg)
        (root / "gate.json").write_text(json_text(plan))
        (root / "spacer-front.stl").write_bytes(ring_stl(L, plan["distance_mm"]))
        (root / "spacer-rear.stl").write_bytes(ring_stl(L, p.gap - plan["distance_mm"]))
        (root / "BUILD.md").write_text(f"""# Optional angular filter · simulated prototype

Only for the matching directional design. This positive adds an intermediate
layer. Use that design's front and rear masks. Do not add it to the diffuse
image edition. The third layer changes the diffuse channel.

Print gate.svg with white clear, black opaque, at 100%. Use the same reading
orientation as the aperture drawing. The registration square goes at upper
left when seen from the diffuser. Face the gate coating toward the diffuser.
The aperture and rear ink planes remain {p.gap:.6f} mm apart. Place the gate
coating {plan["distance_mm"]:.6f} mm from the front ink, with
{p.gap - plan["distance_mm"]:.6f} mm remaining. Cover the registration marks.

The STL files are ideal **optical** spacings for a zero-thickness mask. A
real carrier changes mechanical clearance and shifts oblique rays. Recalculate
the stack for its measured thickness and refractive index before cutting.
Do not add the thickness to the modeled air spaces. Use a fixed diffuser,
never look toward the Sun through the sheets.

gate.json reports aperture power at the filter. Remaining direct power is
further reduced by film losses. Some repeats remain bright. Read the separate
two-stage wave study before interpreting image quality. This is not a lock.
""")
        (root / "sha256.json").write_text(json_text(fingerprints(root)))
    return {k: plan[k] for k in ("fraction", "distance_mm", "target", "aliases", "minimum_met")}
