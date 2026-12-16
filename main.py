#!/usr/bin/env python3
"""Sofa Fluff Denial — a procedurally drawn editorial cartoon.

A proud golden retriever sits amid the exploded remains of a sofa cushion,
wearing its most innocent expression. Pure standard library: the picture is
rasterised with scanline shape fills at 2x supersampling, box-downsampled,
and written with a hand-rolled PNG encoder (zlib + struct).
"""
import math
import os
import random
import struct
import zlib

SIZE = 1024
SS = 2                      # supersample factor
W = SIZE * SS
H = SIZE * SS
RNG = random.Random(48346)

# ---------------------------------------------------------------- palette
CREAM_WALL = (246, 231, 199)
WALL_SHADE = (238, 216, 178)
FLOOR = (176, 124, 82)
FLOOR_DARK = (148, 100, 64)
RUG = (196, 84, 70)
RUG_IN = (222, 158, 104)
SOFA = (47, 111, 122)
SOFA_DARK = (34, 84, 94)
SOFA_LIGHT = (74, 138, 149)
SOFA_HOLE = (24, 52, 58)
FLUFF = (253, 250, 242)
FLUFF_SHADE = (226, 219, 203)
FLUFF_DEEP = (198, 188, 168)
GOLD = (222, 164, 79)
GOLD_LIGHT = (240, 192, 112)
GOLD_DARK = (186, 128, 52)
EAR = (172, 112, 46)
CREAM_FUR = (250, 230, 188)
INK = (58, 40, 28)
NOSE = (46, 34, 34)
COLLAR = (196, 52, 52)
TAG = (244, 196, 72)
SIGN = (250, 244, 222)
SIGN_EDGE = (150, 108, 66)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    # -- low level -----------------------------------------------------
    def span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 1.0 - alpha
            r, g, b = color
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(self.px[i] * inv + r * alpha)
                self.px[i + 1] = int(self.px[i + 1] * inv + g * alpha)
                self.px[i + 2] = int(self.px[i + 2] * inv + b * alpha)

    # -- shapes (coordinates in 1024-space) ----------------------------
    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self.span(y, x0 * SS, x1 * SS, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(y, cx - dx, cx + dx, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, nodes[i], nodes[i + 1], color, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=1.0):
        self.rect(x0 + r, y0, x1 - r, y1, color, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, color, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color, alpha)

    def line(self, x0, y0, x1, y1, width, color, alpha=1.0):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist * SS))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                        width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=1.0):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=1.0):
        pts = []
        for i in range(41):
            t = i / 40
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + \
                3 * mt * t * t * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + \
                3 * mt * t * t * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        self.polyline(pts, width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
        pts = []
        steps = 48
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color, alpha)


C = Canvas()


# ---------------------------------------------------------------- helpers
def fluff_cloud(cx, cy, scale, puffs=9, seed=0):
    """A cluster of overlapping white puffs with soft grey undersides."""
    rng = random.Random(seed)
    blobs = []
    for _ in range(puffs):
        a = rng.uniform(0, math.tau)
        d = rng.uniform(0, 0.75) * scale
        blobs.append((cx + math.cos(a) * d * 1.5,
                      cy + math.sin(a) * d * 0.62,
                      scale * rng.uniform(0.34, 0.62)))
    blobs.append((cx, cy, scale * 0.66))
    for x, y, r in blobs:                      # shaded underside
        C.circle(x, y + r * 0.34, r, FLUFF_SHADE)
    for x, y, r in blobs:                      # bright top
        C.circle(x, y, r, FLUFF)
    for x, y, r in blobs[::3]:                 # inner curl detail
        C.arc(x, y, r * 0.55, r * 0.4, 200, 340, 3, FLUFF_SHADE)


