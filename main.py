#!/usr/bin/env python3
"""Hamster vs. Croissant: The Wordless Rescue.

A tiny determined hamster, hero cape flying, hauls a giant croissant
across a cozy kitchen counter by a rope harness.  No words anywhere:
the strain, the sweat and the scale gap tell the whole story.

Pure standard library.  The scene is drawn procedurally at 2x and
box-downsampled to 1024x1024 for clean anti-aliased edges, then
encoded as a PNG with zlib.  Output goes to /output/entry.png; if
that directory is not writable (local test runs) it falls back to
./entry.png in the current directory.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
SIZE = 1024
W = H = SIZE * SS


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            inv = 1.0 - alpha
            r, g, b = color
            buf = self.buf
            for i in range(base, base + n * 3, 3):
                buf[i] = int(r * alpha + buf[i] * inv)
                buf[i + 1] = int(g * alpha + buf[i + 1] * inv)
                buf[i + 2] = int(b * alpha + buf[i + 2] * inv)

    def px(self, x, y, color, alpha=1.0):
        x = int(round(x * SS))
        y = int(round(y * SS))
        if 0 <= x < W and 0 <= y < H:
            self._span(y, x, x, color, alpha)

    # -- shapes (coordinates in 1024-space) -----------------------------
    def rect(self, x0, y0, x1, y1, top, bottom=None):
        bottom = bottom or top
        ya, yb = int(y0 * SS), int(y1 * SS)
        for y in range(ya, yb):
            t = (y - ya) / max(1, yb - ya)
            self._span(y, int(x0 * SS), int(x1 * SS) - 1, lerp(top, bottom, t))

    def ellipse(self, cx, cy, rx, ry, top, bottom=None, alpha=1.0):
        bottom = bottom or top
        ya = int((cy - ry) * SS)
        yb = int((cy + ry) * SS)
        for y in range(ya, yb + 1):
            v = (y / SS - cy) / ry
            if abs(v) > 1.0:
                continue
            half = rx * math.sqrt(1.0 - v * v)
            t = (v + 1.0) / 2.0
            self._span(y, int((cx - half) * SS), int((cx + half) * SS),
                       lerp(top, bottom, t), alpha)

    def circle(self, cx, cy, r, top, bottom=None, alpha=1.0):
        self.ellipse(cx, cy, r, r, top, bottom, alpha)

    def polygon(self, pts, color, alpha=1.0):
        ys = [p[1] for p in pts]
        ya, yb = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for y in range(ya, yb + 1):
            fy = y / SS
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(xs[i] * SS), int(xs[i + 1] * SS), color, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=1.0):
        """Thick round-capped segment."""
        r = width / 2.0
        ya = int((min(y1, y2) - r - 1) * SS)
        yb = int((max(y1, y2) + r + 1) * SS)
        xa = int((min(x1, x2) - r - 1) * SS)
        xb = int((max(x1, x2) + r + 1) * SS)
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1.0
        for y in range(ya, yb + 1):
            fy = y / SS
            run_start = None
            for x in range(xa, xb + 1):
                fx = x / SS
                t = max(0.0, min(1.0, ((fx - x1) * dx + (fy - y1) * dy) / length2))
                ddx = fx - (x1 + t * dx)
                ddy = fy - (y1 + t * dy)
                inside = ddx * ddx + ddy * ddy <= r * r
                if inside and run_start is None:
                    run_start = x
                elif not inside and run_start is not None:
                    self._span(y, run_start, x - 1, color, alpha)
                    run_start = None
            if run_start is not None:
                self._span(y, run_start, xb, color, alpha)

    def polyline(self, pts, width, color, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                       width, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=1.0, steps=40):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
            y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        self.polyline(pts, width, color, alpha)
        return pts

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
        steps = max(12, int(abs(a1 - a0) * 40))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color, alpha)

    def rounded_rect(self, x0, y0, x1, y1, r, top, bottom=None, alpha=1.0):
        bottom = bottom or top
        self.rect(x0 + r, y0, x1 - r, y1, top, bottom)
        self.rect(x0, y0 + r, x1, y1 - r, top, bottom)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, top, bottom, alpha)

    # -- output ----------------------------------------------------------
    def to_png_bytes(self):
        # 2x2 box downsample to 1024x1024
        out = bytearray(SIZE * SIZE * 3)
        buf = self.buf
        row = W * 3
        for y in range(SIZE):
            src = (2 * y) * row
            dst = y * SIZE * 3
            for x in range(SIZE):
                i = src + x * 6
                j = dst + x * 3
                out[j] = (buf[i] + buf[i + 3] + buf[i + row] + buf[i + row + 3]) >> 2
                out[j + 1] = (buf[i + 1] + buf[i + 4] + buf[i + row + 1] + buf[i + row + 4]) >> 2
                out[j + 2] = (buf[i + 2] + buf[i + 5] + buf[i + row + 2] + buf[i + row + 5]) >> 2
        raw = bytearray()
        stride = SIZE * 3
        for y in range(SIZE):
            raw.append(0)
            raw += out[y * stride:(y + 1) * stride]

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + chunk(b"IEND", b""))


# ----------------------------------------------------------------------
# Palette
CREAM_WALL_TOP = (250, 238, 214)
CREAM_WALL_BOT = (243, 222, 188)
TILE_LINE = (226, 205, 172)
WOOD_TOP = (196, 138, 86)
WOOD_BOT = (166, 106, 60)
WOOD_FRONT_TOP = (150, 94, 52)
WOOD_FRONT_BOT = (116, 68, 38)
WOOD_GRAIN = (140, 88, 48)
CROISSANT_HI = (250, 196, 110)
CROISSANT_MID = (232, 154, 66)
CROISSANT_LOW = (190, 108, 38)
CROISSANT_DARK = (146, 76, 26)
FUR_TOP = (246, 196, 140)
FUR_BOT = (226, 158, 96)
FUR_DARK = (198, 128, 70)
BELLY = (255, 243, 222)
PINK = (244, 150, 150)
PINK_DEEP = (232, 110, 118)
INK = (74, 46, 32)
CAPE_TOP = (216, 66, 66)
CAPE_BOT = (168, 36, 44)
ROPE = (150, 108, 64)
ROPE_DARK = (112, 78, 42)
SWEAT = (120, 196, 240)


def draw_background(c):
    # tiled kitchen wall
    c.rect(0, 0, SIZE, 648, CREAM_WALL_TOP, CREAM_WALL_BOT)
    for x in range(0, SIZE + 1, 128):
        c.line(x, 0, x, 648, 3, TILE_LINE, 0.8)
    for y in range(0, 649, 108):
        c.line(0, y, SIZE, y, 3, TILE_LINE, 0.8)
    # soft warm glow upper left
    c.ellipse(240, 170, 420, 300, (255, 246, 214), alpha=0.35)

    # window with morning sky, top-left
    c.rounded_rect(56, 52, 372, 356, 18, (122, 84, 54), (96, 62, 40))
    c.rounded_rect(72, 68, 356, 340, 12, (196, 230, 244), (250, 238, 196))
    c.circle(150, 140, 44, (255, 224, 130))                 # sun
    c.circle(150, 140, 62, (255, 236, 170), alpha=0.45)
    for cx, cy, rx in ((258, 128, 52), (300, 146, 40), (128, 262, 44), (286, 272, 56)):
        c.ellipse(cx, cy, rx, rx * 0.38, (255, 255, 255), alpha=0.85)
    c.line(214, 68, 214, 340, 12, (122, 84, 54))
    c.line(72, 204, 356, 204, 12, (122, 84, 54))
    # little hills through the window, clipped to the frame by hand
    c.polygon([(72, 340), (72, 306), (130, 282), (196, 300), (240, 340)],
              (168, 206, 140))
    c.polygon([(196, 340), (252, 296), (318, 288), (356, 312), (356, 340)],
              (146, 192, 122))
    c.line(72, 204, 356, 204, 12, (122, 84, 54))
    c.line(214, 68, 214, 340, 12, (122, 84, 54))
    # curtains
    c.polygon([(56, 52), (128, 52), (104, 250), (76, 356), (56, 356)],
              (232, 128, 110))
    c.polygon([(372, 52), (300, 52), (324, 250), (352, 356), (372, 356)],
              (232, 128, 110))
    c.line(40, 44, 388, 44, 10, (96, 62, 40))
    c.circle(40, 44, 11, (96, 62, 40))
    c.circle(388, 44, 11, (96, 62, 40))
    # plant on the sill
    c.polygon([(300, 356), (348, 356), (340, 398), (308, 398)], (196, 104, 72))
    for dx, dy, r in ((-16, -34, 20), (8, -48, 24), (26, -30, 18), (0, -22, 22)):
        c.circle(324 + dx, 356 + dy, r, (104, 172, 96), (76, 140, 72))

    # shelf with plain jars (no labels, no letters) top-right
    c.rect(668, 150, 992, 166, (150, 100, 60), (122, 78, 44))
    c.polygon([(700, 166), (724, 166), (700, 196)], (122, 78, 44))
    c.polygon([(936, 166), (960, 166), (960, 196)], (122, 78, 44))
    jars = [(700, 92, 58, (240, 214, 170)), (772, 76, 66, (214, 232, 220)),
            (852, 98, 52, (246, 222, 196)), (918, 82, 60, (232, 206, 222))]
    for x, top, w, col in jars:
        c.rounded_rect(x, top, x + w, 150, 10, col, lerp(col, (120, 90, 60), 0.25))
        c.rounded_rect(x - 3, top - 12, x + w + 3, top + 2, 6,
                       (168, 112, 66), (138, 88, 48))
        c.ellipse(x + 13, top + 34, 5, 20, (255, 255, 255), alpha=0.55)
    # hanging utensils under the shelf
    for x, kind in ((716, "spoon"), (792, "whisk"), (868, "spatula"), (940, "ladle")):
        c.line(x, 196, x, 238, 6, (150, 150, 158))
        if kind == "spoon":
            c.ellipse(x, 262, 17, 26, (196, 200, 208), (150, 154, 164))
        elif kind == "whisk":
            for d in (-14, -7, 0, 7, 14):
                c.bezier((x, 238), (x + d * 1.6, 268), (x + d * 1.6, 292),
                         (x, 306), 4, (170, 174, 182))
        elif kind == "spatula":
            c.rounded_rect(x - 20, 238, x + 20, 292, 8, (214, 150, 92), (186, 120, 66))
        else:
            c.circle(x, 262, 24, (196, 200, 208), (150, 154, 164))
            c.ellipse(x, 256, 17, 12, (226, 230, 236))

    # string of warm bulbs across the top
    c.bezier((-10, 18), (300, 84), (700, 84), (1034, 10), 4, (120, 88, 58))
    for i in range(9):
        t = (i + 0.5) / 9
        u = 1 - t
        x = u**3 * -10 + 3 * u * u * t * 300 + 3 * u * t * t * 700 + t**3 * 1034
        y = u**3 * 18 + 3 * u * u * t * 84 + 3 * u * t * t * 84 + t**3 * 10
        c.line(x, y, x, y + 14, 4, (120, 88, 58))
        c.circle(x, y + 26, 13, (255, 214, 120))
        c.circle(x, y + 26, 22, (255, 226, 150), alpha=0.35)

    # wall clock with dot ticks only -- no numerals, still wordless
    c.circle(528, 216, 64, (122, 84, 54), (96, 62, 40))
    c.circle(528, 216, 54, (255, 250, 238), (244, 232, 210))
    for k in range(12):
        a = k * math.pi / 6
        c.circle(528 + 44 * math.cos(a), 216 + 44 * math.sin(a), 4,
                 (150, 112, 72))
    c.line(528, 216, 528, 182, 8, INK)          # hour hand up
    c.line(528, 216, 556, 232, 6, INK)          # minute hand
    c.circle(528, 216, 7, PINK_DEEP)

    # sunbeam slanting in from the window
    c.polygon([(90, 340), (356, 340), (760, 700), (300, 720)],
              (255, 240, 190), alpha=0.16)


def draw_counter(c):
    # countertop surface
    c.rect(0, 648, SIZE, 884, WOOD_TOP, WOOD_BOT)
    c.rect(0, 648, SIZE, 660, (222, 168, 112))
    for y in (706, 766, 826):
        c.line(0, y, SIZE, y, 4, WOOD_GRAIN, 0.55)
    # wood grain strokes (deterministic pseudo-random)
    seed = 1234567
    for _ in range(46):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = seed % 980 + 10
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = 668 + seed % 200
        ln = 40 + seed % 90
        c.bezier((x, y), (x + ln * 0.3, y + 3), (x + ln * 0.7, y - 3),
                 (x + ln, y), 3, WOOD_GRAIN, 0.35)
    # front face + cabinet hints
    c.rect(0, 884, SIZE, SIZE, WOOD_FRONT_TOP, WOOD_FRONT_BOT)
    c.rect(0, 884, SIZE, 896, (104, 62, 34))
    for x0 in (70, 396, 722):
        c.rounded_rect(x0, 922, x0 + 232, 1002, 12, (138, 86, 48), (120, 72, 40))
        c.rounded_rect(x0 + 14, 934, x0 + 218, 990, 9, (128, 78, 44), (112, 66, 36))
        c.circle(x0 + 116, 962, 10, (232, 196, 130), (196, 156, 92))


def draw_croissant(c):
    # plate it is being dragged off, peeking out at the right
    c.ellipse(820, 800, 205, 38, (110, 70, 40), alpha=0.30)   # shadow
    c.ellipse(824, 790, 200, 36, (248, 244, 236), (214, 206, 192))
    c.ellipse(824, 786, 162, 27, (238, 232, 220), (222, 214, 198))
    c.arc(824, 786, 182, 31, 0.15 * math.pi, 0.85 * math.pi, 5,
          (196, 188, 172))

    # crescent of overlapping baked segments, fat in the middle
    segments = [
        # cx, cy, rx, ry -- bottoms all rest near y=800 on the counter
        (458, 712, 42, 66),     # left tip (the rope is tied here)
        (538, 640, 98, 158),
        (646, 606, 118, 192),
        (756, 604, 124, 196),
        (858, 634, 108, 166),
        (936, 690, 76, 114),
        (970, 744, 40, 60),     # right tip curling down to the plate
    ]
    # soft shadow under the whole pastry
    c.ellipse(712, 812, 300, 36, (100, 58, 30), alpha=0.32)
    # dark baked outline pass
    for cx, cy, rx, ry in segments:
        c.ellipse(cx, cy + 5, rx + 7, ry + 7, CROISSANT_DARK)
    # golden body pass, each segment shaded top-light to deep base
    for cx, cy, rx, ry in segments:
        c.ellipse(cx, cy, rx, ry, CROISSANT_HI, CROISSANT_LOW)
    # segment grooves: one soft arc where each pair of rolls meets
    for cx, cy, rx, ry in segments[1:-1]:
        c.arc(cx + rx * 0.62, cy, rx * 0.58, ry * 0.92,
              0.60 * math.pi, 1.40 * math.pi, 8, CROISSANT_DARK, 0.42)
    # flaky layer strokes + glossy highlights
    for cx, cy, rx, ry in segments:
        for frac in (0.66, 0.44):
            c.arc(cx, cy - ry * 0.04, rx * frac, ry * (frac + 0.10),
                  1.16 * math.pi, 1.60 * math.pi, 5,
                  lerp(CROISSANT_MID, CROISSANT_DARK, 0.4), 0.32)
        c.ellipse(cx - rx * 0.28, cy - ry * 0.56, rx * 0.44, ry * 0.10,
                  (255, 228, 164), alpha=0.34)
        c.ellipse(cx - rx * 0.34, cy - ry * 0.62, rx * 0.20, ry * 0.045,
                  (255, 244, 205), alpha=0.5)
    # toasted speckles
    seed = 987654
    for cx, cy, rx, ry in segments:
        for _ in range(8):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            a = (seed % 628) / 100.0
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            rr = 0.25 + (seed % 60) / 100.0
            x = cx + rx * rr * math.cos(a)
            y = cy + ry * rr * math.sin(a)
            c.ellipse(x, y, 6, 3, CROISSANT_DARK, alpha=0.22)
    # a few flakes already shed on the counter
    for x, y, rx in ((470, 812, 16), (560, 838, 12), (660, 820, 14),
                     (760, 846, 10), (905, 830, 13), (420, 780, 9)):
        c.ellipse(x, y, rx, rx * 0.42, CROISSANT_MID, CROISSANT_LOW)
        c.ellipse(x - rx * 0.3, y - 2, rx * 0.45, rx * 0.2, CROISSANT_HI)


def draw_rope(c):
    # rope from the hamster's harness to a wrap around the croissant tip
    c.bezier((330, 642), (378, 626), (408, 644), (446, 682),
             14, ROPE_DARK)
    c.bezier((330, 638), (378, 622), (408, 640), (446, 678),
             10, ROPE)
    # twisted-rope ticks
    for t in (0.12, 0.3, 0.48, 0.66, 0.84):
        u = 1 - t
        x = u**3 * 330 + 3 * u * u * t * 378 + 3 * u * t * t * 408 + t**3 * 446
        y = u**3 * 638 + 3 * u * u * t * 622 + 3 * u * t * t * 640 + t**3 * 678
        c.line(x - 5, y - 6, x + 5, y + 6, 4, ROPE_DARK, 0.8)
    # two snug wraps hugging the pastry tip + a knot
    for rx, ry in ((40, 68), (56, 82)):
        c.arc(462, 712, rx, ry, 0.52 * math.pi, 1.48 * math.pi, 13, ROPE_DARK)
        c.arc(462, 712, rx, ry, 0.52 * math.pi, 1.48 * math.pi, 9, ROPE)
    c.circle(438, 676, 17, ROPE, ROPE_DARK)
    c.arc(438, 676, 10, 10, 0, 1.6 * math.pi, 4, ROPE_DARK)


def draw_hamster(c):
    # ground shadow, stretched by the lean
    c.ellipse(238, 826, 168, 30, (100, 58, 30), alpha=0.32)

    # hero cape streaming behind (to the right, against the pull)
    c.polygon([(258, 602), (328, 508), (426, 522), (392, 562),
               (428, 604), (352, 622), (284, 634)], CAPE_BOT)
    c.polygon([(258, 602), (324, 520), (408, 532), (380, 564),
               (410, 596), (348, 612), (286, 624)], CAPE_TOP)
    c.bezier((284, 600), (330, 560), (366, 562), (398, 592),
             6, CAPE_BOT, 0.7)

    # braced legs: front leg dug in ahead, back leg driving
    c.line(196, 748, 150, 806, 44, FUR_BOT)                    # front leg
    c.ellipse(138, 814, 42, 17, FUR_TOP, FUR_BOT)              # front foot
    for dx in (-24, -6, 12):
        c.line(138 + dx, 806, 138 + dx, 822, 4, FUR_DARK, 0.7)
    c.line(300, 752, 352, 800, 46, FUR_BOT)                    # back leg
    c.ellipse(362, 808, 40, 17, FUR_TOP, FUR_BOT)              # back foot
    c.ellipse(372, 806, 22, 11, PINK)                          # pink sole pad
    for dx in (-14, 2, 18):
        c.circle(362 + dx, 796, 7, PINK)

    # fluffy tail peeking out behind the body
    c.circle(358, 734, 24, BELLY, (238, 218, 186))
    c.circle(352, 728, 13, (255, 250, 238))

    # round body leaning hard into the pull (toward the left)
    c.ellipse(252, 686, 118, 108, FUR_DARK)
    c.ellipse(248, 680, 114, 104, FUR_TOP, FUR_BOT)
    # cream belly
    c.ellipse(212, 716, 74, 72, BELLY, (246, 226, 192))
    # back stripe
    c.arc(258, 676, 96, 88, -0.15 * math.pi, 0.62 * math.pi, 26,
          FUR_DARK, 0.55)
    # (the rope itself is held in both paws -- see draw_rope)

    # head, thrust forward and down with effort
    c.circle(176, 586, 100, FUR_DARK)
    c.circle(172, 580, 97, FUR_TOP, FUR_BOT)
    # ears: one up, one flattened back by effort
    c.circle(216, 492, 36, FUR_DARK)
    c.circle(216, 492, 33, FUR_TOP, FUR_BOT)
    c.circle(216, 494, 19, PINK, PINK_DEEP)
    c.ellipse(272, 522, 34, 22, FUR_BOT, FUR_DARK)
    c.ellipse(274, 524, 19, 12, PINK)
    # huge stuffed cheek pouch
    c.ellipse(140, 644, 52, 44, BELLY, (246, 226, 192))
    c.ellipse(122, 630, 28, 22, (255, 250, 238))
    # muzzle + nose pointing the way out
    c.ellipse(96, 596, 40, 32, BELLY, (246, 226, 192))
    c.ellipse(60, 590, 16, 13, PINK_DEEP)
    c.ellipse(55, 585, 6, 4, (255, 196, 198))
    # gritted teeth under the muzzle
    c.rounded_rect(86, 628, 122, 654, 6, (255, 255, 255), (232, 226, 214))
    c.line(104, 630, 104, 652, 4, (196, 186, 170))
    c.line(88, 626, 120, 626, 6, INK)
    # determined eye + slanted brow
    c.circle(152, 566, 13, INK)
    c.circle(147, 561, 5, (255, 255, 255))
    c.line(122, 532, 178, 550, 11, INK)
    # blush of effort
    c.ellipse(196, 620, 26, 15, PINK, alpha=0.55)
    # whiskers swept back
    for y0, y1 in ((580, 562), (594, 592), (606, 620)):
        c.bezier((92, y0), (52, y0 - 4), (28, y1), (12, y1), 4,
                 (255, 252, 244), 0.9)
    # nose back on top of the whisker roots
    c.ellipse(60, 590, 16, 13, PINK_DEEP)
    c.ellipse(55, 585, 6, 4, (255, 196, 198))
    # cape clasp at the throat
    c.circle(252, 600, 14, (246, 198, 92), (206, 152, 56))
    c.circle(248, 596, 5, (255, 232, 160))

    # little arms hauling on the rope over the shoulder
    c.line(262, 656, 330, 640, 34, FUR_BOT)
    c.circle(334, 640, 21, FUR_TOP, FUR_BOT)
    for dx, dy in ((-8, -12), (4, -15), (14, -8)):
        c.circle(334 + dx, 640 + dy, 8, PINK)
    c.line(238, 700, 318, 658, 32, FUR_BOT)
    c.circle(322, 656, 20, FUR_TOP, FUR_BOT)
    for dx, dy in ((-10, -10), (2, -14), (13, -7)):
        c.circle(322 + dx, 656 + dy, 8, PINK)

    # sweat drops flying off
    for x, y, s, ang in ((96, 470, 1.0, -0.6), (168, 436, 0.8, -0.2),
                         (252, 452, 0.9, 0.35), (64, 540, 0.7, -0.9)):
        tip_x = x + 26 * s * math.sin(ang)
        tip_y = y - 30 * s * math.cos(ang)
        c.polygon([(tip_x, tip_y), (x - 13 * s, y + 8 * s),
                   (x + 13 * s, y + 8 * s)], SWEAT)
        c.circle(x, y + 8 * s, 14 * s, SWEAT, (84, 168, 226))
        c.circle(x - 5 * s, y + 3 * s, 5 * s, (225, 245, 255))
    # strain ticks around the head (pure shapes, no lettering)
    for x1, y1, x2, y2 in ((88, 458, 76, 438), (152, 428, 146, 406),
                           (224, 436, 232, 414)):
        c.line(x1, y1, x2, y2, 9, (232, 120, 72), 0.9)


def draw_trail(c):
    # floury drag streak + tiny footprints showing the journey so far
    c.polygon([(380, 806), (700, 788), (700, 826), (380, 838)],
              (250, 240, 222), alpha=0.20)
    prints = [(398, 820), (452, 806), (508, 822), (566, 808),
              (622, 824), (680, 810)]
    for i, (x, y) in enumerate(prints):
        c.ellipse(x, y, 15, 8, (252, 244, 228), alpha=0.8)
        for dx in (-9, 0, 9):
            c.circle(x + dx, y - 11, 4, (252, 244, 228), alpha=0.8)
    # flour puffs kicked up where the pastry scrapes and feet dig in
    for x, y, r in ((428, 788, 26), (462, 800, 20), (402, 802, 17),
                    (118, 800, 18), (380, 796, 16)):
        c.circle(x, y, r, (252, 244, 228), alpha=0.55)
        c.circle(x - r // 3, y - r // 3, r // 2, (255, 252, 242), alpha=0.6)
    # crumbs scattered along the way
    for x, y, r in ((430, 764, 8), (520, 786, 6), (606, 768, 7),
                    (700, 792, 5), (356, 790, 6)):
        c.circle(x, y, r, CROISSANT_MID, CROISSANT_LOW)


def draw_vignette(c):
    # gentle warm darkening toward the corners
    for i in range(26):
        t = i / 26
        alpha = 0.16 * (1 - t)
        inset = i * 7
        c.polygon([(0, inset), (SIZE, inset), (SIZE, inset + 7), (0, inset + 7)],
                  (120, 70, 36), alpha=alpha)
        c.polygon([(0, SIZE - inset - 7), (SIZE, SIZE - inset - 7),
                   (SIZE, SIZE - inset), (0, SIZE - inset)],
                  (90, 50, 26), alpha=alpha)
        c.polygon([(inset, 0), (inset + 7, 0), (inset + 7, SIZE), (inset, SIZE)],
                  (120, 70, 36), alpha=alpha)
        c.polygon([(SIZE - inset - 7, 0), (SIZE - inset, 0),
                   (SIZE - inset, SIZE), (SIZE - inset - 7, SIZE)],
                  (90, 50, 26), alpha=alpha)


def main():
    c = Canvas()
    draw_background(c)
    draw_counter(c)
    draw_trail(c)
    draw_croissant(c)
    draw_hamster(c)
    draw_rope(c)
    draw_vignette(c)
    data = c.to_png_bytes()
    try:
        os.makedirs("/output", exist_ok=True)
        with open("/output/entry.png", "wb") as fh:
            fh.write(data)
    except OSError:
        with open("entry.png", "wb") as fh:
            fh.write(data)


if __name__ == "__main__":
    main()
