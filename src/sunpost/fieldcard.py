"""Print a local shadow clock and a separate blank survey grid, at 1:1."""

from datetime import datetime, timezone
from io import BytesIO
from math import cos, hypot, radians, sin
from pathlib import Path
from zoneinfo import ZoneInfo

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .bundle import new_directory
from .daylight import (
    calendar_text,
    csv_text,
    exposure,
    timetable,
    track_at,
    transit,
    windows,
)
from .project import json_text
from .shadows import shadow
from .solar import solar
from .tour import equatorial

_INK = "#142e32"
_MUTE = "#486467"
_RULE = "#bfd0cd"
_GRID = "#e1eae8"
_BLUE = "#006e74"
_HOT = "#bd4219"
_PALER = "#91b2bb"
_HEAVY = "Sunpost-Bold"
_TEXT = "Sunpost-Regular"
_X0 = 113.0
_Y0 = 100.0
_A = 100
_B = 80


def _fonts():
    base = Path(reportlab.__file__).parent / "fonts"
    for face, name in [(_TEXT, "Vera.ttf"), (_HEAVY, "VeraBd.ttf")]:
        pdfmetrics.registerFont(TTFont(face, str(base / name)))


def _mark(phi, H, d, h):
    elev = sin(phi) * sin(d) + cos(phi) * cos(d) * cos(H)
    if elev <= 0.08:
        return None
    return (h * cos(d) * sin(H) / elev, h * (sin(phi) * cos(d) * cos(H) - cos(phi) * sin(d)) / elev)