def fluff_tuft(cx, cy, s, seed=0):
    rng = random.Random(seed)
    for _ in range(6):
        a = rng.uniform(-2.7, -0.4)
        ex, ey = cx + math.cos(a) * s, cy + math.sin(a) * s * 0.8
        C.line(cx, cy, ex, ey, 8, FLUFF)
        C.circle(ex, ey, s * 0.2, FLUFF)
    C.ellipse(cx, cy, s * 0.52, s * 0.36, FLUFF)


def feather(cx, cy, s, angle):
    """One drifting bit of cushion stuffing with a quill."""
    ca, sa = math.cos(angle), math.sin(angle)
    pts = []
    for i in range(25):
        t = i / 24
        wdt = math.sin(t * math.pi) * s * 0.34
        pts.append((cx + ca * (t - 0.5) * s - sa * wdt,
                    cy + sa * (t - 0.5) * s + ca * wdt))
    for i in range(24, -1, -1):
        t = i / 24
        wdt = math.sin(t * math.pi) * s * 0.34
        pts.append((cx + ca * (t - 0.5) * s + sa * wdt,
                    cy + sa * (t - 0.5) * s - ca * wdt))
    C.polygon(pts, FLUFF)
    C.line(cx - ca * s * 0.55, cy - sa * s * 0.55,
           cx + ca * s * 0.55, cy + sa * s * 0.55, 3, FLUFF_DEEP)


# ---------------------------------------------------------------- scene
def room():
    # wall with a gentle vertical gradient
    for y in range(0, 700, 4):
        t = y / 700
        col = tuple(int(CREAM_WALL[i] * (1 - t) + WALL_SHADE[i] * t)
                    for i in range(3))
        C.rect(0, y, 1024, y + 4, col)
    # skirting board + floor
    C.rect(0, 688, 1024, 712, (232, 210, 172))
    C.rect(0, 712, 1024, 1024, FLOOR)
    for i, y in enumerate(range(742, 1024, 46)):
        C.line(0, y, 1024, y, 4, FLOOR_DARK, 0.55)
        for x in range((i * 173) % 340, 1024, 340):
            C.line(x, y - 44, x, y, 4, FLOOR_DARK, 0.4)
    # crooked picture frame (collateral damage)
    C.polygon([(96, 96), (300, 72), (316, 238), (112, 262)], (120, 82, 48))
    C.polygon([(116, 112), (284, 92), (296, 222), (128, 242)],
              (214, 232, 226))
    C.circle(238, 138, 26, (244, 196, 72))
    C.polygon([(128, 242), (196, 168), (246, 214), (296, 222)],
              (120, 168, 128))
    # paw-print smudge on the wall, high up where no innocent dog could reach
    for dx, dy, r in ((0, 0, 17), (-30, -20, 10), (-10, -30, 10),
                      (12, -30, 10), (30, -18, 10)):
        C.ellipse(872 + dx, 176 + dy, r, r * 1.25, (196, 168, 128), 0.75)
    # rug
    C.ellipse(512, 918, 452, 104, RUG)
    C.ellipse(512, 918, 398, 84, RUG_IN)
    C.ellipse(512, 918, 330, 62, RUG)


