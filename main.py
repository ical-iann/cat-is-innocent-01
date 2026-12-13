#!/usr/bin/env python3
"""One Image: The Cat Is Innocent.

Pure-stdlib PNG renderer (zlib + struct) with a tiny supersampling
rasterizer, so the picture is byte-identical on any Python 3 install.

The joke: an orange cat sits primly under a tilted halo, eyes wide and
looking anywhere but at the evidence, while a trail of bright-blue
pawprints leads straight from a tipped paint can to its one blue paw.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)

# ---------------------------------------------------------------- colours
INK = (52, 36, 30)          # cartoon outline
WALL = (250, 238, 214)
WALL_D = (242, 222, 186)
FLOOR = (196, 138, 92)
FLOOR_D = (172, 114, 72)
RUG = (252, 244, 226)
RUG_RING = (206, 84, 74)
ORANGE = (244, 150, 52)
ORANGE_D = (216, 112, 34)
CREAM = (255, 240, 214)
PINK = (246, 150, 160)
PINK_D = (226, 104, 122)
BLUE = (28, 96, 230)        # the paint: the one incriminating clue
BLUE_L = (96, 156, 250)
BLUE_D = (16, 62, 168)
GOLD = (252, 196, 56)
GOLD_D = (226, 158, 32)
SILVER = (198, 206, 214)
SILVER_D = (146, 158, 170)
TEAL = (28, 140, 140)
WHITE = (255, 253, 248)
SHADOW = (120, 80, 52)


def _px(x, y, c, a=255):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        if a >= 255:
            buf[i], buf[i + 1], buf[i + 2] = c
        else:
            t = a / 255.0
            buf[i] = int(buf[i] * (1 - t) + c[0] * t)
            buf[i + 1] = int(buf[i + 1] * (1 - t) + c[1] * t)
            buf[i + 2] = int(buf[i + 2] * (1 - t) + c[2] * t)


def rect(x0, y0, x1, y1, c, a=255):
    for y in range(int(y0 * SS), int(y1 * SS)):
        for x in range(int(x0 * SS), int(x1 * SS)):
            _px(x, y, c, a)


def ellipse(cx, cy, rx, ry, c, a=255):
    x0, x1 = int((cx - rx) * SS), int((cx + rx) * SS) + 1
    y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS) + 1
    for y in range(y0, y1):
        dy = (y / SS - cy) / ry
        if abs(dy) > 1:
            continue
        span = rx * math.sqrt(1 - dy * dy)
        for x in range(int((cx - span) * SS), int((cx + span) * SS) + 1):
            _px(x, y, c, a)


def ellipse_o(cx, cy, rx, ry, c, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, INK)
    ellipse(cx, cy, rx, ry, c)


def rot_ellipse(cx, cy, rx, ry, ang, c, a=255):
    """Ellipse rotated by ang radians."""
    r = max(rx, ry)
    ca, sa = math.cos(ang), math.sin(ang)
    for y in range(int((cy - r) * SS), int((cy + r) * SS) + 1):
        for x in range(int((cx - r) * SS), int((cx + r) * SS) + 1):
            dx, dy = x / SS - cx, y / SS - cy
            u = (dx * ca + dy * sa) / rx
            v = (-dx * sa + dy * ca) / ry
            if u * u + v * v <= 1:
                _px(x, y, c, a)


def line(x1, y1, x2, y2, w, c, a=255):
    """Thick round-capped segment."""
    r = w / 2
    x0, x1b = int((min(x1, x2) - r) * SS), int((max(x1, x2) + r) * SS) + 1
    y0, y1b = int((min(y1, y2) - r) * SS), int((max(y1, y2) + r) * SS) + 1
    vx, vy = x2 - x1, y2 - y1
    vv = vx * vx + vy * vy or 1
    for y in range(y0, y1b):
        for x in range(x0, x1b):
            px, py = x / SS, y / SS
            t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / vv))
            dx, dy = px - (x1 + t * vx), py - (y1 + t * vy)
            if dx * dx + dy * dy <= r * r:
                _px(x, y, c, a)


def poly(pts, c, ow=0):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
        py = y / SS
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= py < y2) or (y2 <= py < y1):
                nodes.append(x1 + (py - y1) / (y2 - y1) * (x2 - x1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            for x in range(int(nodes[i] * SS), int(nodes[i + 1] * SS) + 1):
                _px(x, y, c)
    if ow:
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            line(x1, y1, x2, y2, ow, INK)


def arc(cx, cy, rx, ry, a0, a1, w, c):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
    prev = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(t), cy + ry * math.sin(t))
        if prev:
            line(prev[0], prev[1], p[0], p[1], w, c)
        prev = p


def pawprint(cx, cy, s, ang, c=BLUE):
    """One print in the classic icon pose: pad below, four toes arced
    above it, the whole print tilted by ang toward the cat."""
    ca, sa = math.cos(ang), math.sin(ang)

    def place(dx, dy, rx, ry):
        rot_ellipse(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca,
                    rx, ry, ang, c)

    place(0, 0.38 * s, s * 0.62, s * 0.48)               # pad
    for dx, dy in ((-0.78, -0.28), (-0.30, -0.60),
                   (0.30, -0.60), (0.78, -0.28)):
        place(dx * s, dy * s, s * 0.27, s * 0.36)        # toes


# ------------------------------------------------------------------- scene
def draw():
    # room
    rect(0, 0, W, 712, WALL)
    rect(0, 712, W, H, FLOOR)
    rect(0, 690, W, 716, WALL_D)
    line(0, 716, W, 716, 6, INK)
    for y in (790, 872, 954):                            # floor boards
        line(0, y, W, y, 4, FLOOR_D)
    for x, y in ((180, 716), (520, 790), (860, 716), (330, 872),
                 (700, 954), (90, 954)):
        line(x, y, x, y + 78, 4, FLOOR_D)

    # a small framed fish on the wall, minding its own business
    rect(96, 108, 316, 300, TEAL)
    rect(116, 128, 296, 280, WHITE)
    poly([(150, 204), (228, 162), (228, 246)], ORANGE, ow=6)
    ellipse_o(238, 204, 34, 26, ORANGE, ow=5)
    ellipse(252, 196, 5, 5, INK)
    for (x0, y0, x1, y1) in ((96, 108, 316, 108), (316, 108, 316, 300),
                             (316, 300, 96, 300), (96, 300, 96, 108)):
        line(x0, y0, x1, y1, 8, INK)

    # rug
    ellipse(590, 908, 400, 104, RUG_RING)
    ellipse(590, 908, 372, 88, RUG)
    ellipse(590, 908, 300, 62, RUG_RING, a=70)

    # shadows
    ellipse(650, 928, 230, 42, SHADOW, a=110)
    ellipse(215, 872, 170, 34, SHADOW, a=110)

    # ---- the evidence: tipped paint can, spill, pawprint trail
    for cx, cy, rx, ry in ((225, 862, 128, 44), (140, 892, 88, 32),
                           (305, 890, 74, 30), (240, 832, 92, 32)):
        ellipse(cx, cy, rx, ry, BLUE)
    ellipse(195, 848, 56, 13, BLUE_L)
    ellipse(300, 884, 36, 10, BLUE_L)

    # can lying on its side, mouth toward the spill
    poly([(96, 648), (292, 612), (322, 758), (126, 796)], SILVER, ow=8)
    poly([(150, 638), (226, 624), (248, 774), (172, 788)], BLUE, ow=0)
    poly([(150, 638), (226, 624), (248, 774), (172, 788)], BLUE, ow=0)
    line(150, 638, 172, 788, 6, INK)
    line(226, 624, 248, 774, 6, INK)
    rot_ellipse(307, 685, 34, 76, -0.24, SILVER_D)      # rim
    rot_ellipse(307, 685, 25, 64, -0.24, BLUE_D)         # paint inside
    rot_ellipse(300, 660, 12, 30, -0.24, BLUE_L)
    line(318, 748, 332, 822, 20, BLUE)                  # drip to puddle
    line(292, 756, 292, 828, 13, BLUE)
    ellipse_o(112, 918, 56, 20, SILVER, ow=6)            # lid on the floor
    ellipse(100, 912, 30, 10, BLUE)

    # (the pawprint trail is drawn last, in the foreground)

    # ---- the suspect
    # tail curling round the front, tip tucked neatly
    tail = [(800, 800), (868, 845), (856, 902)]
    for wdt, c in ((58, INK), (43, ORANGE)):
        for i in range(len(tail) - 1):
            line(tail[i][0], tail[i][1], tail[i + 1][0], tail[i + 1][1],
                 wdt, c)
    for x, y, x2, y2 in ((840, 852, 814, 882), (850, 898, 818, 912)):
        line(x, y, x2, y2, 12, ORANGE_D)

    # body, haunches, belly
    ellipse_o(640, 688, 188, 218, ORANGE, ow=8)
    ellipse_o(486, 842, 62, 84, ORANGE, ow=7)
    ellipse_o(794, 842, 62, 84, ORANGE, ow=7)
    ellipse(640, 726, 112, 164, CREAM)
    for x, y in ((500, 640), (492, 716), (780, 640), (788, 716)):
        line(x - 26, y, x + 26, y + 10, 15, ORANGE_D)

    # front legs sitting primly together; the left paw is blue
    ellipse_o(576, 798, 44, 112, ORANGE, ow=7)
    ellipse_o(704, 798, 44, 112, ORANGE, ow=7)
    ellipse_o(576, 908, 60, 34, BLUE, ow=7)              # caught blue-pawed
    ellipse_o(704, 908, 60, 34, CREAM, ow=7)
    for x in (552, 576, 600):
        line(x, 892, x, 916, 6, BLUE_D)
    for x in (680, 704, 728):
        line(x, 892, x, 916, 6, INK)

    # ears
    poly([(508, 318), (528, 168), (632, 248)], ORANGE, ow=8)
    poly([(772, 318), (752, 168), (648, 248)], ORANGE, ow=8)
    poly([(532, 292), (544, 208), (600, 252)], PINK)
    poly([(748, 292), (736, 208), (680, 252)], PINK)

    # head
    ellipse_o(640, 384, 168, 156, ORANGE, ow=8)
    for dx in (-52, 0, 52):                              # forehead stripes
        line(640 + dx, 238, 640 + dx, 282, 16, ORANGE_D)
    ellipse(640, 452, 88, 58, CREAM)                     # muzzle
    ellipse(516, 438, 34, 20, PINK, a=170)               # blush
    ellipse(764, 438, 34, 20, PINK, a=170)

    # wide innocent eyes, looking up and away from the evidence
    for cx in (576, 704):
        ellipse_o(cx, 372, 36, 44, WHITE, ow=6)
        ellipse(cx - 12, 356, 17, 20, INK)
        ellipse(cx - 18, 348, 6, 7, WHITE)
        arc(cx, 322, 40, 22, math.pi * 1.15, math.pi * 1.85, 9, INK)

    # nose and tiny blameless mouth
    poly([(622, 434), (658, 434), (640, 454)], PINK_D, ow=5)
    arc(622, 452, 18, 14, 0.15 * math.pi, 0.95 * math.pi, 7, INK)
    arc(658, 452, 18, 14, 0.05 * math.pi, 0.85 * math.pi, 7, INK)

    # whiskers
    for x1, y1, x2, y2 in ((548, 438, 448, 420), (548, 458, 452, 462),
                           (732, 438, 832, 420), (732, 458, 828, 462)):
        line(x1, y1, x2, y2, 6, INK)

    # collar and bell
    arc(640, 512, 104, 52, 0.12 * math.pi, 0.88 * math.pi, 26, TEAL)
    ellipse_o(640, 572, 24, 24, GOLD, ow=6)
    ellipse(640, 580, 6, 6, GOLD_D)

    # the halo, tilted just a little
    for i in range(49):
        t = 2 * math.pi * i / 48
        x = 640 + 108 * math.cos(t)
        y = 128 + 27 * math.sin(t) - 14 * math.cos(t)
        ellipse(x, y, 15, 15, GOLD_D)
    for i in range(49):
        t = 2 * math.pi * i / 48
        x = 640 + 108 * math.cos(t)
        y = 124 + 27 * math.sin(t) - 14 * math.cos(t)
        ellipse(x, y, 12, 12, GOLD)

    # a few sparkles around the halo, selling the innocence a bit hard
    def sparkle(cx, cy, r):
        w = r * 0.22
        poly([(cx, cy - r), (cx + w, cy - w), (cx + r, cy),
              (cx + w, cy + w), (cx, cy + r), (cx - w, cy + w),
              (cx - r, cy), (cx - w, cy - w)], GOLD)
        ellipse(cx, cy, w * 0.9, w * 0.9, WHITE)

    sparkle(472, 96, 24)
    sparkle(812, 84, 19)
    sparkle(836, 176, 14)

    # the trail itself, in the clear foreground of the rug, marching
    # from the spill straight to the one blue paw
    pawprint(356, 934, 38, 0.35)
    pawprint(430, 964, 38, 0.18)
    pawprint(496, 938, 36, 0.38)


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)                         # filter: none
        y0 = y * SS
        for x in range(W):
            x0 = x * SS
            r = g = b = 0
            for dy in range(SS):
                i = ((y0 + dy) * SW + x0) * 3
                for dx in range(SS):
                    j = i + dx * 3
                    r += buf[j]
                    g += buf[j + 1]
                    b += buf[j + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    draw()
    write_png(os.environ.get("OUTPUT_PATH", "/output/entry.png"))


if __name__ == "__main__":
    main()
