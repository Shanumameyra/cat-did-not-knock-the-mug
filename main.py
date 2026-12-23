#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A deterministic, offline, standard-library-only program that paints one
square picture: a wide-eyed orange tabby sitting very calmly beside a
toppled coffee mug and a spreading spill, wearing total innocence.

Rendering: a tiny scanline rasteriser (rotated ellipses, polygons and
thick polylines with alpha blending) at 2x supersampling, downsampled
to 1024x1024 and written as a PNG with zlib/struct only.
"""

import math
import os
import struct
import zlib

W = 1024          # final image size (square)
SS = 2            # supersampling factor
S = W * SS        # working canvas size


def hexcol(h, a=255):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16), a)


class Canvas:
    """RGBA float-free framebuffer with alpha-blended shape fills."""

    def __init__(self, size):
        self.n = size
        self.px = bytearray(size * size * 3)

    def _blend(self, x, y, col):
        r, g, b, a = col
        if a >= 255:
            i = (y * self.n + x) * 3
            self.px[i] = r
            self.px[i + 1] = g
            self.px[i + 2] = b
        elif a > 0:
            i = (y * self.n + x) * 3
            ia = 255 - a
            self.px[i] = (r * a + self.px[i] * ia) // 255
            self.px[i + 1] = (g * a + self.px[i + 1] * ia) // 255
            self.px[i + 2] = (b * a + self.px[i + 2] * ia) // 255

    def vgradient(self, y0, y1, top, bottom):
        """Fill rows y0..y1 (in final-image coords) with a vertical blend."""
        ya, yb = int(y0 * SS), int(y1 * SS)
        for y in range(max(0, ya), min(self.n, yb)):
            t = (y - ya) / max(1, yb - ya)
            col = tuple(int(top[i] + (bottom[i] - top[i]) * t)
                        for i in range(3)) + (255,)
            row = bytes(col[:3]) * self.n
            self.px[y * self.n * 3:(y + 1) * self.n * 3] = row

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        rad = max(rx, ry)
        cosr, sinr = math.cos(rot), math.sin(rot)
        x0 = max(0, int(cx - rad - 1))
        x1 = min(self.n - 1, int(cx + rad + 1))
        y0 = max(0, int(cy - rad - 1))
        y1 = min(self.n - 1, int(cy + rad + 1))
        for y in range(y0, y1 + 1):
            dy = y - cy
            for x in range(x0, x1 + 1):
                dx = x - cx
                u = (dx * cosr + dy * sinr) / rx
                v = (-dx * sinr + dy * cosr) / ry
                if u * u + v * v <= 1.0:
                    self._blend(x, y, col)

    def ring(self, cx, cy, rx, ry, width, col, rot=0.0, a0=0.0, a1=6.2832):
        """Elliptical arc stroke, angles in radians."""
        steps = max(24, int(rx * 2))
        pts = []
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(rot) - ey * math.sin(rot),
                        cy + ex * math.sin(rot) + ey * math.cos(rot)))
        self.polyline(pts, width, col)

    def polygon(self, pts, col):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0 = max(0, int(min(ys)))
        y1 = min(self.n - 1, int(max(ys)))
        m = len(pts)
        for y in range(y0, y1 + 1):
            nodes = []
            for i in range(m):
                xa, ya = pts[i]
                xb, yb = pts[(i + 1) % m]
                if (ya <= y < yb) or (yb <= y < ya):
                    nodes.append(xa + (y - ya) * (xb - xa) / (yb - ya))
            nodes.sort()
            for k in range(0, len(nodes) - 1, 2):
                xa = max(0, int(nodes[k]))
                xb = min(self.n - 1, int(nodes[k + 1]))
                for x in range(xa, xb + 1):
                    self._blend(x, y, col)

    def polyline(self, pts, width, col):
        """Thick round-capped polyline through final-image coords."""
        r = width * SS / 2.0
        pts = [(x * SS, y * SS) for x, y in pts]
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            x0 = max(0, int(min(xa, xb) - r - 1))
            x1 = min(self.n - 1, int(max(xa, xb) + r + 1))
            y0 = max(0, int(min(ya, yb) - r - 1))
            y1 = min(self.n - 1, int(max(ya, yb) + r + 1))
            dx, dy = xb - xa, yb - ya
            seg2 = dx * dx + dy * dy or 1.0
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    t = ((x - xa) * dx + (y - ya) * dy) / seg2
                    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
                    ex = xa + t * dx - x
                    ey = ya + t * dy - y
                    if ex * ex + ey * ey <= r * r:
                        self._blend(x, y, col)

    def bezier(self, p0, p1, p2, p3, width, col, steps=48):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            u = 1 - t
            pts.append((
                u**3 * p0[0] + 3 * u * u * t * p1[0]
                + 3 * u * t * t * p2[0] + t**3 * p3[0],
                u**3 * p0[1] + 3 * u * u * t * p1[1]
                + 3 * u * t * t * p2[1] + t**3 * p3[1]))
        self.polyline(pts, width, col)

    def downsample_png(self):
        """Box-downsample SSx and encode a PNG (stdlib zlib)."""
        raw = bytearray()
        n, px = self.n, self.px
        for y in range(W):
            raw.append(0)
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * n + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += px[i]
                        g += px[i + 1]
                        b += px[i + 2]
                k = SS * SS
                raw += bytes((r // k, g // k, b // k))

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + chunk(b"IEND", b""))


# ---------------------------------------------------------------- palette
WALL_TOP = hexcol("#f7e3c3")
WALL_BOT = hexcol("#eecfa3")
TABLE_TOP = hexcol("#b07a4a")
TABLE_BOT = hexcol("#8a5a33")
FUR = hexcol("#f2a65a")
FUR_DARK = hexcol("#d97f36")
FUR_DEEP = hexcol("#b85f22")
CREAM = hexcol("#fff3e0")
PINK = hexcol("#f4a7a7")
INK = hexcol("#3a2415")
COFFEE = hexcol("#4a2a16")
COFFEE_LT = hexcol("#6f4423")
MUG = hexcol("#2e7f86")
MUG_DARK = hexcol("#1f5c62")
MUG_LT = hexcol("#4aa3ab")
WHITE = hexcol("#ffffff")


def soft_shadow(c, cx, cy, rx, ry, strength=70):
    for i in range(4, 0, -1):
        c.ellipse(cx, cy, rx * (0.75 + 0.09 * i), ry * (0.75 + 0.09 * i),
                  (60, 35, 15, strength // i))


def draw_room(c):
    c.vgradient(0, 700, WALL_TOP, WALL_BOT)
    # window light, upper left
    c.polygon([(70, 60), (360, 60), (360, 430), (70, 430)], hexcol("#fdf6e3"))
    c.polygon([(70, 60), (360, 60), (360, 430), (70, 430)],
              (255, 255, 255, 90))
    for x in (70, 215, 360):
        c.polyline([(x, 60), (x, 430)], 14, hexcol("#c99a63"))
    for y in (60, 245, 430):
        c.polyline([(70, y), (360, y)], 14, hexcol("#c99a63"))
    c.ellipse(150, 150, 42, 42, hexcol("#ffd98a"))          # sun
    c.ellipse(285, 130, 55, 22, (255, 255, 255, 200))       # cloud
    c.ellipse(320, 145, 40, 17, (255, 255, 255, 200))
    # sunbeam slanting to the table
    c.polygon([(90, 430), (380, 430), (640, 1024), (300, 1024)],
              (255, 240, 200, 46))
    # picture frame on the wall, right: a fish, for irony
    c.polygon([(742, 92), (952, 92), (952, 300), (742, 300)],
              hexcol("#a5713f"))
    c.polygon([(762, 112), (932, 112), (932, 280), (762, 280)],
              hexcol("#dceef2"))
    c.ellipse(838, 196, 58, 30, hexcol("#7fb6c9"))
    c.polygon([(888, 196), (922, 168), (922, 224)], hexcol("#5f97ab"))
    c.ellipse(812, 188, 6, 6, INK)
    # hanging plant
    c.polyline([(620, 0), (620, 92)], 5, hexcol("#8a6a45"))
    c.polygon([(572, 92), (668, 92), (648, 158), (592, 158)],
              hexcol("#c96f4a"))
    for dx, dy, rot in ((-38, 78, -0.7), (0, 62, 0.0), (38, 78, 0.7),
                        (-20, 88, -0.35), (22, 88, 0.35)):
        c.ellipse(620 + dx, dy, 15, 34, hexcol("#6fae6a"), rot)
    # table
    c.vgradient(690, 1024, TABLE_TOP, TABLE_BOT)
    c.polyline([(0, 690), (1024, 690)], 8, hexcol("#7c4f2a"))
    for y, a in ((770, 60), (862, 50), (952, 44)):
        c.polyline([(0, y), (1024, y)], 4, (90, 55, 25, a))
    for x in range(60, 1024, 190):                          # plank seams
        c.polyline([(x, 700), (x - 40, 1024)], 3, (90, 55, 25, 40))


def draw_spill_and_mug(c):
    # coffee puddle: layered blobs spreading from the mug toward viewer
    soft_shadow(c, 700, 905, 300, 62, 60)
    blobs = [(700, 872, 215, 52), (585, 902, 150, 42), (820, 900, 140, 40),
             (690, 935, 185, 44), (505, 862, 78, 26), (905, 858, 72, 24),
             (620, 838, 95, 28)]
    for cx, cy, rx, ry in blobs:
        c.ellipse(cx, cy, rx, ry, COFFEE)
    for cx, cy, rx, ry in blobs[:4]:                        # glossy centre
        c.ellipse(cx - 18, cy - 8, rx * 0.62, ry * 0.55, COFFEE_LT)
    c.ellipse(640, 888, 90, 14, (255, 230, 200, 70))        # sheen
    c.ellipse(800, 918, 55, 10, (255, 230, 200, 55))
    for cx, cy, r in ((452, 910, 13), (955, 905, 11), (540, 952, 9),
                      (880, 958, 12), (430, 845, 8), (968, 820, 8)):
        c.ellipse(cx, cy, r, r * 0.55, COFFEE)              # droplets
    # a tiny paw print in the spill -- evidence, denied
    for dx, dy in ((-16, -8), (0, -13), (16, -8)):
        c.ellipse(560 + dx, 918 + dy, 7, 9, (255, 240, 220, 120))
    c.ellipse(560, 928, 13, 10, (255, 240, 220, 120))

    # toppled mug lying on its side, mouth facing the viewer-left
    soft_shadow(c, 735, 848, 165, 30, 80)
    # handle behind body
    c.ring(838, 752, 52, 66, 26, MUG_DARK, rot=0.5)
    c.ring(838, 752, 52, 66, 15, MUG, rot=0.5)
    # body: a lying cylinder (rotated ellipse stack)
    c.ellipse(735, 768, 128, 92, MUG_DARK, rot=-0.32)
    c.ellipse(728, 758, 128, 92, MUG, rot=-0.32)
    c.ellipse(700, 722, 105, 52, MUG_LT, rot=-0.32)         # top light
    # stripes painted on the mug
    c.ring(735, 760, 112, 78, 13, hexcol("#ffd166"), rot=-0.32,
           a0=2.6, a1=5.6)
    c.ring(735, 760, 88, 58, 10, hexcol("#ffd166"), rot=-0.32,
           a0=2.7, a1=5.5)
    # open mouth of the mug with coffee still inside
    c.ellipse(628, 806, 52, 74, hexcol("#e8f4f4"), rot=-0.32)
    c.ellipse(628, 806, 42, 62, COFFEE, rot=-0.32)
    c.ellipse(618, 782, 20, 26, COFFEE_LT, rot=-0.32)
    # drip running from the lip into the puddle
    c.bezier((610, 862), (600, 892), (606, 908), (600, 930), 13, COFFEE)
    c.ellipse(600, 936, 15, 8, COFFEE)
    # steam curls rising from the spill
    for x, ph in ((650, 0), (725, 40), (800, 18)):
        pts = [(x + 16 * math.sin((y + ph) / 46.0), y)
               for y in range(800, 585, -5)]
        c.polyline(pts, 11, (255, 255, 255, 80))
    # scattered coffee beans
    for cx, cy, rot in ((470, 812, 0.6), (930, 790, -0.4), (905, 845, 1.1),
                        (505, 780, -0.9)):
        c.ellipse(cx, cy, 15, 10, hexcol("#5a3620"), rot)
        c.polyline([(cx - 11 * math.cos(rot), cy - 11 * math.sin(rot)),
                    (cx + 11 * math.cos(rot), cy + 11 * math.sin(rot))],
                   3, hexcol("#3c2312"))


def draw_cat(c):
    soft_shadow(c, 350, 905, 235, 46, 85)
    # sitting body: a calm pear
    c.ellipse(350, 730, 178, 195, FUR_DARK)
    c.ellipse(350, 718, 172, 192, FUR)
    c.ellipse(350, 812, 82, 104, CREAM)                     # belly
    # haunches
    c.ellipse(215, 835, 78, 88, FUR, rot=0.35)
    c.ellipse(485, 835, 78, 88, FUR, rot=-0.35)
    c.ellipse(205, 902, 62, 26, CREAM)                      # back feet
    c.ellipse(495, 902, 62, 26, CREAM)
    for fx in (205, 495):
        for dx in (-24, 0, 24):
            c.polyline([(fx + dx, 890), (fx + dx, 908)], 4,
                       (190, 140, 110, 160))
    # tail wrapped neatly round the front feet, tip near the spill
    c.bezier((215, 845), (120, 930), (300, 972), (478, 934), 54, FUR_DARK)
    c.bezier((215, 840), (132, 918), (302, 958), (476, 924), 42, FUR)
    for x, y in ((185, 912), (272, 944), (366, 948), (442, 936)):
        c.polyline([(x, y - 18), (x + 9, y + 16)], 13, FUR_DEEP)
    c.ellipse(488, 926, 30, 21, CREAM, rot=0.25)            # pale tail tip
    # front legs straight down, paws together: the picture of innocence
    for lx in (308, 392):
        c.polyline([(lx, 752), (lx, 888)], 62, FUR_DARK)
        c.polyline([(lx, 752), (lx, 888)], 50, FUR)
        c.ellipse(lx, 896, 37, 22, CREAM)
        for dx in (-16, 0, 16):
            c.polyline([(lx + dx, 888), (lx + dx, 904)], 4,
                       (190, 140, 110, 160))
    # a little red collar with a bell -- a respectable house cat
    c.ring(350, 618, 96, 40, 17, hexcol("#c94f4f"), a0=0.25, a1=2.9)
    c.ellipse(350, 664, 17, 17, hexcol("#ffd166"))
    c.ellipse(344, 658, 6, 6, hexcol("#fff0c0"))
    c.polyline([(340, 672), (360, 672)], 4, hexcol("#c9932b"))

    # ears
    for sgn in (-1, 1):
        ex = 350 + sgn * 118
        c.polygon([(ex - sgn * 58, 392), (ex + sgn * 30, 238),
                   (ex + sgn * 72, 400)], FUR)
        c.polygon([(ex - sgn * 30, 378), (ex + sgn * 28, 282),
                   (ex + sgn * 48, 384)], PINK)
    # head
    c.ellipse(350, 478, 168, 148, FUR_DARK)
    c.ellipse(350, 468, 164, 146, FUR)
    # forehead tabby stripes
    for dx, ln in ((-52, 44), (-18, 58), (18, 58), (52, 44)):
        c.polyline([(350 + dx, 342), (350 + dx * 0.92, 342 + ln)], 11,
                   FUR_DEEP)
    # cheek stripes
    for sgn in (-1, 1):
        for dy in (0, 34):
            c.polyline([(350 + sgn * 150, 500 + dy),
                        (350 + sgn * 108, 512 + dy)], 9, FUR_DEEP)
    # muzzle
    c.ellipse(350, 556, 92, 62, CREAM)
    # THE EYES: huge, round, wide with innocence, aimed at the viewer
    for sgn in (-1, 1):
        ex = 350 + sgn * 72
        c.ellipse(ex, 468, 47, 54, WHITE)
        c.ellipse(ex, 472, 34, 42, hexcol("#3f7d4e"))       # green iris
        c.ellipse(ex, 474, 19, 30, INK)                     # big pupil
        c.ellipse(ex - 11, 452, 11, 13, WHITE)              # catchlights
        c.ellipse(ex + 12, 492, 6, 7, (255, 255, 255, 200))
        # raised innocent brows
        c.bezier((ex - 40, 398), (ex - 12, 380), (ex + 20, 380),
                 (ex + 42, 396), 8, FUR_DEEP)
    # nose and tiny unbothered mouth
    c.polygon([(332, 538), (368, 538), (350, 558)], hexcol("#e77f7f"))
    c.bezier((350, 558), (348, 572), (336, 580), (322, 574), 6, INK)
    c.bezier((350, 558), (352, 572), (364, 580), (378, 574), 6, INK)
    # whiskers
    for sgn in (-1, 1):
        for dy, tilt in ((-16, -26), (2, -2), (20, 24)):
            c.bezier((350 + sgn * 62, 548 + dy),
                     (350 + sgn * 130, 542 + dy + tilt * 0.4),
                     (350 + sgn * 185, 546 + dy + tilt),
                     (350 + sgn * 228, 552 + dy + tilt * 1.3),
                     4, (255, 255, 255, 210))
    # blush: butter wouldn't melt
    c.ellipse(238, 548, 34, 18, (244, 150, 130, 90))
    c.ellipse(462, 548, 34, 18, (244, 150, 130, 90))


def main():
    c = Canvas(S)
    draw_room(c)
    draw_cat(c)
    draw_spill_and_mug(c)
    png = c.downsample_png()
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        with open(path, "wb") as f:
            f.write(png)
    except OSError:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "entry.png")
        with open(path, "wb") as f:
            f.write(png)
    print("wrote", path, len(png), "bytes")


if __name__ == "__main__":
    main()