def sofa():
    # drop shadow
    C.ellipse(512, 806, 452, 58, (120, 78, 48), 0.5)
    # backrest
    C.rrect(118, 318, 906, 618, 64, SOFA_DARK)
    C.rrect(132, 330, 892, 604, 56, SOFA)
    # back cushions: left plump, right slumped and torn
    C.rrect(168, 356, 486, 592, 44, SOFA_LIGHT)
    C.rrect(186, 372, 468, 576, 38, SOFA)
    C.rrect(524, 372, 852, 592, 44, SOFA_DARK)
    # the wound: a dark ripped hole in the right cushion
    hole = [(600, 420), (668, 388), (742, 402), (796, 448), (788, 522),
            (724, 566), (640, 556), (588, 500)]
    C.polygon(hole, SOFA_HOLE)
    # torn fabric flaps curling back
    C.polygon([(600, 420), (668, 388), (646, 452), (596, 478)], SOFA_LIGHT)
    C.polygon([(796, 448), (788, 522), (726, 500), (742, 430)], SOFA)
    C.polygon([(640, 556), (724, 566), (688, 600), (622, 592)], SOFA_LIGHT)
    # stitching around the tear
    for i in range(len(hole)):
        x1, y1 = hole[i]
        x2, y2 = hole[(i + 1) % len(hole)]
        for t in (0.2, 0.5, 0.8):
            C.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, 4, FLUFF_SHADE)
    # seat base + arms
    C.rrect(118, 576, 906, 762, 40, SOFA_DARK)
    C.rrect(140, 588, 884, 736, 34, SOFA)
    C.line(512, 596, 512, 726, 6, SOFA_DARK)
    C.rrect(96, 452, 216, 776, 52, SOFA_DARK)
    C.rrect(112, 466, 202, 756, 44, SOFA)
    C.rrect(808, 452, 928, 776, 52, SOFA_DARK)
    C.rrect(822, 466, 914, 756, 44, SOFA)
    C.ellipse(157, 486, 44, 26, SOFA_LIGHT)
    C.ellipse(868, 486, 44, 26, SOFA_LIGHT)
    # little wooden feet
    for x in (176, 848):
        C.polygon([(x - 18, 758), (x + 18, 758), (x + 10, 800),
                   (x - 10, 800)], (110, 72, 42))
    # a cartoon spring boinging out of the wound
    spring = [(652 + (24 if i % 2 else -24), 548 - i * 19) for i in range(7)]
    C.polyline(spring, 11, (104, 112, 120))
    C.polyline(spring, 6, (188, 196, 204))
    C.circle(652, 428, 12, (188, 196, 204))
    # the deflated cushion shell, draped limply over the left armrest
    C.polygon([(96, 470), (214, 452), (238, 560), (196, 640), (150, 596),
               (118, 648), (92, 560)], SOFA_LIGHT)
    C.polygon([(118, 500), (196, 486), (210, 556), (168, 606), (140, 562),
               (122, 596), (108, 542)], SOFA)
    C.polygon([(140, 522), (178, 514), (186, 552), (154, 570), (136, 548)],
              SOFA_HOLE)
    for t in (0.15, 0.4, 0.65, 0.9):
        C.circle(104 + t * 118, 466 - t * 10, 4, FLUFF_SHADE)
    # fluff erupting from the hole and spilling over the seat, leaving the
    # dark torn hole and fabric flaps visible at its lower-left edge
    fluff_cloud(742, 428, 78, 11, seed=11)
    fluff_cloud(806, 512, 62, 8, seed=13)
    fluff_cloud(700, 640, 80, 10, seed=14)
    fluff_cloud(300, 640, 52, 7, seed=15)
    fluff_cloud(196, 520, 44, 7, seed=16)
    fluff_cloud(868, 470, 40, 6, seed=17)


