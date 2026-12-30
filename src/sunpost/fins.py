"""A passive, sealed angular stop for the periodic display.

The stop has one north-south bay per pupil column and opaque end caps.
Claims concern geometric paths through clear apertures. Wall scatter,
leakage through opaque ink and diffraction from the stop are separate.
"""

from .envelope import CONE, UNIT, _ceil, _mul, sine, trig


def height(p, half_minutes):
    """Least stock height, in 100 µm steps, with full lateral cutoff at the guard."""
    # For |H| in [G,135°], |sin H| >= sin G. Farther round the
    # Earth the complete cone is below the horizon in this latitude band.
    speed = sine(5 * half_minutes)[0] * sine(1800 - 480)[0] // UNIT - CONE
    if speed <= 0:
        return None
    required = _ceil((p.pitch // 2 + p.half + 412) * UNIT, speed)
    return _ceil(required + 100, 100) * 100


def margins(p, option, depth):
    """Guaranteed clearance of every requested pupil, including the outer rows."""
    if depth is None:
        return -1, -1
    sp, cp = trig(*option.latitude)
    sd, cd = trig(*option.declination)
    sh, ch = trig(*option.hour)
    direct = _mul(cd, sh)
    a = _mul(sp, _mul(cd, ch))
    b = _mul(cp, sd)
    ux = max(abs(v) for v in direct) + CONE
    uy = max(abs(a[0] - b[1]), abs(a[1] - b[0])) + CONE
    mu = option.bundle.cosine
    if mu <= 0:
        return -1, -1
    # The 612 includes 400 relative position, 12 pupil edge and
    # another 200 micrometres reserved for a fully illuminated pupil.
    side = p.pitch // 2 - p.half - 612 - _ceil((depth + 100) * ux, mu)
    end = p.pitch // 2 + 10000 - abs(p.phase) - p.hy - 612 - _ceil((depth + 100) * uy, mu)
    return side, end


def certificate(d):
    if not d.job["fins"]:
        return None
    from .appointments import parse_time

    g = 720 - parse_time(d.job["guard"][0])
    p = d.p
    minimum = height(p, g)
    speed = sine(5 * g)[0] * sine(1320)[0] // UNIT - CONE
    if not minimum or any(min(margins(p, v, minimum)) < 0 for v in d.choices):
        raise ValueError("A selected pupil is shadowed by a wall")

    # Cutoff improves with height, side and end clearances decrease.
    # The best smaller margin lies at one of the two steps at the crossing.
    def test(k):
        depth = k * 100
        limits = [margins(p, v, depth) for v in d.choices]
        cut = (depth - 100) * speed // UNIT - (p.pitch // 2 + p.half + 412)
        return min(map(min, limits)), cut

    low = high = minimum // 100
    while True:
        a, b = test(high)
        if a <= b:
            break
        high *= 2
    while high > low + 1:
        mid = (low + high) // 2
        a, b = test(mid)
        if a > b:
            low = mid
        else:
            high = mid
    H = 100 * max((low, high), key=lambda k: min(test(k)))
    limits = [margins(p, v, H) for v in d.choices]
    cut = (H - 100) * speed // UNIT - (p.pitch // 2 + p.half + 412)
    if cut < 0:
        raise ValueError("A clear path outside the protected period remains")
    w, h = [k // 1000 for k in d.dimensions_nm]
    return dict(
        model="opaque walls, direct geometric paths only",
        height_um=H,
        height_error_um=100,
        wall_um=300,
        edge_envelope_um=400,
        rib_count=d.job["size"][0] + 2 * p.pad + 1,
        rib_length_um=h - 600,
        cap_count=2,
        cap_length_um=w,
        guard_half_minutes=g,
        min_side_excess_um=min(a for a, b in limits),
        min_end_excess_um=min(b for a, b in limits),
        cutoff_excess_um=cut,
        required_clear_reserve_um=200,
    )


def _svg(w, h, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w / 1000:.3f}mm" height="{h / 1000:.3f}mm" viewBox="0 0 {w} {h}">\n'
        + body
        + "\n</svg>\n"
    ).encode("ascii")


def templates(d):
    info = certificate(d)
    if info is None:
        return {}
    w, h = [q // 1000 for q in d.dimensions_nm]
    panel = info["height_um"]
    # Two exact positive silhouettes. Use the rectangular paths as nominal
    # edges. Compensate the actual cutter kerf externally.
    outputs = {}
    for part in ("rib", "cap"):
        length = info[part + "_length_um"]
        outputs[part + ".svg"] = _svg(
            length, panel, f'<rect width="{length}" height="{panel}" fill="#000"/>'
        )
    guide = []
    for i in range(info["rib_count"]):
        x = 10000 + i * d.p.pitch - 150
        guide.append(f'<rect x="{x}" y="300" width="300" height="{h - 600}"/>')
    for y in (0, h - 300):
        guide.append(f'<rect y="{y}" width="{w}" height="300"/>')
    outputs["wall-guide.svg"] = _svg(w, h, "\n".join(guide))
    return outputs


def note(d):
    info = certificate(d)
    if info is None:
        return ""
    return f"""
## Fit the solar stop

Keep the entrance and the entire surrounding pupil array clear. The wall
guide shows a plan view. Use each cut outline as a template, in millimetres.

* Cut {info["rib_count"]} ribs from 0.30 mm opaque matte stock using
  rib.svg, each {info["rib_length_um"] / 1000:.2f} mm long.
* Cut two caps from the same material using cap.svg, each
  {info["cap_length_um"] / 1000:.2f} mm long. Compensate cutter kerf.
* Stand the ribs north to south between the aperture columns, with
  one at each outer side. Seal both ends with the caps. Leave no gaps
  at the feet or corners. Keep the space above the bays open.
* Maintain {info["height_um"] / 1000:.2f} ± 0.10 mm vertical height. For
  any wall, both inner faces, including lean and bow, must stay within
  0.40 mm of the nominal dividing plane relative to the pupil lattice.
  The north and south planes lie on the outside edges of the plate.

In the ray model no foreign code receives direct light through a pupil
during the protected period. The stop blocks the rest of the direct
day at the named stations in the stated season. Wall diffraction, scatter,
gaps and reflections require measurements. The clear-aperture power
estimate assumes an undisturbed incident wave at scheduled times.
Never use the walls as an eye shield.
"""