def paper(site, day, *, height_mm=40, config=None):
    """The lines on the paper cover any latitude. Refer to the plate separately."""
    if not 10 <= height_mm <= 100:
        raise ValueError("Use a 10–100 mm vertical post for this sheet")
    _fonts()
    noon = transit(site, day)
    phi = radians(site.lat)
    decl = equatorial(noon)[1]
    station = f"{abs(site.lat):.4f}° {'N' if site.lat >= 0 else 'S'}   {abs(site.lon):.4f}° {'E' if site.lon >= 0 else 'W'}"
    track = track_at(config, site.lat) if config else None
    showings = windows(config, site, day) if track else []
    buf = BytesIO()
    page = Canvas(buf, pagesize=landscape(A4), invariant=1, pageCompression=1)
    page.setTitle("Meridian   /   shadow clock and survey")
    page.setAuthor("Sunpost")

    def label(x, y, content, sz=8, col=_INK, bold=False, anchor="left", width=0):
        text = str(content)
        face = _HEAVY if bold else _TEXT
        if width:
            sz = min(sz, width * mm * sz / max(pdfmetrics.stringWidth(text, face, sz), 1))
        page.setFillColor(HexColor(col))
        page.setFont(face, sz)
        {"left": page.drawString, "right": page.drawRightString, "center": page.drawCentredString}[
            anchor
        ](x * mm, y * mm, text)

    def line(x, y, u, v, col=_RULE, pt=0.55):
        page.setLineWidth(pt)
        page.setStrokeColor(HexColor(col))
        page.line(x * mm, y * mm, u * mm, v * mm)

    def dot(x, y, rad, color):
        page.setFillColor(HexColor(color))
        page.circle(x * mm, y * mm, rad * mm, fill=1, stroke=0)

    def lines(y, arr):
        for k, content in enumerate(arr):
            label(223, y - k * 4.3, content, 8.7, _MUTE, width=62)

    def path(pts, col, thick):
        old = None
        for pt in pts:
            if old and pt:
                x, y = old
                u, v = pt
                if hypot(x - u, y - v) < 50:
                    line(_X0 + x, _Y0 + y, _X0 + u, _Y0 + v, col, thick)
            old = pt

    def inside(pt, guard=0):
        return pt and abs(pt[0]) < _A - guard and abs(pt[1]) < _B - guard

    def header(survey=False):
        label(13, 196, "Sunpost", 16, _INK, True)
        label(45, 196, "Shadow survey" if survey else "Solar clock", 16, _BLUE)
        label(213, 196, "Blank field sheet" if survey else station, 9, _MUTE, anchor="right")
        label(285, 196, "02   /   02" if survey else "01   /   02", 8, _MUTE, anchor="right")
        line(13, 191, 285, 191, _INK, 0.85)
        label(13, 185, "Horizontal position in millimetres", 8, _MUTE)
        label(
            213,
            185,
            "+Y   /   Top of sheet" if survey else "+Y   /   True north",
            8,
            _BLUE,
            True,
            "right",
        )
        for axis, bound in enumerate((_A, _B)):
            for i in range(-bound, bound + 1):
                major = i % 10 == 0
                medium = i % 5 == 0
                if not survey and not medium:
                    continue
                col = _MUTE if not i else (_RULE if major else _GRID)
                width = 0.6 if not i else (0.47 if major else 0.20)
                if axis == 0:
                    line(_X0 + i, _Y0 - _B, _X0 + i, _Y0 + _B, col, width)
                    if i % 20 == 0:
                        label(_X0 + i, 16, str(i), 6.4, _MUTE, anchor="center")
                else:
                    line(_X0 - _A, _Y0 + i, _X0 + _A, _Y0 + i, col, width)
                    if i % 20 == 0:
                        label(11, _Y0 + i - 0.8, str(i), 6.4, _MUTE, anchor="right")
        line(13, 10, 63, 10, _INK, 0.9)
        for x in [13, 63]:
            line(x, 9, x, 11, _INK, 0.9)
        label(66, 9, "50 mm check   /   Print A4 landscape at 100%", 7.4, _INK)
        label(
            285,
            9,
            "Read only the shadow. Never sight along the post toward the Sun.",
            7.6,
            _HOT,
            True,
            "right",
        )

    def center():
        dot(_X0, _Y0, 1.65, "#ffffff")
        dot(_X0, _Y0, 1.2, _INK)
        dot(_X0, _Y0, 0.6, "#ffffff")
        line(_X0 - 2.5, _Y0, _X0 + 2.5, _Y0, _INK, 0.4)
        line(_X0, _Y0 - 2.5, _X0, _Y0 + 2.5, _INK, 0.4)

    header()
    page.saveState()
    clip = page.beginPath()
    clip.rect((_X0 - _A) * mm, (_Y0 - _B) * mm, 2 * _A * mm, 2 * _B * mm)
    page.clipPath(clip, stroke=0)
    # A fixed solar hour traces a straight line. Plot a seasonal segment
    # parametrically so that polar and equatorial sites do not need division by tan(phi).
    for d in (-23.44, 0, 23.44):
        path(
            [_mark(phi, radians(i / 2), radians(d), height_mm) for i in range(-210, 211)],
            _PALER,
            0.75,
        )
    for i in range(-12, 13):
        path(
            [_mark(phi, radians(i * 7.5), radians(d / 8), height_mm) for d in range(-188, 189)],
            _BLUE if i % 2 == 0 else "#90b8bb",
            0.95 if i % 2 == 0 else 0.48,
        )
    path([_mark(phi, radians(i / 2), decl, height_mm) for i in range(-210, 211)], _HOT, 1.15)
    page.restoreState()
    placed = [(0.0, 0.0)]
    for hour in (12, 11, 13, 10, 14, 9, 15, 8, 16, 7, 17, 6, 18):
        pt = _mark(phi, radians((hour - 12) * 15), decl, height_mm)
        if not inside(pt, 7) or any(hypot(pt[0] - x, pt[1] - y) < 7 for x, y in placed):
            continue
        x, y = pt
        dot(_X0 + x, _Y0 + y, 2.9, "#ffffff")
        dot(_X0 + x, _Y0 + y, 2.5, _HOT)
        label(_X0 + x, _Y0 + y - 0.81, str(hour).zfill(2), 6.1, "#ffffff", True, "center")
        placed.append(pt)
    center()
    label(223, 182, str(day), 13, _INK, True)
    label(223, 176, site.zone, 8, _MUTE, False, width=62)
    line(223, 171, 284, 171)
    label(223, 164, f"Post height   {height_mm:g} mm", 10, _BLUE, True)
    lines(
        157,
        [
            "Level the page and face +Y toward",
            "true north. Stand an opaque vertical",
            "post at the cross. Measure from the",
            "page to the centre of its tip.",
        ],
    )
    lines(
        135,
        [
            "Find the tip of its shadow. Read the",
            "teal solar-hour lines. Thin lines give",
            "half hours. Orange is the expected",
            "path for this date near noon.",
        ],
    )
    label(223, 113, "Local wall time", 9, _INK, True)
    label(284, 113, "Tip   x, y   mm", 8, _MUTE, anchor="right")
    line(223, 110, 284, 110)
    for j, t in enumerate([-120, -60, 0, 60, 120]):
        dt = exposure(site, noon, t)
        beam = solar(site, dt)
        local = dt.astimezone(ZoneInfo(site.zone))
        y = 104 - 6.7 * j
        label(223, y, "{:02d}".format(t // 60 + 12), 8.1, _HOT, True)
        label(232, y, local.strftime("%H:%M:%S"), 8.1, _INK)
        text = "below horizon"
        if beam.el > 0:
            x0, y0 = shadow(beam.vector, height_mm)
            text = f"{x0:+.1f}, {y0:+.1f}" if inside((x0, y0)) else "off sheet"
        label(284, y, text, 8, _MUTE, anchor="right")
    line(223, 73, 284, 73)
    label(223, 65, "Plate coverage", 9, _INK, True)
    if showings:
        lines(
            59,
            [
                f"{track.capitalize()} band. See the timetable",
                "for the printed windows. A paper",
                "clock does not verify the plate.",
            ],
        )
    else:
        lines(59, ["Independent paper clock. No optical", "appointments are assigned here."])
    lines(
        38,
        [
            "The table uses your civil date of",
            "solar noon. Dates can change near",
            "midnight. Low Sun, terrain and",
            "weather can hide a reading.",
        ],
    )
    page.showPage()

    header(True)
    center()
    label(223, 182, "Read the sky", 13, _INK, True)
    label(223, 174, f"Post height   {height_mm:g} mm", 9, _BLUE, True)
    lines(
        166,
        [
            "Use this sheet without a compass.",
            "Keep the paper level and fixed.",
            "Place the same upright post on the",
            "cross. Watch its shadow only.",
        ],
    )
    lines(
        144,
        [
            "Mark the centre of the shadow tip",
            "at least three times in order on one",
            "day, less than 12 solar hours apart",
            "from first to last. A wide arc helps.",
        ],
    )
    lines(
        122,
        [
            "Record x to the right and y toward",
            "the top as positive. To extend the",
            "grid, continue the same axes on a",
            "flat surface. Use millimetres.",
        ],
    )
    line(223, 101, 284, 101)
    label(223, 95, "Mark", 8, _MUTE)
    label(244, 95, "x   /   mm", 8, _BLUE)
    label(269, 95, "y   /   mm", 8, _BLUE)
    for j in range(7):
        label(223, 88 - j * 7.1, str(j + 1), 8, _MUTE)
        line(223, 86 - j * 7.1, 284, 86 - j * 7.1)
    lines(
        36,
        [
            "Enter the marks in Fieldbook. A",
            "short arc or a broad shadow can",
            "leave north unresolved. Use this",
            "for calibration practice only.",
        ],
    )
    page.showPage()
    page.save()
    return buf.getvalue()


def kit(cfg, site, day, days, folder, *, height_mm=40, created=None):
    """Build a paper kit everywhere. Emit calendar events only for admitted stations."""
    if type(days) is not int or not 1 <= days <= 366:
        raise ValueError("Choose one to 366 consecutive transit dates")
    track = track_at(cfg, site.lat)
    rows = timetable(cfg, site, day, days) if track else []
    card = paper(site, day, height_mm=height_mm, config=cfg)
    noon = transit(site, day)
    data = dict(
        latitude=site.lat,
        longitude=site.lon,
        zone=site.zone,
        date=str(day),
        track=track,
        noon_utc=noon.isoformat(),
        appointments=len(rows),
        height_mm=height_mm,
    )
    with new_directory(Path(folder)) as path:
        (path / "field.pdf").write_bytes(card)
        (path / "location.json").write_text(json_text(data), encoding="utf-8")
        if rows:
            (path / "schedule.csv").write_bytes(csv_text(rows).encode("utf-8"))
            if cfg.hold_minutes:
                (path / "solar.ics").write_bytes(
                    calendar_text(rows, created or datetime.now(timezone.utc)).encode("utf-8")
                )
    return data