def dog():
    cx = 452
    # grounding shadow on the rug
    C.ellipse(cx, 946, 300, 44, (140, 62, 50), 0.45)
    # tail sweeping out to the left, very pleased with itself
    C.bezier((340, 842), (206, 884), (138, 796), (190, 690), 56, GOLD_DARK)
    C.bezier((340, 842), (220, 866), (162, 792), (204, 706), 38, GOLD)
    C.bezier((204, 706), (176, 736), (182, 782), (218, 802), 22, CREAM_FUR)
    # haunches
    C.ellipse(cx - 128, 812, 104, 122, GOLD_DARK)
    C.ellipse(cx + 128, 812, 104, 122, GOLD_DARK)
    C.ellipse(cx - 124, 800, 88, 106, GOLD)
    C.ellipse(cx + 124, 800, 88, 106, GOLD)
    # proud upright torso
    C.polygon([(cx - 150, 902), (cx - 132, 640), (cx - 84, 540),
               (cx + 84, 540), (cx + 132, 640), (cx + 150, 902)], GOLD)
    C.ellipse(cx, 700, 148, 196, GOLD)
    # cream chest bib with a zigzag feathered edge
    bib = [(cx - 78, 560), (cx + 78, 560), (cx + 92, 700)]
    for i in range(7):
        x = cx + 92 - i * 30.6
        bib.append((x - 15, 852 if i % 2 == 0 else 806))
    bib.append((cx - 92, 700))
    C.polygon(bib, CREAM_FUR)
    # feathery neck ruff hiding the bib's top edge
    ruff = [(cx - 96, 566)]
    for i in range(9):
        ruff.append((cx - 96 + i * 24, 600 if i % 2 else 566))
    ruff += [(cx + 96, 566), (cx + 80, 528), (cx - 80, 528)]
    C.polygon(ruff, CREAM_FUR)
    # straight, virtuous front legs, shoulders blended into the torso
    for dx in (-62, 62):
        C.ellipse(cx + dx, 726, 40, 58, GOLD)
        C.rrect(cx + dx - 30, 716, cx + dx + 30, 922, 26, GOLD)
        C.line(cx + dx - 18, 760, cx + dx - 18, 900, 10, GOLD_LIGHT, 0.7)
        C.line(cx + dx + 30, 750, cx + dx + 30, 906, 5, GOLD_DARK, 0.6)
        # paw
        C.ellipse(cx + dx, 928, 50, 29, GOLD_LIGHT)
        for t in (-22, 0, 22):
            C.line(cx + dx + t, 916, cx + dx + t, 940, 5, GOLD_DARK)
    # side paws peeking out
    for dx in (-196, 196):
        C.ellipse(cx + dx, 920, 58, 30, GOLD)
        for t in (-24, 0, 24):
            C.line(cx + dx + t, 908, cx + dx + t, 932, 5, GOLD_DARK)
    # fur texture strokes on the body
    rng = random.Random(7)
    for _ in range(46):
        x = cx + rng.uniform(-140, 140)
        y = rng.uniform(600, 880)
        if abs(x - cx) < 96 and y < 850:
            continue
        C.line(x, y, x + rng.uniform(-6, 6), y + rng.uniform(16, 30),
               4, GOLD_DARK, 0.45)
    # collar + tag
    C.arc(cx, 552, 104, 62, 18, 162, 30, COLLAR)
    C.circle(cx, 622, 24, TAG)
    C.circle(cx, 622, 24, TAG)
    C.arc(cx, 622, 15, 15, 0, 360, 4, (196, 148, 40))
    C.circle(cx, 622, 5, (196, 148, 40))

    # ---- head -------------------------------------------------------
    hy = 412
    # floppy ears first (behind skull)
    for sgn in (-1, 1):
        ear = [(cx + sgn * 92, hy - 96), (cx + sgn * 168, hy - 40),
               (cx + sgn * 162, hy + 96), (cx + sgn * 112, hy + 148),
               (cx + sgn * 78, hy + 60)]
        C.polygon(ear, EAR)
        C.ellipse(cx + sgn * 124, hy + 34, 40, 96, EAR)
        C.ellipse(cx + sgn * 116, hy + 22, 24, 70, GOLD_DARK)
    # skull
    C.ellipse(cx, hy, 138, 128, GOLD)
    C.ellipse(cx - 34, hy - 52, 96, 72, GOLD_LIGHT)
    # cheek fluff
    for sgn in (-1, 1):
        C.polygon([(cx + sgn * 96, hy + 40), (cx + sgn * 146, hy + 108),
                   (cx + sgn * 84, hy + 128)], GOLD)
    # muzzle
    C.ellipse(cx + 6, hy + 66, 84, 62, CREAM_FUR)
    C.ellipse(cx + 6, hy + 44, 62, 40, (253, 240, 210))
    # nose, held high
    C.ellipse(cx + 6, hy + 34, 34, 25, NOSE)
    C.ellipse(cx - 6, hy + 26, 12, 8, (140, 120, 118))
    # mouth: a tiny, smug, closed smile shifted to one side
    C.line(cx + 6, hy + 58, cx + 6, hy + 78, 6, INK)
    C.arc(cx - 20, hy + 66, 27, 20, 25, 130, 6, INK)
    C.arc(cx + 32, hy + 66, 27, 20, 50, 155, 6, INK)
    # eyes: innocent side-eye, glancing up and away to the left
    for dx in (-56, 62):
        C.ellipse(cx + dx, hy - 26, 27, 31, (255, 252, 246))
        C.circle(cx + dx - 11, hy - 38, 15, (74, 48, 30))
        C.circle(cx + dx - 11, hy - 38, 8, INK)
        C.circle(cx + dx - 16, hy - 44, 5, (255, 255, 255))
        # upper lid line
        C.arc(cx + dx, hy - 30, 28, 30, 190, 345, 6, INK)
    # raised, angelic eyebrows
    C.arc(cx - 56, hy - 84, 34, 16, 195, 340, 9, GOLD_DARK)
    C.arc(cx + 62, hy - 84, 34, 16, 200, 345, 9, GOLD_DARK)
    # blush of pure innocence
    C.ellipse(cx - 102, hy + 36, 26, 15, (240, 160, 130), 0.55)
    C.ellipse(cx + 112, hy + 36, 26, 15, (240, 160, 130), 0.55)
    # a scrap of sofa fabric still caught at the corner of the mouth
    C.polygon([(cx + 74, hy + 84), (cx + 118, hy + 98), (cx + 102, hy + 138),
               (cx + 70, hy + 118)], SOFA)
    C.line(cx + 78, hy + 96, cx + 104, hy + 124, 4, SOFA_LIGHT)


