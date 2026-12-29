"""Typeset the field guide from the released designs, simulation data and witnesses."""

import argparse
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import reportlab
from movie import meter
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from sunpost.bundle import read
from sunpost.encode import readback
from sunpost.mixer import Mixer, contact, exit_map, transport

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 640, 820
LEFT, RIGHT = 42, 598
INK = "#171E20"
PAPER = "#FAF9F4"
DIM = "#455258"
MUTED = "#596469"
RULE = "#D4D7D2"
WHITE = "#FFFFFF"
GOLD = "#F7C352"
BURN = "#A44112"
SEA = "#086867"
BLUE = "#355475"
NIGHT = "#101519"
LIGHT = "#C0CBCC"
DARKRULE = "#36424A"
PALE = "#E9EDE8"
COLORS = [BURN, SEA, BLUE, "#865786", "#A28724", "#3A7048"]
FONTS = Path(reportlab.__file__).parent / "fonts"
for name, font in [("R", "Vera.ttf"), ("B", "VeraBd.ttf"), ("I", "VeraIt.ttf")]:
    pdfmetrics.registerFont(TTFont(name, str(FONTS / font)))


@lru_cache(None)
def data(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


@lru_cache(None)
def edition(key):
    return read(ROOT / "editions" / key)


@lru_cache(None)
def levels(key):
    d = edition(key)
    q, mu = d.plate.mount.project(d.job.vectors)
    return readback(d.H, d.mask, d.plate, d.job.light, mu)[1]


def amber(a, scale=1.0, grid=0):
    p = np.clip(a / scale, 0, 1)
    values = np.where(p < 0.0031308, 12.92 * p, 1.055 * p ** (1 / 2.4) - 0.055)
    pixels = np.rint(values[:, :, None] * np.array([255, 213, 135])).astype(np.uint8)
    if grid:
        pixels = np.repeat(np.repeat(pixels, grid, 0), grid, 1)
        pixels[grid - 1 :: grid, :] = [10, 12, 13]
        pixels[:, grid - 1 :: grid] = [10, 12, 13]
    return Image.fromarray(pixels)


class Book:
    def __init__(self, path):
        self.c = canvas.Canvas(
            str(path), pagesize=(WIDTH, HEIGHT), invariant=True, pageCompression=True
        )
        self.c.setTitle("Sunpost / One film, three skies")
        self.c.setAuthor("Sunpost contributors")
        self.c.setSubject(
            "Optical compilation, numerical experiments and fabrication designs for a passive display"
        )
        self.i = 0
        self.checks = []

    def rect(self, x, y, w, h, c):
        self.c.setFillColor(HexColor(c))
        self.c.rect(x, HEIGHT - y - h, w, h, fill=1, stroke=0)

    def dot(self, x, y, r, c, outline=None):
        self.c.setFillColor(HexColor(c))
        if outline:
            self.c.setStrokeColor(HexColor(outline))
            self.c.setLineWidth(1)
        self.c.circle(x, HEIGHT - y, r, fill=1, stroke=1 if outline else 0)

    def rule(self, y, a=LEFT, b=RIGHT, c=RULE, w=0.7):
        self.line(a, y, b, y, c, w)

    def line(self, x, y, u, v, c=INK, w=1):
        self.c.setStrokeColor(HexColor(c))
        self.c.setLineWidth(w)
        self.c.line(x, HEIGHT - y, u, HEIGHT - v)

    def path(self, pts, c=INK, w=1, fill=None):
        if not len(pts):
            return
        q = self.c.beginPath()
        q.moveTo(pts[0][0], HEIGHT - pts[0][1])
        for x, y in pts[1:]:
            q.lineTo(x, HEIGHT - y)
        self.c.setLineWidth(w)
        self.c.setStrokeColor(HexColor(c))
        if fill:
            self.c.setFillColor(HexColor(fill))
            q.close()
        self.c.drawPath(q, stroke=int(w > 0), fill=int(bool(fill)))

    def text(self, x, y, s, size=10, face="R", color=INK, anchor="left", wid=None):
        s = str(s)
        width = pdfmetrics.stringWidth(s, face, size)
        if anchor == "right":
            x -= width
        if anchor == "center":
            x -= width / 2
        if (wid is not None and width > wid + 0.25) or x < 0 or x + width > WIDTH or y > HEIGHT - 3:
            self.checks.append((self.i, s, round(width, 1), wid))
        self.c.setFillColor(HexColor(color))
        self.c.setFont(face, size)
        self.c.drawString(float(x), HEIGHT - y, s)
        return width

    def paragraph(self, x, y, width, s, size=11, lead=16, color=DIM, face="R", end=None):
        cur = ""
        for word in s.split():
            tentative = (cur + " " + word).strip()
            if cur and pdfmetrics.stringWidth(tentative, face, size) > width:
                self.text(x, y, cur, size, face, color, wid=width)
                y += lead
                cur = word
            else:
                cur = tentative
        if cur:
            self.text(x, y, cur, size, face, color, wid=width)
        if end is not None and y > end:
            self.checks.append((self.i, "Block endpoint " + s[:30], round(y, 1), end))
        return y + lead

    def link(self, x, y, s, url, size=9.2, c=SEA):
        w = self.text(x, y, s, size, "B", c)
        self.line(x, y + 2, x + w, y + 2, c, 0.5)
        self.c.linkURL(
            url, (x, HEIGHT - y - 3, x + w, HEIGHT - y + size + 2), relative=0, thickness=0
        )
        return x + w

    def image(self, source, x, y, w, h=None):
        if h is None:
            h = w * source.height / source.width
        self.c.drawImage(
            ImageReader(source), x, HEIGHT - y - h, w, h, mask="auto", preserveAspectRatio=False
        )

    def picture(self, key, k, x, y, w, sky=False):
        d = edition(key)
        L = np.array(d.stats["cloud"]["luminance"]) if sky else levels(key)[k]
        self.image(amber(L, meter(d, sky), grid=10), x, y, w)

    def page(self, section, title, sub=None, dark=False):
        if self.i:
            self.c.showPage()
        self.i += 1
        self.c.bookmarkPage(f"p{self.i}")
        self.c.addOutlineEntry(title, f"p{self.i}", 0, False)
        paper, ink, faint = (NIGHT, WHITE, LIGHT) if dark else (PAPER, INK, MUTED)
        accent = GOLD if dark else BURN
        self.rect(0, 0, WIDTH, HEIGHT, paper)
        for k in range(3):
            self.path([(42, 28 + 4 * k), (50, 32 + 4 * k), (58, 28 + 4 * k)], ink, 1.35)
        self.dot(50, 27, 1.4, accent)
        self.text(67, 38, "Sunpost", 12.5, "B", ink)
        self.text(
            LEFT + 108,
            37,
            (
                f"{self.i - 1:02d}   /   " + section.split("   /   ")[-1] if self.i > 1 else section
            ).upper(),
            8.6,
            "B",
            faint,
        )
        self.text(RIGHT, 37, "RESEARCH EDITION   /   0.1", 8.3, "B", faint, "right")
        self.rule(53, c=DARKRULE if dark else RULE)
        self.rule(771, c=DARKRULE if dark else RULE)
        self.text(LEFT, 793, "OPTICAL SIMULATION     /     UNBUILT", 8.5, "B", faint)
        self.text(RIGHT, 793, f"{self.i:02d}", 11, "B", ink, "right")
        if self.i == 1:
            return
        self.text(LEFT, 100, title, 27, "B", ink, wid=556)
        if sub:
            self.paragraph(LEFT, 128, 540, sub, 11.7, 17, faint, end=164)

    def section(self, x, y, label, width=556, c=INK):
        self.text(x, y, label, 13.4, "B", c, wid=width)

    def tip(self, y, title, s):
        self.rule(y)
        self.text(LEFT, y + 22, title.upper(), 9.2, "B", BURN)
        self.paragraph(LEFT, y + 42, 552, s, 10.1, 14.6, DIM, end=755)

    def table(self, x, y, widths, head, rows, row=25, highlight=None, size=10.3, align=1):
        full = sum(widths)
        highlights = set(highlight or [])
        for i, record in enumerate([head, *rows]):
            top = y + i * row
            if i == 0:
                self.rect(x, top, full, row, INK)
            if i in highlights:
                self.rect(x, top, full, row, "#FCE9C6")
            if i:
                self.rule(top + row, x, x + full)
            a = x
            for k, (s, w) in enumerate(zip(record, widths)):
                right = k >= align
                self.text(
                    a + (w - 7 if right else 7),
                    top + row * 0.5 + (3 if i else 2.7),
                    s,
                    size if i else min(size, 9),
                    "B" if not i or i in highlights else "R",
                    INK if i else WHITE,
                    "right" if right else "left",
                    w - 13,
                )
                a += w
        return y + row * (1 + len(rows))

    def finish(self):
        print("Layout warnings", len(self.checks), self.checks, flush=True)
        self.c.save()


def cover(b):
    b.page("Field guide", "One film, three skies", dark=True)
    b.text(40, 117, "One film, three skies", 40, "B", WHITE, wid=558)
    b.text(42, 151, "A compiler for passive animations in sunlight", 16, "R", LIGHT)
    b.text(LEFT, 187, "21 JUNE 2027    /    THREE IDENTICAL COPIES", 9, "B", GOLD)
    for ix, name in enumerate(["Reykjavík", "Lisbon", "Dakar"]):
        x = 100 + 168 * ix
        b.text(x, 219, name, 12.5, "B", WHITE)
        for k, i in enumerate([0, 3, 6]):
            b.picture("duplex", ix * 7 + i, x, 232 + k * 107, 160)
        b.picture("duplex", 0, x, 553, 160, True)
    for i, s in enumerate(["12:25", "13:01", "13:37", "Cloud"]):
        b.text(42, 277 + i * 107, s, 11.5, "B", WHITE)
        b.text(42, 293 + i * 107, "Diffuse" if i == 3 else "UTC", 8.6, "R", LIGHT)
    b.rule(679, c=DARKRULE)
    b.paragraph(
        42,
        703,
        550,
        "A whale dives, a boat crosses the river and a bird flies home. Under the modeled overcast sky, all three reveal the same lighthouse.",
        12.8,
        18,
        WHITE,
        end=724,
    )
    b.text(
        42,
        749,
        "Computed from the printed patterns. Amber shows light level. Cloud uses a separate exposure.",
        9.6,
        "R",
        LIGHT,
        wid=556,
    )


def idea(b):
    b.page(
        "01   /   Design",
        "What selects the picture?",
        "Give each copy the same fixed orientation relative to local north and level. The Sun arrives from different directions. Each direction lights a different part of every pixel.",
    )
    b.section(42, 194, "The same opening serves many frames")
    # Physical section, no vertical exaggeration implied.
    b.rect(42, 212, 556, 206, "#EEF0EA")
    for i, (s, c) in enumerate([("Sunward sheet", INK), ("Image film", INK), ("Diffuser", SEA)]):
        y = [276, 355, 369][i]
        b.text(55, y + 3, s, 9.4, "B", c)
    for i, x in enumerate([220, 312, 404, 496]):
        b.rect(x - 41, 273, 35, 5, INK)
        b.rect(x + 6, 273, 45, 5, INK)
        b.rect(x - 41, 352, 14, 5, INK)
        b.rect(x - 10, 352, 31, 5, INK)
        b.rect(x + 37, 352, 14, 5, INK)
    b.rect(179, 365, 368, 7, SEA)
    for j, x in enumerate([220, 312, 404, 496]):
        b.line(x - 20, 230, x + 34, 364, BURN, 1.8)
        b.line(x + 11, 230, x - 21, 364, BLUE, 1.8)
        b.dot(x + 34, 365, 3.1, BURN)
        b.dot(x - 21, 365, 3.1, BLUE)
    b.line(558, 279, 558, 351, DIM, 0.7)
    for y in [279, 351]:
        b.rule(y, 554, 562, DIM)
    b.text(568, 319, "z", 10.5, "I", DIM)
    b.text(
        179, 398, "Two directions shown together for comparison. Schematic section.", 9, "R", MUTED
    )
    b.section(42, 455, "A direction is an address", 257)
    b.paragraph(
        42,
        480,
        252,
        "Each pixel on the rear film contains a grid of printable tiles. A square hole in the front sheet sends a bright spot across the grid. The local Sun direction sets the spot position. The pattern beneath it sets how much of that light passes.",
        10.8,
        15.6,
        end=598,
    )
    b.section(330, 455, "A city is a schedule", 268)
    b.paragraph(
        330,
        480,
        262,
        "The compiler takes coordinates, dates and original frames. It computes a solar path for each location, tests for conflicts and writes a single film pair. A common tilt is allowed. Each installed copy has the same geometry and orientation.",
        10.8,
        15.6,
        end=598,
    )
    b.rule(611)
    b.section(42, 640, "The constraint that matters")
    b.paragraph(
        42,
        665,
        552,
        "Identical incident light produces identical output. Two places can share an address, and the grid can repeat it. This limits privacy and rules out some combinations before any optimization. No powered clock, electronics or moving parts are required by the object.",
        11.1,
        15.5,
        end=719,
    )
    b.text(42, 746, "Prior work", 9.2, "B", MUTED)
    b.link(
        113,
        746,
        "Scharstein et al. · Digital sundial",
        "https://patents.google.com/patent/US5590093A/en",
    )
    b.link(
        310,
        746,
        "Baran et al. · Manufacturing Layered Attenuators",
        "https://cgl.ethz.ch/publications/papers/paperBar12.php",
    )


def original(b):
    b.page(
        "02   /   Original file",
        "The equinox claim holds",
        "The historical Sunpost.html places three small apertures behind each 8 mm pixel. A second renderer integrated the exported windows at the 16 center times.",
    )
    facts = [
        ("16 / 16", "intact at equinox"),
        ("1.362 mm", "row separation"),
        ("0.5625%", "open aperture area"),
    ]
    for i, (number, label) in enumerate(facts):
        x = 42 + 190 * i
        b.text(x, 211, number, 22.8, "B", BURN)
        b.text(x, 231, label, 10.3, "R", DIM)
    b.rule(249)
    b.section(42, 276, "How many frames remain intact?")
    b.text(
        42,
        296,
        "All 576 bits must agree at the scheduled hour angle. Each column is one tested day.",
        10,
        "R",
        MUTED,
    )
    entries = data("studies/season.json")["comparison"]
    for i, entry in enumerate(entries):
        x = 127 + i * 27.5
        b.text(x + 11, 323, str(20 + entry["offset"]), 9, "R", MUTED, "center")
        for j, key in enumerate(["original", "compiled"]):
            n = entry[key]["exact_frames"]
            color = INK if n == 16 else RULE
            if j and n == 16:
                color = SEA
            y = 334 + j * 40
            b.rect(x, y, 23, 31, color)
            b.text(x + 11.5, y + 19, n, 9.5, "B", WHITE if n == 16 else DIM, "center")
            if j and entry["fit_day"]:
                b.dot(x + 11.5, y + 39, 2.4, BURN)
    b.text(42, 323, "MAR 2027", 8.8, "B", MUTED)
    b.text(42, 353, "Original", 10, "B")
    b.text(42, 393, "Recompiled", 10, "B")
    b.dot(50, 435, 2.5, BURN)
    b.text(
        60,
        438,
        "Seven training days for the new masks. The other ten days were held out.",
        9.5,
        "R",
        DIM,
    )
    b.section(42, 482, "Geometry", 252)
    b.paragraph(
        42,
        507,
        250,
        "The audit found 6,129 clear windows and 1,728 rear apertures. A spherical-disk integral replaced the original 97 rays. Across seven settings the maximum difference was 0.00116 of open-hole flux. At two degrees of declination, only 12 frames remain intact.",
        10.7,
        15.5,
        end=624,
    )
    b.section(332, 482, "A wider interval", 258)
    b.paragraph(
        332,
        507,
        261,
        "The same flight was recompiled for a new common tilt and 12 mm gap. It clears the binary threshold on 13 days, up from 10. Requiring 3 to 1 contrast and at most 10% average class error leaves 11 days, March 15 through 25.",
        10.7,
        15.5,
        end=624,
    )
    b.tip(
        650,
        "Why this comparison needs care",
        "The trial changes the mount, the fill fraction and the optical solver. Its new fill is only 0.151%. It assumes 60 lux on the viewer side. The original run tests geometric thresholds. Brightness superiority would require a matched physical test. See docs/original.md.",
    )


def addresses(b):
    b.page(
        "03   /   Geometry",
        "Where the Sun lands",
        "Here is a single 3.2 mm pixel on the Atlantic pair. Its edges wrap because light can arrive from the next hole. Every image pixel uses the same map.",
    )
    d = edition("atlantic")
    p = d.plate
    q, mu = p.mount.project(d.job.vectors)
    positions = p.phase(q) / p.pitch
    x, y, size = 42, 192, 292
    b.rect(x, y, size, size, NIGHT)
    for j in range(33):
        t = j * size / 32
        b.rule(y + t, x, x + size, DARKRULE, 0.37)
        b.line(x + t, y, x + t, y + size, DARKRULE, 0.37)
    swatches = [GOLD, "#6EDACF", "#BBBBFF"]
    for j, pos in enumerate(positions):
        u, v = x + pos[0] * size, y + pos[1] * size
        block = j // 7
        side = size * p.aperture / p.pitch
        b.c.saveState()
        path = b.c.beginPath()
        path.rect(x, HEIGHT - y - size, size, size)
        b.c.clipPath(path, stroke=0, fill=0)
        for dx in [-size, 0, size]:
            for dy in [-size, 0, size]:
                if (
                    abs(u + dx - x - size / 2) > size / 2 + side / 2
                    or abs(v + dy - y - size / 2) > size / 2 + side / 2
                ):
                    continue
                b.rect(u + dx - side / 2, v + dy - side / 2, side, side, swatches[block])
                b.text(u + dx, v + dy + 3.4, str(j % 7 + 1), 9, "B", NIGHT, "center")
        b.c.restoreState()
    b.text(x, 504, "Square marks show geometric footprints before blur.", 9.4, "R", MUTED)
    b.section(362, 205, "One pass per city", 236)
    for i, row in enumerate(
        [("Reykjavík", "Sounding"), ("Lisbon", "Under sail"), ("Dakar", "Homeward")]
    ):
        b.rect(362, 224 + 34 * i, 13, 13, NIGHT)
        b.rect(365, 227 + 34 * i, 7, 7, swatches[i])
        b.text(384, 235 + 34 * i, row[0], 10.3, "B")
        b.text(598, 235 + 34 * i, row[1], 9.5, "R", DIM, "right")
    b.paragraph(
        362,
        340,
        231,
        "Numbers run from 1 to 7 at twelve-minute intervals. For each pixel, clear the tiles that should pass light as these spots move across the mask.",
        10.6,
        15,
        end=418,
    )
    b.paragraph(
        362,
        438,
        232,
        "The slot repeats every pitch. Keep the duplicate fragments at the opposite edges when a spot crosses a seam.",
        10.6,
        15,
        end=507,
    )
    b.rule(532)
    b.section(42, 562, "How the address is computed")
    b.paragraph(
        42,
        587,
        544,
        "Convert the dated Sun direction into components pointing right, down and toward the front of the plate. Negate each sideways component and divide by the front component. Multiply these travel slopes by the air gap, add the pupil center, then take the remainder after dividing by the pitch.",
        10.9,
        15.2,
        end=649,
    )
    b.paragraph(
        42,
        677,
        545,
        "An independent solar algorithm was compared at 8,165 daylight samples across twelve sites. Median direction difference was 0.00247°. The largest was 0.00697°. Both calculations use the same atmospheric and clock assumptions.",
        10.8,
        15.1,
        end=724,
    )
    b.link(42, 748, "Reda & Andreas · Solar Position Algorithm", "https://midcdmz.nlr.gov/spa/")
    b.link(
        309,
        748,
        "pvlib 0.13.1 · reference implementation",
        "https://github.com/pvlib/pvlib-python/blob/v0.13.1/pvlib/spa.py",
    )


def optimization(b):
    b.page(
        "04   /   Geometry search",
        "What a bigger hole buys",
        "Hold the rear Atlantic film and the 10 mm gap fixed. A wider hole admits more light. Beyond a point it illuminates the wrong addresses as well.",
    )
    rows = data("studies/capacity.json")["apertures"]
    for col, (name, field, top, ref, scale, c) in enumerate(
        [
            ("Lowest contrast", "contrast", 10, 4, 1, SEA),
            ("Worst class error, %", "error", 50, 10, 100, BURN),
        ]
    ):
        x = 70 + 285 * col
        b.section(x - 28, 200, name)
        y = 228
        w = 232
        h = 163
        for level in range(0, top + 1, top // 5):
            y0 = y + h * (1 - level / top)
            b.rule(y0, x, x + w, c=RULE)
            b.text(x - 9, y0 + 3, level, 8.8, "R", MUTED, "right")
        for u in [0, 0.2, 0.4, 0.6, 0.8]:
            b.text(x + u * w / 0.8, y + h + 16, round(u, 1), 9.1, "R", DIM, "center")
        b.text(x + w / 2, y + h + 35, "Opening width in mm", 9.3, "R", DIM, "center")
        pts = [(x + r["width_mm"] / 0.8 * w, y + h * (1 - scale * r[field] / top)) for r in rows]
        b.path(pts, c, 1.6)
        for pos in pts:
            b.dot(*pos, 2.25, c)
        i = next(i for i, r in enumerate(rows) if r["width_mm"] == 0.32)
        u, v = pts[i]
        b.dot(u, v, 4.7, GOLD, INK)
        b.text(u, v - 11, f"{rows[i][field] * scale:.2f}", 9.5, "B", INK, "center")
        b.c.setDash(3, 3)
        b.rule(y + h * (1 - ref / top), x, x + w, c=MUTED, w=0.8)
        b.c.setDash()
    b.dot(46, 456, 3.8, GOLD, INK)
    b.text(59, 459, "Chosen 0.32 mm", 9.5, "B")
    b.text(
        179,
        459,
        "Dashed lines show the 4 to 1 contrast and 10% class-error requirements.",
        9.3,
        "R",
        DIM,
    )
    b.section(42, 504, "Why the marked choice is smaller than the contrast peak")
    b.paragraph(
        42,
        529,
        550,
        "At 0.50 mm the ratio rises to 9.75, but the average error in the weakest class exceeds 12%. Even at 0.44 mm the simple decoder certifies only 20 independent frames. At 0.32 mm all 21 are certified. This sweep uses the assembly prior at the exact instants, with no extra time averaging.",
        10.9,
        15.7,
        end=598,
    )
    b.tip(
        619,
        "The search",
        "The initial pass ranked 2,045 geometries using a blur and spacing estimate. Thirty were tested with diffraction. Three finalists got a higher frequency cutoff. A separate direction search produced the bright variant with 7.98 to 1 nominal contrast. This is a finite search. The selected plate has no claim to global optimality.",
    )
    b.text(
        42,
        745,
        "Data    studies/capacity.json    /    studies/packing.json    /    editions/atlantic/report.json",
        9,
        "R",
        MUTED,
    )


def diffraction(b):
    b.page(
        "05   /   Independent simulation",
        "A second way to follow the light",
        "The compiler integrates a finite solar disk and a three-color approximation of visible light. The reference solver propagates a complex wave for every sampled ray.",
    )
    d = edition("letter")
    p = d.plate
    H = d.H[10].reshape(p.cells, p.cells)
    mask = d.mask.patterns[d.mask.index[15, 29]].reshape(p.cells, p.cells)
    for i, (a, s) in enumerate(
        [
            (H / H.max(), "Incident light"),
            (mask, "Rear code"),
            (mask * H / H.max(), "Transmitted light"),
        ]
    ):
        x = 42 + i * 190
        b.image(amber(a, grid=10), x, 192, 174, 174)
        b.text(x, 385, s, 10.6, "B")
    b.text(
        42,
        407,
        "Lisbon at 13:01 UTC    /    row 16, column 30    /    both light maps use the same incident peak",
        9.3,
        "R",
        MUTED,
    )
    b.rule(428)
    b.section(42, 458, "Fast model", 240)
    b.paragraph(
        42,
        482,
        254,
        "The front grid makes the entrance pupil predictable. A finite-distance diffraction calculation integrates its intensity over square tiles. The source radius changes with date. Oblique rays make the projected disk elliptical.",
        10.7,
        15.5,
        end=595,
    )
    b.section(332, 458, "Independent calculation", 263)
    b.paragraph(
        332,
        482,
        261,
        "A periodic wave solver keeps interference between pupils and the full square-root propagation phase. It samples the solar cap, squares the fields and combines the intensities at 460, 550 and 620 nm.",
        10.7,
        15.5,
        end=595,
    )
    b.rule(602)
    b.text(42, 644, "0.00510", 22, "B", BURN)
    b.text(42, 665, "fraction of light", 9.3, "B", MUTED)
    b.paragraph(
        197,
        627,
        398,
        "Upper rounding of the largest response difference among the three refined Atlantic cases. Those runs used 768 × 768 samples per period and 100 directions per wavelength. This comparison checks two ideal solvers. Both omit surface roughness and internal reflections.",
        10.5,
        15,
        end=716,
    )
    b.link(
        42,
        747,
        "TU Delft · angular spectrum",
        "https://interactivetextbooks.tudelft.nl/interactive-optics/content/Chap6_Diffraction/DiffractiveOptics_2022_01Clean.html",
    )
    b.link(
        247,
        747,
        "NIST · rectangular aperture diffraction",
        "https://www.nist.gov/publications/algorithms-fresnel-diffraction-rectangular-and-circular-apertures",
    )


def relay(b):
    b.page(
        "06   /   Playback",
        "Six cities on a level card",
        "Five frames each. One horizontal plate and one true-north reference. Each copy plays near its own solar noon on 20 March 2027. The clocks below are local.",
        True,
    )
    d = edition("relay")
    for i, event in enumerate(d.job.events[2::5]):
        x = 42 + (i % 3) * 190
        y = 193 + 156 * (i // 3)
        b.text(x, y, event.site.name, 11.6, "B", WHITE)
        b.text(x + 174, y, event.local[11:16], 10.1, "R", GOLD, "right")
        b.picture("relay", i * 5 + 2, x, y + 11, 174)
        b.text(x, y + 135, event.label, 9.6, "R", LIGHT)
    b.rule(508, c=DARKRULE)
    b.section(42, 541, "A clean frame can hide a dark transition", 530, WHITE)
    b.paragraph(
        42,
        567,
        533,
        "When a detail stays white in neighboring images, its light should persist between them. With short training windows the worst sampled mean loss across these pixels reached 59.5%. Including samples 225 seconds before and after each frame brought it to 1.74%.",
        11.4,
        16.3,
        LIGHT,
        end=636,
    )
    b.paragraph(
        42,
        662,
        539,
        "The 30 scheduled images passed. In 390 one-minute readings, including the scheduled centers, the nearest target stayed on the right track and visited the frames in order. All 256 perturbed builds preserved the binary readings. One missed the stricter quality target.",
        10.8,
        15.9,
        LIGHT,
        end=726,
    )
    b.text(
        42,
        750,
        "Data    studies/motion/relay.json    /    studies/relay-playback.json    /    studies/assembly/relay.json",
        9,
        "R",
        LIGHT,
    )


def lighting(b):
    b.page(
        "07   /   Illumination",
        "A fourth picture in the sky",
        "A direct beam sees a particular group of tiles. A broad diffuse sky sees the average open area. The encoder can give those two observations different jobs.",
    )
    b.picture("letter", 10, 42, 190, 266)
    b.picture("letter", 0, 332, 190, 266, True)
    b.text(42, 378, "Lisbon in direct sun", 11, "B")
    b.text(332, 378, "The common image", 11, "B")
    b.text(42, 397, "80,000 lx direct normal   /   130 lx viewer", 9.2, "R", DIM)
    b.text(332, 397, "18,000 lx diffuse   /   25 lx viewer", 9.2, "R", DIM)
    b.paragraph(
        42,
        432,
        552,
        "Sort the 1,024 possible openings in each pixel by their benefit to the sunny movie. Choose a count that draws the diffuse picture, then adjust it to keep direct errors below the allowed ceiling. The three reels share a single rear print.",
        11,
        15.9,
        end=489,
    )
    b.table(
        42,
        510,
        [224, 112, 110, 110],
        ["Reading", "Mean ratio", "Viewer lx", "Peak cd/m²"],
        [
            [
                "Reykjavík at 13:01",
                f"{edition('letter').stats['frames'][3]['contrast']:.2f}",
                "130",
                f"{levels('letter')[3].max():.1f}",
            ],
            [
                "Lisbon at 13:01",
                f"{edition('letter').stats['frames'][10]['contrast']:.2f}",
                "130",
                f"{levels('letter')[10].max():.1f}",
            ],
            [
                "Dakar at 13:01",
                f"{edition('letter').stats['frames'][17]['contrast']:.2f}",
                "130",
                f"{levels('letter')[17].max():.1f}",
            ],
            ["Overcast, same everywhere", "2.19", "25", "16.9"],
        ],
        row=24.5,
        highlight=[4],
    )
    b.tip(
        660,
        "A separate exposure",
        "Cloud and sun have different display scales here. The cloud prediction assumes a full unobstructed overcast sky with no direct beam. The dimmest white in the plane is only 1.18 times the brightest dark pixel. Patchy clouds, buildings and room light could erase it.",
    )


LABELS = [
    ("letter", "Sun and cloud"),
    ("relay", "Six stops"),
    ("postmarks", "Postmarks"),
    ("atlantic", "Clear Atlantic"),
    ("bright", "Brighter Atlantic"),
    ("gallery", "Gallery"),
    ("postcard", "Air and water"),
    ("calendar", "Seasons"),
    ("duplex", "Lighthouse"),
]


def builds(b):
    b.page(
        "08   /   Assembly",
        "What survives assembly error?",
        "Each row represents simulated copies of one two-mask design. Pointing, gap, registration and print errors stay fixed while a copy plays through every scheduled center.",
    )
    rows = []
    for key, label in LABELS:
        rec = data("studies/assembly/" + key + ".json")
        bit = sum(q["wrong_pixels"] == 0 for q in rec["trials"])
        low, high = rec["interval"]
        rows.append(
            [
                label,
                str(rec["count"]),
                str(bit),
                str(rec["passed"]),
                f"{low * 100:.1f}–{high * 100:.1f}%",
            ]
        )
    b.table(
        42,
        183,
        [159, 72, 91, 88, 146],
        ["Film", "Trials", "All bits", "Pass", "95% interval for pass"],
        rows,
        row=22,
        highlight=[2, 3, 9],
    )
    b.paragraph(
        42,
        426,
        550,
        "All bits counts complete builds with every direct reading on the desired side of one half. Pass requires at most 10% worst class-mean error and at least 4 to 1 class contrast. Air and water and Seasons use 12% and 3 to 1. The Wilson intervals describe sampling error under the assumed distributions.",
        10.7,
        15.3,
        end=495,
    )
    b.rule(513)
    b.section(42, 544, "One trial, ten perturbations")
    b.paragraph(
        42,
        568,
        548,
        "Most designs use 35 µm registration error per axis, 60 µm gap error, 12 µm opening-width error and 0.10° pointing error per axis as standard deviations. Common roll, rear edge bias, differential scale and relative twist complete the model. The postcard assumes a coarser process.",
        10.8,
        15.6,
        end=641,
    )
    b.tip(
        659,
        "A forecast conditional on its inputs",
        "These fractions are simulation outcomes. No acceptance sample of manufactured copies exists. The stress test omits curl, random pinholes and several other production defects. A binary threshold can pass even when the display looks too dim.",
    )


def capacity(b):
    b.page(
        "09   /   Capacity",
        "How fast can a picture change?",
        "Require one pixel to go from dark to bright. The white region is shared by the two apparent solar disks. Only the light outside that region can distinguish them.",
    )
    for k, (ratio, tag, detail) in enumerate(
        [
            (0.0, "Same direction", "At least 50% error"),
            (0.687, "Partly overlapping", "About 10% error floor"),
            (1.13, "Separate disks", "No disk-overlap veto"),
        ]
    ):
        x = 129 + k * 189
        b.rect(x - 87, 191, 174, 120, NIGHT)
        gap = ratio * 71
        b.dot(x - gap / 2, 251, 35.5, "#258382")
        b.dot(x + gap / 2, 251, 35.5, GOLD)
        b.c.saveState()
        common = b.c.beginPath()
        common.circle(x - gap / 2, HEIGHT - 251, 35.5)
        b.c.clipPath(common, stroke=0, fill=0)
        b.dot(x + gap / 2, 251, 35.5, WHITE)
        b.c.restoreState()
        b.text(x, 334, tag, 10.7, "B", INK, "center")
        b.text(x, 352, detail, 9.5, "R", DIM, "center")
    b.paragraph(
        42,
        387,
        552,
        "The largest possible difference in normalized transmission is the total variation distance between the incoming disks. It equals half the integral of their absolute difference. To reach error at most e at both ends, that distance must be at least 1 – 2e.",
        10.9,
        15.6,
        end=444,
    )
    raw = data("studies/capacity.json")["finite_source"]
    table = []
    for r in raw:
        if r["error"] in [0, 0.05, 0.10, 0.2]:
            table.append(
                [
                    f"{r['error']:.0%}",
                    f"{r['separation_deg']:.3f}°",
                    f"{r['equinox_min']:.2f} min",
                    f"{r['solstice_min']:.2f} min",
                ]
            )
    b.table(
        42,
        470,
        [135, 119, 148, 154],
        ["Allowed error", "Angle at least", "Equinox spacing", "Solstice spacing"],
        table,
        highlight=[3],
    )
    b.tip(
        621,
        "What this rules out",
        "These necessary spacings use a uniform 0.533° Sun, a bounded linear direct response and the apparent solar clock at one site. Optical blur and finite light can lengthen them. Smooth motion can be sampled more often. Without fixed geometry, signal budget and precision, a universal finite bit count has no meaning.",
    )
    b.text(
        42,
        747,
        "Derivation    docs/capacity.md    /    numerical thresholds    studies/capacity.json",
        9.2,
        "R",
        MUTED,
    )


def frontier(b):
    b.page(
        "10   /   A sharp limit",
        "Exactly 27 independent frames",
        "Fix the Atlantic front sheet, 32 × 32 rear tiles per image pixel, the dated sites, the modeled assembly spread and a 10% direct error budget. Use no extra hold window.",
        True,
    )
    b.text(
        42, 193, "THREE SITES    /    73 ONE-MINUTE SAMPLES EACH    /    21 JUNE 2027", 9, "B", GOLD
    )
    for j, s in enumerate(["Reykjavík", "Lisbon", "Dakar"]):
        y = 234 + j * 32
        b.text(42, y + 3, s, 10.6, "B", WHITE)
        for i in range(73):
            x = 137 + 6.32 * i
            b.dot(x, y, 3.3 if not i % 9 else 1.55, GOLD if not i % 9 else "#69767D")
    for i in range(9):
        x = 137 + 6.32 * 9 * i
        b.text(x, 328, edition("postmarks").job.events[i].utc[11:16], 8.1, "R", LIGHT, "center")
    b.text(42, 328, "UTC", 8.2, "B", LIGHT)
    for j in range(3):
        b.picture("postmarks", j * 9 + 4, 42 + j * 190, 351, 174)
    b.text(
        42,
        483,
        "The same front sheet with the Postmarks rear film, sampled at 13:01 UTC.",
        9.6,
        "R",
        LIGHT,
    )
    b.rule(510, c=DARKRULE)
    b.section(42, 539, "Take every ninth minute", 540, WHITE)
    b.paragraph(
        42,
        565,
        545,
        "Assign each tile to one of the 27 selected events. Each event retains at least 90.14% of its direct power on its own tiles. Printing each owner’s requested bit works for any binary sequence. The 1,440 pixels carry 38,880 independent source bits.",
        11.2,
        16,
        LIGHT,
        end=630,
    )
    b.paragraph(
        42,
        660,
        544,
        "The dots show 219 candidates. The amber selection reaches the limit. To add even one more independent exposure, one of the three cities would need ten. The next page shows how every ten-set was excluded.",
        11.2,
        16,
        LIGHT,
        end=721,
    )
    b.text(
        42,
        750,
        "Scope    fixed numerical matrices at three cutoffs    /    proof and definitions in docs/grid-proof.md",
        9,
        "R",
        LIGHT,
    )


def proof(b):
    b.page(
        "11   /   A sharp limit",
        "Ruling out a 28th exposure",
        "Any independently programmable selection must admit an alternating word at one pixel. We ruled out that word for every choice of ten times in each city.",
    )
    stages = [
        (
            "01",
            "Exclude short gaps",
            "Every pair less than seven minutes apart shares more light than the two error budgets allow. Spaced ten-sets are exactly the choices of ten distinct positions from nineteen after subtracting six minutes per step.",
        ),
        (
            "02",
            "Carry the remaining budget",
            "Split each row’s tiles into left and right sets. If preceding demands already consume some error on the left, less remains for the next neighbor. Carry this lower bound along the whole path.",
        ),
        (
            "03",
            "Check the remaining binary choices",
            "Weight each demand and add the cheaper mismatch cost per tile. When this fails to rule out a fractional solution, fix a tile to opaque and to clear in separate branches. Verify both cases. Two levels of branching suffice here.",
        ),
    ]
    for i, (number, title, body) in enumerate(stages):
        y = 194 + i * 99
        b.text(42, y, number, 13.6, "B", BURN)
        b.section(85, y, title, 504)
        b.paragraph(85, y + 22, 510, body, 10.35, 14.6, end=y + 71)
    b.table(
        42,
        486,
        [126, 111, 114, 92, 113],
        ["Site", "After spacing", "After step 2", "Branch cases", "Leaves"],
        [
            ["Reykjavík", "92,378", "212", "7", "221"],
            ["Lisbon", "92,378", "0", "0", "0"],
            ["Dakar", "92,378", "132", "1", "133"],
        ],
        row=25,
    )
    b.rule(613)
    b.section(42, 642, "How close was the result?")
    b.paragraph(
        42,
        665,
        550,
        "The weakest decisive leaf required about 10.0054% error. A small model change could reverse this bound. A second checker reconstructed the paths and integer inequalities at three resolutions. Rattle checked 14,688 comparison records. Python built the sums and established the branch coverage.",
        10.6,
        15.5,
        end=724,
    )
    b.text(
        42,
        748,
        "Certificate    studies/frontier.json    /    independent replay    tools/check_frontier.py",
        9.2,
        "R",
        MUTED,
    )


def atlas(b):
    b.page(
        "12   /   Repeats",
        "Who else can see the image?",
        "At the Lisbon appointment at 13:01 UTC, fifteen other coordinates put the spot at the same position within a pixel. Blur and brightness can still differ.",
    )
    x0, y0, w, h = 42, 183, 556, 260

    def mappt(lon, lat):
        return x0 + (lon + 104) * w / 186, y0 + (82 - lat) * h / 88

    b.rect(x0, y0, w, h, NIGHT)
    b.c.saveState()
    clip = b.c.beginPath()
    clip.rect(x0, HEIGHT - y0 - h, w, h)
    b.c.clipPath(clip, stroke=0, fill=0)
    for lon in range(-90, 81, 15):
        x = mappt(lon, 0)[0]
        b.line(x, y0, x, y0 + h, DARKRULE, 0.55)
    for lat in range(0, 76, 15):
        y = mappt(0, lat)[1]
        b.rule(y, x0, x0 + w, DARKRULE, 0.55)
    for poly in data("src/sunpost/land.json")["polygons"]:
        for ring in poly:
            b.path([mappt(x, y) for x, y in ring], w=0, fill="#3F5057")
    alt = data("editions/filter/gate.json")
    for loc in alt["locations"]:
        if loc["event"] != 11:
            continue
        x, y = mappt(loc["lon"], loc["lat"])
        b.dot(x, y, 4, NIGHT, WHITE)
    x, y = mappt(-9.1393, 38.7223)
    b.dot(x, y, 4.5, GOLD, NIGHT)
    b.line(x + 3, y - 3, x + 27, y - 16, GOLD, 1)
    b.text(x + 31, y - 15, "Lisbon", 9.6, "B", GOLD)
    b.c.restoreState()
    b.text(
        42,
        465,
        "White rings mark calculated repeats, including at sea. Equirectangular crop.",
        9.4,
        "R",
        MUTED,
    )
    b.link(514, 465, "Natural Earth", "https://www.naturalearthdata.com/about/", size=8.7)
    b.section(42, 509, "A third film reduces some repeats")
    b.paragraph(
        42,
        534,
        548,
        "The optional filter is 2.5 mm behind the front apertures on the clear Atlantic design. It has a different period of recurrence in angle. Replaying all 21 appointments identifies 318 alternate site-time pairs at the same lattice phases. This count includes repeated geographies.",
        10.8,
        15.4,
        end=599,
    )
    for k, (v, s) in enumerate(
        [
            ("96.7%", "minimum intended flux"),
            ("240 / 318", "repeats below 10%"),
            ("85.0%", "strongest remaining repeat"),
        ]
    ):
        b.text(42 + 190 * k, 641, v, 21, "B", BURN)
        b.text(42 + 190 * k, 662, s, 9.2, "B", DIM)
    b.paragraph(
        42,
        696,
        545,
        "These fluxes use the ideal gate before film loss, with 75 intended path samples. A separate wave calculation checked the two propagation stages. An identical incoming field still produces the same reading. Never use the object as a privacy control.",
        10.6,
        15.5,
        end=748,
    )


def screen(b):
    b.page(
        "13   /   Close viewing",
        "The bright dot inside a pixel",
        "A plate can deliver the right average light and still look like a field of moving pinpoints. A removable array of square mirror cells spreads light within each pixel.",
    )
    d = edition("gallery")
    p = d.plate
    m = Mixer(5.25)
    K, _ = transport(p, m, images=56, order=10)
    a = contact(d, 10, (29, 15))
    v = exit_map(p, m, K, a)
    for k, (img, tag) in enumerate([(a, "Contact diffuser"), (v, "After a mirror cell")]):
        x = 42 + 285 * k
        b.image(amber(img, img.max(), grid=12), x, 185, 148)
        x += 159
        b.text(x, 203, tag, 9.4, "B")
        b.text(x, 241, f"{img.max() / img.mean():.2f}×", 16.6, "B", BURN)
        b.text(x, 258, "peak / mean", 9.1, "R", DIM)
        b.text(x, 294, f"{img.mean():.1f}", 14.6, "B", INK)
        b.text(x, 312, "mean cd/m²", 9.1, "R", DIM)
    b.text(
        42,
        355,
        "Gallery, Lisbon, row 16 column 30. Each map scales to its own peak. Room reflections excluded.",
        9.2,
        "R",
        MUTED,
    )
    b.rule(380)
    b.section(42, 408, "Keep the moving spot away from the walls")
    b.paragraph(
        42,
        434,
        550,
        "A cell adds a 5.25 mm long reflective well with a 3 mm clear square and a second diffusing screen. Fitting the wells to the original Atlantic geometry could leave only 34% of peak light between frames. Redesigning the angles and gap kept at least 98.3% over the sampled path.",
        10.9,
        15.5,
        end=497,
    )
    b.section(42, 539, "The shade is part of the design")
    record = data("studies/screen-stress.json")
    for i, (lux, value) in enumerate(zip(record["viewer_lux"], record["passing"])):
        y = 562 + i * 21
        b.text(42, y + 7, f"{lux} lx", 9.8, "B", DIM)
        b.rect(99, y, 224, 8, PALE)
        b.rect(99, y, value / 512 * 224, 8, SEA)
        b.text(362, y + 7, str(value), 9.6, "B", INK, "right")
    b.paragraph(
        390,
        571,
        207,
        "Simulated builds passing the contrast and error limits, out of 512. Each has a random grid offset up to 0.05 mm per axis. At 130 lux the cells can lose too much light. Aim for 90 lux or less at the viewer.",
        10.5,
        14.9,
        end=695,
    )
    b.link(42, 722, "Cheng & Chern · hollow light pipes", "https://doi.org/10.1364/JOSAA.23.000427")
    b.text(
        42,
        746,
        "Drawings    editions/screen   /   Fits the Gallery film only. The contact plate remains usable alone.",
        9.2,
        "R",
        MUTED,
    )


def make(b):
    b.page(
        "14   /   Fabrication",
        "Start with the small plate",
        "Air and water is the simplest test. Its 16 × 12 pixels use a coarse grid. It needs just two calibrated positives, a spacer, a fixed contact screen and a black hood.",
    )
    names = [
        ("postcard", "Air and water"),
        ("letter", "Letter"),
        ("relay", "Six stops"),
        ("duplex", "Lighthouse"),
        ("gallery", "Gallery"),
    ]
    rows = []
    for key, name in names:
        d = edition(key)
        p = d.plate
        h, w = d.job.targets.shape[1:]
        rows.append(
            [
                name,
                f"{w} × {h}",
                f"{p.pitch:g}",
                f"{p.aperture:.3f}",
                f"{p.gap:.3f}",
                f"{1000 * p.pitch / p.cells:.0f}",
            ]
        )
    b.table(
        42,
        181,
        [125, 79, 76, 91, 88, 97],
        ["Design", "Pixels", "Pitch mm", "Hole mm", "Gap mm", "Tile µm"],
        rows,
        row=25,
        highlight=[1],
    )
    b.text(
        42,
        353,
        "Hole gives the side of the square aperture. Gap is measured between ink surfaces.",
        9.5,
        "R",
        MUTED,
    )
    for k, (title, s) in enumerate(
        [
            (
                "Print at full scale",
                "Use both pages of the film PDF or the SVG positives. The rear print arrives mirrored. Flip it once from left to right to bring the two ink faces together across the air gap. Match crosses, corner marks and both scale bars. Measure clear transmission and black density on a sample.",
            ),
            (
                "Control the last 25 micrometres",
                "Put the code on the scattering surface if possible. The drawings allow only 0.025 mm of clear backing at index 1.5. In one Letter calculation a 1 mm backing moved enough light across seams to change a pixel by 0.616 of full scale. The thin backing changed it by about 0.008.",
            ),
            (
                "Lock the orientation",
                "The base drawing fixes the four seats. Use true north and local level at every site. Check the vector table when the plate is horizontal. Keep the front covered while setting up. Only expose a fixed, non-see-through diffuser inside the hood.",
            ),
        ]
    ):
        y = 393 + k * 101
        b.section(42, y, title)
        b.paragraph(42, y + 21, 548, s, 10.45, 14.5, end=y + 75)
    b.rule(680)
    b.text(42, 704, "Inspect only the diffusing screen.", 11.3, "B", BURN)
    b.paragraph(
        42,
        726,
        540,
        "Never look or aim a camera through the films at the Sun. These films offer no eye protection.",
        10.45,
        14.5,
    )
    b.link(42, 750, "NASA · viewing precautions", "https://science.nasa.gov/eclipses/safety/")


def bench(b):
    b.page(
        "15   /   Experiment",
        "How the design could fail",
        "A camera can brighten a dim pattern or hide direct light inside a bright room. A useful test needs controls for both. The package contains blank data sheets and two more positives.",
    )
    for i, (name, desc, c) in enumerate(
        [
            ("Code", "Actual data film", INK),
            ("Black", "No open tiles", INK),
            ("Clear", "Open rectangle", PALE),
        ]
    ):
        x = 42 + 190 * i
        b.rect(x, 181, 174, 117, INK)
        if i == 0:
            b.picture("postcard", 0, x + 19, 188, 136)
        else:
            b.rect(x + 19, 188, 136, 102, c)
        b.text(x, 323, name, 12.2, "B")
        b.text(x, 341, desc, 9.6, "R", MUTED)
    b.text(
        42,
        369,
        "Illustrative controls. Collect the same three measurements with the direct beam shaded.",
        9.5,
        "R",
        MUTED,
    )
    b.section(42, 407, "Subtract diffuse light before comparing pixels")
    b.paragraph(
        42,
        431,
        546,
        "At each appointment measure a whole pixel on each screen. Subtract its shaded value. Subtract the black control from both the code and clear signals. Divide the first by the second. The reducer then corrects for the finite opacity of the front film. Keep linear measurements and discard clipped exposures.",
        10.8,
        15.3,
        end=490,
    )
    b.rule(515)
    b.text(42, 558, "1,152", 24.5, "B", SEA)
    b.text(42, 581, "simulated readings", 10.2, "B")
    b.text(227, 558, "0", 24.5, "B", SEA)
    b.text(227, 581, "wrong target bits", 10.2, "B")
    b.text(411, 558, "342", 24.5, "B", BURN)
    b.text(411, 581, "wrong after a time shift", 10.2, "B")
    b.paragraph(
        42,
        616,
        545,
        "A synthetic replay recovered the input values to floating-point precision. Rotating the synthetic frame order exposed 342 mismatches. This exercises data reduction only. No readings from a fabricated display exist.",
        10.8,
        15.3,
        end=665,
    )
    b.tip(
        687,
        "First physical check",
        "Follow calibration/PROTOCOL.md. Record the measured light, geometry and raw images. Compare against a frozen prediction before making any adjustment.",
    )


def trust(b):
    b.page(
        "16   /   Evidence",
        "What the proofs establish",
        "Each layer has its own check. The optical model, digital decisions and mechanical fit can fail independently. Start with the part you want to test.",
    )
    blocks = [
        (
            "Physics",
            "The fast solver predicts how sunlight spreads over one pixel. A second solver propagates complex wave amplitudes through the front array. The two share a periodic aperture geometry. Neither measures scattering or sag on a real sheet.",
            "docs/optics.md    /    studies/coherent",
        ),
        (
            "Printed files",
            "A separate reader reconstructs each serialized positive. It checks the motif, front grid, rear reflection, printed dimensions and numerical output. The offline viewer carries the film, its model and the print files.",
            "studies/artifact-checks.json    /    tools/check_artifacts.py",
        ),
        (
            "Integer decisions",
            "Rattle verifies the comparison program down to a Linux executable. It checks the integer operations used to choose tiles and test margins. Python computes optical masses, supplies the questions and checks the replies. The grayscale solver uses a different objective.",
            "docs/proof.md    /    verification/sunpost-check",
        ),
        (
            "Mathematics",
            "Separate AnTT proofs cover finite-mass overlap, the owner construction and optimal binary decisions under their stated hypotheses. Python enumerates the paths in the 27-frame certificate. The integer checker tests its final comparisons.",
            "docs/grid-proof.md    /    theory/src/Lib.antt",
        ),
    ]
    for i, (title, s, r) in enumerate(blocks):
        y = 190 + i * 122
        b.rule(y - 15)
        b.section(42, y + 8, title)
        b.paragraph(42, y + 30, 552, s, 10.5, 14.5, end=y + 76)
        b.text(42, y + 93, r, 9.3, "B", SEA)
    b.rule(670)
    b.text(42, 700, "Open Sunpost.html for the simulator.", 13.1, "B", BURN)
    b.text(
        42,
        725,
        "The README links ten designs, the input format, build recipes, references and limits.",
        10.3,
    )
    b.link(
        42,
        750,
        "Rattle · upstream project and trust assumptions",
        "https://github.com/anthropics/rattle",
    )


def paired(b):
    b.page(
        "Paired film",
        "A bit and its inverse",
        "Can every sunny frame be changed without erasing a shared picture for cloudy days? Pairing openings makes the amount of clear film independent of the movies.",
        True,
    )
    d = edition("duplex")
    c = np.array(d.stats["duplex"]["mapping"]).reshape(52, 52)
    for i, (a, name) in enumerate(
        [(c < 0, "Sun off, cloud off"), (c > 0, "Sun on, cloud off"), (c >= 0, "Sun on, cloud on")]
    ):
        x = 42 + 190 * i
        b.image(amber(a.astype(float), grid=8), x, 180, 174)
        b.text(x, 377, name, 11.1, "B", WHITE)
        b.text(x, 395, f"{a.sum():,} open tiles", 10.4, "R", GOLD)
    b.paragraph(
        42,
        430,
        550,
        "Above, a single pixel has 2,704 tiles. Each date and city owns two equally sized groups, one open when its input is white, the other open when it is black. Flipping the entire movie swaps which group is open. The count does not change.",
        11.1,
        16,
        LIGHT,
        end=492,
    )
    b.rule(506, c=DARKRULE)
    for i, (num, label) in enumerate(
        [
            ("722", "tiles open for any movie"),
            ("1,260", "more controlled by cloud"),
            ("31,680", "independent bits per plate"),
        ]
    ):
        x = 42 + i * 190
        b.text(x, 552, num, 23, "B", WHITE)
        b.text(x, 575, label, 9.2, "B", LIGHT)
    b.section(42, 622, "Allow the other images to work against you", 550, WHITE)
    b.paragraph(
        42,
        648,
        552,
        "At one observation, sum the light from each part of a pair. The other movies can choose the dimmer part of every pair independently. Add those minima to the selected white group. That gives the weakest possible white. Flipping every bit gives the strongest black.",
        11,
        15.5,
        LIGHT,
        end=716,
    )
    b.text(
        42,
        750,
        "Try this    Studio.html    /    select a city, invert a frame and watch the clear count stay fixed.",
        9.5,
        "R",
        GOLD,
    )


def weather(b):
    b.page(
        "Weather",
        "When the lighthouse appears",
        "The paired plate in Lisbon at 13:01 UTC. Gradually reduce the contribution of the clear-sun lighting preset. A single pattern carries both the boat and the lighthouse.",
    )
    d = edition("duplex")
    C = np.array(d.stats["cloud"]["luminance"])
    D = levels("duplex")[10]
    for j, u in enumerate([1, 0.14, 0]):
        x = 42 + j * 190
        L = u * D + (1 - u) * C
        b.image(amber(L, L.max(), grid=10), x, 182, 174)
        b.text(x, 312, f"{u:.0%} sun", 10.7, "B")
        b.text(x + 174, 312, f"{L.max():.1f} cd/m²", 9.4, "R", MUTED, "right")
    b.text(
        42,
        335,
        "Each view uses its own peak. The diffuse image is considerably dimmer.",
        9.5,
        "R",
        MUTED,
    )
    b.section(42, 377, "Worst contrast over every possible replacement image")
    sample = data("studies/mixture.json")["quality"]["samples"]
    h, w = 144, 506
    for v in [0, 1, 2, 3, 4, 5, 6]:
        y = 551 - h * v / 6
        b.text(63, y + 3, str(v) + "×", 8.5, "R", MUTED, "right")
        b.rule(y, 71, 71 + w, c=INK if v == 1 else RULE)
    for j in range(6):
        x = 71 + w * j / 5
        b.text(x, 568, str(20 * j) + "%", 9.0, "R", DIM, "center")
    for key, col in [("sun_ratio", SEA), ("sky_ratio", BURN)]:
        b.path([(71 + w * r["sun_weight"], 551 - h * r[key] / 6) for r in sample], col, 2)
    b.text(74, 391, "Overcast picture", 9.2, "B", BURN)
    b.text(573, 391, "City picture", 9.2, "B", SEA, "right")
    b.text(325, 590, "Clear-sun weight in the lighting mix", 9.2, "B", MUTED, "center")
    b.paragraph(
        42,
        625,
        552,
        "Each point compares the least possible white and the strongest possible black in one exposure, then takes the worst event. Below 0.60% clear-sun weight, the overcast picture keeps at least 1.85 to 1. Above 71.57%, city frames keep at least 4 to 1. The artist can deliberately design for the region in between.",
        10.9,
        15.4,
        end=689,
    )
    b.paragraph(
        42,
        714,
        550,
        "The endpoints assume 10 and 15 lux at the viewer. This is a blend of light fields. It does not estimate local cloud cover. See docs/weather.md.",
        9.8,
        14.4,
        MUTED,
        end=750,
    )


def sensitivity(b):
    b.page(
        "Robustness",
        "Does the rim of the Sun matter?",
        "The edge of the solar disk is dimmer than its center. How much does the answer depend on this and on the position of the Sun?",
    )
    from solar_shape import coefficients

    c = coefficients(550.0)
    a = np.linspace(-1.10, 1.10, 401)
    dist = a[:, None] ** 2 + a[None, :] ** 2
    mu = np.sqrt(np.maximum(1 - dist, 0.0))
    one = (dist <= 1.0).astype(float)
    two = np.polynomial.Polynomial(c)(mu) * one
    for j, (L, text) in enumerate([(one, "Uniform"), (two, "Darkened rim")]):
        x = 42 + 151 * j
        b.image(amber(L), x, 182, 139)
        b.text(x, 342, text, 10.2, "B")
    b.section(350, 195, "Change the source")
    b.paragraph(
        350,
        217,
        246,
        "The illustration is at 550 nm. We interpolated two measured solar profiles across three bands and changed the solar position algorithm. The minimum input separation at 10% error fell from 0.366° to 0.344°.",
        10.6,
        15.3,
        end=340,
    )
    b.section(42, 388, "Repeat the complete minute-grid check")
    b.table(
        42,
        406,
        [190, 118, 116, 132],
        ["Model", "Surviving sets", "Worst hit", "Smallest floor"],
        [
            ["Original, uniform disk", "344", "90.141%", "10.00541%"],
            ["SPA, uniform disk", "344", "90.055%", "10.00169%"],
            ["SPA, darkened rim", "603", "90.159%", "10.00028%"],
        ],
        row=26,
        highlight=[3],
        size=10.2,
    )
    b.paragraph(
        42,
        537,
        548,
        "SPA is the reference Solar Position Algorithm. Both cases kept the same 27 positions. New paths survived the first two exclusion steps, so new inequalities had to be checked. Both still ruled out 28 positions. The last margin is tiny. All three results describe fixed numerical models.",
        10.7,
        15.5,
        end=604,
    )
    b.rule(622)
    b.text(42, 660, "213,312", 21, "B", BURN)
    b.text(42, 678, "binary pixel readings", 9.3, "B", MUTED)
    b.paragraph(
        207,
        649,
        386,
        "The second wave solver covered 177 appointments on ten designs. No binary pixel crossed to the wrong side of the threshold. All three grayscale frames also passed their own error targets.",
        10.5,
        15,
        end=709,
    )
    b.link(
        42,
        745,
        "Neckel & Labs · 1994 measurements",
        "https://articles.adsabs.harvard.edu/pdf/1994SoPh..153...91N#page=8",
    )
    b.text(598, 745, "Check    docs/solar-shape.md", 9.4, "R", MUTED, "right")


def shifts(b):
    b.page(
        "Alignment",
        "How far can the films slip?",
        "Imagine sliding one film over the other in any direction while every other parameter stays fixed. For what square of translations will all possible movies still work?",
    )
    rows = data("studies/registration.json")["rows"]
    clock = data("studies/registration-clock.json")["rows"]
    x0, y0, w, h = 79, 199, 498, 204
    for v in [50, 60, 70, 80, 90, 100]:
        y = y0 + h * (100 - v) / 50
        b.text(69, y + 3, f"{v}%", 8.9, "R", DIM, "right")
        b.rule(y, x0, x0 + w, c=INK if v == 90 else RULE)
    for j in range(6):
        b.text(x0 + j * w / 5, 423, str(20 * j), 9.2, "R", MUTED, "center")
    for label, x, values, color in [("Lighthouse", 330, rows, SEA), ("Postmarks", 84, clock, BURN)]:
        b.text(x, 180, label, 10.0, "B", color)
        pts = [(x0 + v["shift_mm"] * 10 * w, y0 + 2 * h * (1 - v["hit_lower"])) for v in values]
        b.path(pts, color, 2.1)
        last = max(i for i, r in enumerate(values) if r["hit_lower"] >= 0.9)
        m, n = pts[last]
        b.dot(m, n, 4.2, GOLD, INK)
        b.text(
            m,
            n + (20 if label == "Postmarks" else -13),
            f"{int(round(values[last]['shift_mm'] * 1000))} µm",
            9.5,
            "B",
            INK,
            "center",
        )
    b.text(328, 446, "Maximum displacement on each axis in micrometres", 9.5, "B", DIM, "center")
    b.paragraph(
        42,
        477,
        542,
        "Curves give a lower estimate of the power on an event’s own tiles, across all shifts in the square. Each marked point is the last tested square above the 90% requirement.",
        10.3,
        14.9,
        end=526,
    )
    b.section(42, 556, "Find an image that fails")
    b.paragraph(
        42,
        580,
        548,
        "At frame centers the first Lighthouse code tolerates 52 µm per axis. Move 54 µm right and down, and an adverse image in Lisbon gets only 89.92% of the direct light it needs for full white. For Postmarks the corresponding bracket is 12 to 14 µm. Both failing inputs are included.",
        10.7,
        15.4,
        end=638,
    )
    b.tip(
        661,
        "Between samples",
        "The calculation includes all supported intensity harmonics of the model. A bound on the second derivatives allows for shifts between grid points. The computation uses floating point. Other defects, changes in tilt and receiver blur can move the limit. See docs/alignment.md.",
    )


def gauges(b):
    b.page(
        "Commissioning",
        "Turn the spare border into a gauge",
        "An alignment version of the first Lighthouse print preserves every image tile. Its extra sixteen windows make eight pairs. A centered test beam lights both halves of a pair equally.",
    )
    d = edition("duplex")
    marks = data("alignment/gauge.json")["marks"]
    w, h = 272.6, 184.4
    scale = 314 / w
    x, y = 42, 189
    b.rect(x, y, 314, h * scale, NIGHT)
    b.image(
        amber(levels("duplex")[10], meter(d, False), grid=10),
        x + 18.7 * scale,
        y + 18.7 * scale,
        235.2 * scale,
    )
    for m in marks:
        a, r, c, e = m["window"]
        b.rect(x + a * scale, y + r * scale, c * scale, e * scale, GOLD)
    b.text(42, 422, "Diffuser side. Cover the border after alignment.", 9.4, "R", MUTED)
    b.text(379, 199, "Horizontal pair", 11, "B")
    b.rect(378, 214, 220, 100, "#29353A")
    for i in range(2):
        a = 437 + 102 * i
        b.rect(a - 37 if i == 0 else a, 226, 37, 76, WHITE)
        b.dot(a + 6, 264, 12, GOLD, INK)
    b.text(433, 333, "Less", 9.3, "B", DIM, "center")
    b.text(543, 333, "More", 9.3, "B", DIM, "center")
    b.paragraph(
        378,
        361,
        215,
        "If the front slides right, the right half passes more light. Opposite readings reveal its displacement.",
        10.3,
        14.5,
        end=417,
    )
    g = data("studies/gauge-trials.json")
    b.rule(447)
    for ix, (a, v, c) in enumerate(
        [("Before correction", g["pre"], MUTED), ("After correction", g["post"], SEA)]
    ):
        y = 474 + 32 * ix
        b.text(42, y + 5, a, 10.5, "B", DIM)
        b.rect(186, y - 4, 317, 12, PALE)
        b.rect(186, y - 4, 317 * v / g["count"], 12, c)
        b.text(598, y + 6, f"{v} / {g['count']}", 11, "B", INK, "right")
    b.paragraph(
        42,
        552,
        546,
        "The fit sees only the readings. On the first plate, 42 builds recovered and three lost a passing result. On the synchronized print, 172 passed before and 227 after adjustment. It trades some tolerance at frame centers for better timing between frames.",
        10.7,
        15.1,
        end=615,
    )
    b.tip(
        642,
        "Bench assumptions",
        "The test needs a known beam centered on the normal. Its pointing error is indistinguishable from translation in one exposure. The trial assumes 5 µm adjustment steps, small gain errors and a calibrated diffuser. No physical alignment has been performed. See alignment/BUILD.md.",
    )


def counts(b):
    b.page(
        "Photon budget",
        "Why the dim picture needs time",
        "Imagine one ideal photoelectron counter behind each image pixel. Use the least favorable white and black luminances from the paired code.",
    )
    from math import exp, factorial

    layer = data("studies/photons.json")
    field = layer["sources"][-1]
    for k, (v, t, c) in enumerate(
        [(field["black_cd"], "Dark pixel", BURN), (field["white_cd"], "Bright pixel", SEA)]
    ):
        x = 81 + 177 * k
        b.dot(x, 189, 3.2, c)
        b.text(x + 10, 192, f"{t}    /    {v:.2f} mean", 9.7, "B", c)
    x0, y0, w, h = 77, 220, 507, 156
    for v in (0, 0.05, 0.10, 0.15, 0.20):
        y = y0 + h * (1 - v / 0.22)
        b.text(68, y + 3, f"{v:.0%}", 8.7, "R", MUTED, "right")
        b.rule(y, x0, x0 + w)
    for i in range(18):
        x = x0 + (i + 0.5) * w / 18
        for j, (v, c) in enumerate([(field["black_cd"], BURN), (field["white_cd"], SEA)]):
            mass = exp(-v) * v**i / factorial(i)
            b.rect(x - 9 + 9 * j, y0 + h * (1 - mass / 0.22), 8, h * mass / 0.22, c)
        b.text(x, 394, i, 8.5, "R", DIM, "center")
    b.text(327, 416, "Count in one pixel exposure", 9.4, "B", DIM, "center")
    b.paragraph(
        42,
        452,
        550,
        "The bars show count probabilities at one collected electron per cd/m², with no dark current. Even the best threshold for these two equal-prior endpoints misses about 21.3% of cloudy readings. More collected light separates the distributions.",
        10.7,
        15.3,
        end=508,
    )
    b.section(42, 536, "Budget for all 31,680 bits")
    b.table(
        42,
        554,
        [199, 125, 106, 126],
        ["Exposure", "Gain required", "Threshold", "White mean"],
        [
            ["Hardest sunny frame", "1.55", "31", "64.14"],
            ["Overcast image", "34.84", "188", "258.94"],
        ],
        row=24,
        highlight=[2],
    )
    b.paragraph(
        42,
        655,
        548,
        "Allow at most a 5% chance of any wrong bit, divided equally among the readings. The cloud picture needs about 22.4 times the collection gain of the hardest sunny frame. These rounded estimates assume separate exposure settings. A real time in seconds needs a calibrated detector.",
        10.7,
        15.3,
        end=726,
    )
    b.link(42, 747, "Lapidoth et al. · Poisson channel", "https://arxiv.org/abs/0810.3564")
    b.text(598, 747, "Calculation    docs/noise.md", 9.3, "R", MUTED, "right")


def timing_rule(b):
    b.page(
        "Playback",
        "One fade for every city",
        "When a whale disappears underwater and a sail arrives in port, can both screens follow one common dissolve? Test the first Lighthouse film with any replacement movie.",
    )
    fit = data("studies/fade-synced.json")
    pts = np.asarray(fit["phase_numerators"]) / fit["phase_denominator"]
    common = np.array(fit["common_fade"]) / fit["unit"]
    eps = fit["common_error"] / fit["unit"]
    b.text(42, 187, "Black to white   /   fraction of full direct light", 10.2, "B", SEA)

    def X(t):
        return 84 + 484 * t

    def Y(v):
        return 377 - 153 * v

    for v in [0, 0.25, 0.5, 0.75, 1]:
        b.rule(Y(v), 84, 568, RULE, 0.6)
        b.text(72, Y(v) + 3, f"{v:.0%}", 9.2, "R", MUTED, "right")
    for s in range(0, 13, 2):
        b.text(X(s / 12), 394, str(s), 9.3, "R", MUTED, "center")
    upper = [(X(t), Y(min(1, y + eps))) for t, y in zip(pts, common)]
    lower = [(X(t), Y(max(0, y - eps))) for t, y in zip(pts, common)]
    b.path(upper + lower[::-1], w=0, fill="#DAEAE6")
    b.path([(X(t), Y(y)) for t, y in zip(pts, common)], SEA, 2)
    b.text(326, 414, "Elapsed minutes between source pictures", 9.2, "B", MUTED, "center")
    b.line(415, 184, 430, 184, SEA, 2)
    b.text(436, 187, "Target", 9.1, "R", DIM)
    b.rect(478, 178, 14, 10, "#DAEAE6")
    b.text(498, 187, "Error band", 9.1, "R", DIM)
    b.section(42, 451, "Two pixels set a lower limit")
    b.paragraph(
        42,
        474,
        550,
        "At the same point in a dissolve, a pixel fading out and another fading in should add to one. At 342 seconds, two adverse inputs give 0.45325 in Lisbon and 0.34778 in Dakar. At least one error must reach half the shortfall, or about 9.9484%.",
        10.8,
        15.5,
        end=539,
    )
    b.table(
        42,
        542,
        [290, 133, 133],
        ["Allowed timing", "Forced error", "Sufficient error"],
        [
            ["A different fade per transition", "9.1127%", "9.4673%"],
            ["One fade for every city", "9.9484%", "9.9702%"],
        ],
        row=25,
        highlight=[2],
    )
    b.tip(
        645,
        "Between readings",
        "At each instant we lower-bound the power on two adjacent tile groups and their union. Allowing for the time between samples and the omitted frequencies leaves a narrow interval around 10%. The upper result uses the nominal optical model. Rattle checked 39,135 integer comparisons. See docs/fades.md.",
    )


def improved(b):
    b.page(
        "Synchronized film",
        "Change only the rear print",
        "A front shift of just 5 µm to the left forces more than 10% timing error for two pixels on the first paired plate. We assigned the tiles again, keeping the same hardware and source pictures.",
    )
    first = np.asarray(edition("duplex").stats["duplex"]["mapping"]).reshape(52, 52)
    second = np.asarray(data("synchronized/design/mapping.json")).reshape(52, 52)
    for k, (title, A) in enumerate(
        [("First print", first), ("Synchronized print", second), ("180 changed labels", None)]
    ):
        x = 42 + 190 * k
        b.text(x, 189, title, 10.5, "B", INK)
        rgb = np.full((52, 52, 3), [21, 30, 33], dtype="uint8")
        if A is None:
            rgb[first != second] = [249, 191, 84]
        else:
            rgb[A > 0] = [250, 200, 95]
            rgb[A < 0] = [78, 154, 147]
        patch = np.repeat(np.repeat(rgb, 7, 0), 7, 1)
        patch[6::7, :] = patch[:, 6::7] = [13, 18, 21]
        b.image(Image.fromarray(patch), x, 203, 176)
    b.text(
        42,
        398,
        "One image pixel. Gold and teal mark direct and inverse tiles. Dark tiles encode the cloud image.",
        9.65,
        "R",
        MUTED,
        wid=556,
    )
    b.section(42, 437, "Same tile count, different motion")
    b.table(
        42,
        457,
        [281, 132, 143],
        ["Criterion", "First print", "Synchronized"],
        [
            ["Clear count, cloudy bit off or on", "722 or 1,982", "722 or 1,982"],
            ["Minimum clear-sun ratio, all artwork", "5.72 to 1", "5.59 to 1"],
            ["Minimum overcast ratio, all artwork", "1.98 to 1", "1.98 to 1"],
            ["Sampled error, five film positions", "14.28%", "8.36%"],
        ],
        row=22.5,
        highlight=[4],
    )
    b.paragraph(
        42,
        601,
        553,
        "The revised design follows one fade with at most 8.95% estimated error throughout the 72 minutes, including every translation up to 10 µm on each axis. The test covers arbitrary movies under the stated direct-light model. A different build defect needs its own evaluation.",
        10.6,
        15.6,
        end=669,
    )
    b.tip(
        682,
        "Try the synchronized edition",
        "Open synchronized/Studio.html. The same area rule is built into the editor. Details, including a six-point timing guide, are in docs/synchrony.md.",
    )


def westward(b):
    b.page(
        "Geographic transport",
        "A movie at every longitude",
        "Keep each station at the same latitude. Move all three longitudes by the same angle. One new UTC start time lets the three stationary copies play together again.",
        dark=True,
    )
    with Image.open(ROOT / "docs/media/Tour.gif") as movie:
        movie.seek(18)
        b.image(movie.convert("RGB"), 42, 170, 556)
    b.text(
        42,
        529,
        "A different group of copies, 130° farther east. All use the synchronized print.",
        9.5,
        "R",
        LIGHT,
    )
    b.text(42, 570, "Change the clock once", 14.2, "B", WHITE)
    b.paragraph(
        42,
        594,
        547,
        "Match the solar hour angle at the midpoint. Keep every 12-minute step unchanged. Near the June solstice the change in declination is small enough to keep the show within its timing band across all longitudes, including ±0.02° in latitude.",
        11.1,
        16.2,
        LIGHT,
        end=666,
    )
    b.paragraph(
        42,
        682,
        552,
        "This calculation allows one second of timing error and 1 µm of extra film slip per axis. It assumes equal atmosphere and an ideal mount. The same directions can recur elsewhere.",
        10.1,
        15,
        LIGHT,
        end=723,
    )
    b.text(
        42,
        748,
        "Tour.html    /    shift the map, change the date or lock UTC     ·     docs/latitude.md",
        9.7,
        "B",
        GOLD,
        wid=556,
    )


def shade(b):
    b.page(
        "Ambient light",
        "A dark place to see the sky",
        "The viewing side matters most under cloud. Uneven light on the black pixels can erase the lighthouse. A long black box limits the light entering the screen side.",
    )
    g = data("studies/hood.json")
    ref = data("studies/hood-check.json")["rows"][-1]["scenarios"]
    p = g["selected"]
    x0, x1, cy = 84, 515, 317
    k = (x1 - x0) / p["depth"]
    top = cy - k * p["height"] / 2
    base = cy + k * p["height"] / 2
    port = cy + k * p["port_y"]
    b.rect(x0, top, x1 - x0, base - top, NIGHT)
    for dy in (-73.5, 73.5):
        b.line(x0, cy + dy * k, x1, port, GOLD, 1.25)
    b.line(x0, cy - 73.5 * k, x0, cy + 73.5 * k, SEA, 6)
    b.line(x0 - 11, cy - 74, x0 - 11, cy + 74, INK, 2)
    b.rect(x1 - 4, port - 5, 8, 10, PAPER)
    b.text(84, 184, "Screen end", 10.2, "B", SEA)
    b.text(514, 184, "Inspection cap", 10.2, "B", INK, "right")
    b.line(x0 + 14, cy, x1 - 8, cy, "#536569", 0.65)
    b.line(x1 + 16, port, x1 + 16, cy, BURN, 1.1)
    for y in (port, cy):
        b.line(x1 + 10, y, x1 + 22, y, BURN, 1.1)
    b.text(x1 + 27, (port + cy) / 2 + 3, "64 mm", 9.1, "B", BURN)
    b.text(300, base - 16, "530 mm internal depth", 10.6, "B", WHITE, "center")
    b.text(
        42,
        459,
        "Side view. The permanent diffuser closes the screen end. Yellow lines show the viewing field.",
        9.6,
        "R",
        MUTED,
        wid=556,
    )
    b.table(
        42,
        482,
        [172, 120, 128, 136],
        ["Viewing side", "Limit", "Upper estimate", "Surface model"],
        [
            ["Clear-sun test", "15 lx", "10.67 lx", f"{ref['sun']['maximum']:.2f} lx"],
            ["Overcast test", "7.40 lx", "6.97 lx", f"{ref['sky']['maximum']:.2f} lx"],
        ],
        row=24,
        highlight=[2],
    )
    b.paragraph(
        42,
        581,
        548,
        "The 45-litre enclosure assumes at most 2% diffuse wall reflectance, a shaded 10 mm port and a bounded exterior radiance. An independent calculation includes repeated reflections in 2,285 surface patches. Wall finish, seams and the actual room still need measurements.",
        10.55,
        15.3,
        end=654,
    )
    b.tip(
        673,
        "Shade only",
        "Keep a non-see-through diffuser fixed in place. Never look or aim a camera through the films at the Sun. Use the housing with a separate support. The cut files are in hood/. See docs/hood.md.",
    )


def index(b):
    b.page("Field notes", "Choose your first experiment", dark=True)
    b.paragraph(
        42,
        135,
        538,
        "Try Tour.html to move the stations, Studio.html to draw, or Sunpost.html to explore ten designs. The print files and research are in the archive.",
        12.4,
        18,
        LIGHT,
        end=180,
    )
    for j, (key, title, note, folder) in enumerate(
        [
            (
                "postcard",
                "Start small",
                "Air and water uses the coarsest grid. The two 88 × 72 mm films come with calibration positives for a future bench test.",
                "editions/postcard    ·    calibration",
            ),
            (
                "relay",
                "Travel with one level plate",
                "See six different stories at their scheduled local times. Compare the north arrow and seat positions before making a copy.",
                "editions/relay    ·    docs/media/Six-stops.gif",
            ),
            (
                "duplex",
                "Draw your own sky",
                "The lighthouse studio lets you redraw every source bit, inspect the resulting rear pattern and export a paired print kit.",
                "Studio.html    ·    editions/duplex",
            ),
            (
                "postmarks",
                "Test the limit",
                "Check the 27 arrivals against the same front film. Move just the rear code to explore how the narrow margin disappears.",
                "docs/grid-proof.md    ·    studies/frontier.json",
            ),
        ]
    ):
        y = 206 + 123 * j
        b.rule(y - 13, c=DARKRULE)
        b.picture(key, 0 if j == 0 else 2 if j == 1 else 10 if j == 2 else 13, 42, y, 132, j == 2)
        b.text(196, y + 13, title, 14, "B", WHITE)
        b.paragraph(196, y + 36, 391, note, 10.35, 14.6, LIGHT, end=y + 80)
        b.text(196, y + 93, folder, 9.4, "B", GOLD)
    b.rule(688, c=DARKRULE)
    b.paragraph(
        42,
        713,
        551,
        "All results are simulations or checks of digital artifacts. View only a fixed diffusing screen. Never look or point a camera through the films at the Sun.",
        11,
        16,
        LIGHT,
        end=750,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "Sunpost.pdf")
    args = p.parse_args()
    b = Book(args.out)
    for f in [
        cover,
        idea,
        original,
        addresses,
        optimization,
        diffraction,
        relay,
        lighting,
        paired,
        weather,
        timing_rule,
        improved,
        builds,
        capacity,
        frontier,
        proof,
        sensitivity,
        atlas,
        westward,
        screen,
        make,
        shifts,
        gauges,
        shade,
        counts,
        bench,
        trust,
        index,
    ]:
        f(b)
    b.finish()