# tiny stroke font for the hand-lettered sign
GLYPHS = {
    "N": [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    "O": [[(0.15, 0), (0.85, 0), (1, 0.25), (1, 0.75), (0.85, 1),
           (0.15, 1), (0, 0.75), (0, 0.25), (0.15, 0)]],
    "T": [[(0, 0), (1, 0)], [(0.5, 0), (0.5, 1)]],
    "M": [[(0, 1), (0, 0), (0.5, 0.55), (1, 0), (1, 1)]],
    "E": [[(1, 0), (0, 0), (0, 1), (1, 1)], [(0, 0.5), (0.75, 0.5)]],
    "!": [[(0.5, 0), (0.5, 0.68)], [(0.5, 0.92), (0.5, 1)]],
    " ": [],
}


def sign():
    # a cardboard placard propped against the sofa, slightly askew
    board = [(700, 806), (956, 772), (972, 928), (716, 962)]
    C.polygon([(x + 8, y + 12) for x, y in board], (120, 78, 48), 0.45)
    C.polygon(board, SIGN)
    for i in range(4):
        a, b = board[i], board[(i + 1) % 4]
        C.line(a[0], a[1], b[0], b[1], 9, SIGN_EDGE)
    text = "NOT ME!"
    x, y, w, h, gap = 726, 822, 27, 62, 7
    for ch in text:
        for stroke in GLYPHS[ch]:
            pts = [(x + px * w, y + py * h - (x - 726) * 0.13)
                   for px, py in stroke]
            C.polyline(pts, 10, (150, 52, 44))
        x += w + gap
    # small paw print stamped under the words, like a signature
    for dx, dy, r in ((0, 0, 11), (-19, -13, 6), (-6, -19, 6),
                      (7, -19, 6), (19, -12, 6)):
        C.ellipse(836 + dx, 922 + dy, r, r * 1.25, (150, 52, 44), 0.8)


def foreground_fluff():
    # drifts on the floor and rug
    fluff_cloud(206, 872, 78, 10, seed=21)
    fluff_cloud(660, 884, 66, 9, seed=22)
    fluff_cloud(120, 780, 52, 8, seed=23)
    fluff_cloud(918, 812, 56, 8, seed=24)
    fluff_cloud(452, 972, 70, 9, seed=25)
    fluff_cloud(310, 946, 48, 7, seed=26)
    # scattered tufts
    rng = random.Random(31)
    for i in range(26):
        x = rng.uniform(50, 980)
        y = rng.uniform(700, 985)
        if 300 < x < 610 and y < 940:
            continue
        fluff_tuft(x, y, rng.uniform(16, 34), seed=100 + i)
    # a slightly crooked halo, for a dog this innocent
    halo = [(452 + 86 * math.cos(a), 238 + 24 * math.sin(a) - 14 * math.cos(a))
            for a in [i * math.tau / 40 for i in range(41)]]
    C.polyline(halo, 13, (214, 164, 44), 0.9)
    C.polyline(halo, 7, (250, 210, 92))
    for sx, sy in ((322, 218), (588, 196), (556, 268)):
        C.line(sx - 13, sy, sx + 13, sy, 6, (250, 210, 92))
        C.line(sx, sy - 13, sx, sy + 13, 6, (250, 210, 92))
    # stuffing on the dog itself: a toupee of fluff, fluff on the paws
    fluff_cloud(452, 292, 44, 7, seed=41)
    fluff_cloud(388, 936, 30, 6, seed=42)
    fluff_cloud(524, 930, 26, 6, seed=43)
    fluff_tuft(560, 470, 30, seed=44)
    fluff_tuft(338, 500, 26, seed=45)
    # drifting feathers in the air
    for x, y, s, a in ((196, 300, 64, 0.6), (806, 240, 74, -0.5),
                       (660, 150, 54, 0.9), (330, 168, 48, -0.8),
                       (902, 392, 56, 0.4), (120, 520, 50, -0.4),
                       (560, 252, 44, 1.2)):
        feather(x, y, s, a)
    # tiny airborne bits
    rng = random.Random(53)
    for _ in range(40):
        C.circle(rng.uniform(40, 990), rng.uniform(90, 760),
                 rng.uniform(3, 8), FLUFF, 0.9)


def render():
    room()
    sofa()
    dog()
    foreground_fluff()
    sign()          # placard in front, so the denial reads at a glance
    # one last puff spilling over the sign's lower corner
    fluff_cloud(726, 952, 34, 6, seed=61)
    # soft vignette to seat the cartoon in its frame
    for i in range(26):
        a = 0.012 * (26 - i)
        C.rect(0, i * 2, 1024, i * 2 + 2, (90, 60, 36), a)
        C.rect(0, 1022 - i * 2, 1024, 1024 - i * 2, (90, 60, 36), a)
        C.rect(i * 2, 0, i * 2 + 2, 1024, (90, 60, 36), a)
        C.rect(1022 - i * 2, 0, 1024 - i * 2, 1024, (90, 60, 36), a)


# ---------------------------------------------------------------- output
def downsample():
    out = bytearray(SIZE * SIZE * 3)
    src = C.px
    for y in range(SIZE):
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        dst = y * SIZE * 3
        for x in range(SIZE):
            s0 = r0 + x * 6
            s1 = r1 + x * 6
            d = dst + x * 3
            out[d] = (src[s0] + src[s0 + 3] + src[s1] + src[s1 + 3]) >> 2
            out[d + 1] = (src[s0 + 1] + src[s0 + 4] +
                          src[s1 + 1] + src[s1 + 4]) >> 2
            out[d + 2] = (src[s0 + 2] + src[s0 + 5] +
                          src[s1 + 2] + src[s1 + 5]) >> 2
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, 0o644)
    return len(png)


def main():
    render()
    path = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    size = write_png(path, downsample())
    print(f"wrote {path}: {SIZE}x{SIZE}, {size} bytes")


if __name__ == "__main__":
    main()
