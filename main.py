#!/usr/bin/env python3
"""Original stdlib-only illustration: corgi astronaut slurping ramen."""
import math, os, struct, zlib

S = 2
W = H = 1024
SW, SH = W * S, H * S
buf = bytearray(SW * SH * 3)

def C(hexs):
    return tuple(int(hexs[i:i+2], 16) for i in (0, 2, 4))

INK = C("26324a"); WHITE = C("ffffff"); CREAM = C("fff6e8")
_TABLES = {}

def blend(dst, src, a):
    return tuple(int(dst[i] * (1 - a) + src[i] * a) for i in range(3))

def span(x0, x1, y, col, alpha=1.0):
    if y < 0 or y >= SH:
        return
    x0 = max(0, int(x0)); x1 = min(SW - 1, int(x1))
    if x1 < x0:
        return
    o = (y * SW + x0) * 3
    if alpha >= 1.0:
        buf[o:o + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
    else:
        # Fast alpha blend via per-channel translation tables (C-speed).
        n = x1 - x0 + 1
        seg = bytes(buf[o:o + n * 3])
        out = bytearray(n * 3)
        key = (col, alpha)
        tables = _TABLES.get(key)
        if tables is None:
            tables = [bytes(int(v * (1 - alpha) + col[ch] * alpha) for v in range(256))
                      for ch in range(3)]
            _TABLES[key] = tables
        for ch in range(3):
            out[ch::3] = seg[ch::3].translate(tables[ch])
        buf[o:o + n * 3] = out

def rect(x, y, w, h, col, alpha=1.0):
    for yy in range(int(y*S), int((y+h)*S)):
        span(x*S, (x+w)*S - 1, yy, col, alpha)

def ellipse(cx, cy, rx, ry, col, alpha=1.0, clip=None):
    for yy in range(int((cy-ry)*S), int((cy+ry)*S) + 1):
        dy = (yy / S - cy) / ry
        if abs(dy) > 1:
            continue
        dx = rx * math.sqrt(max(0.0, 1 - dy*dy))
        x0, x1 = (cx-dx)*S, (cx+dx)*S
        if clip:
            ccx, ccy, cr = clip
            ddy = yy / S - ccy
            if abs(ddy) > cr:
                continue
            cdx = cr * math.sqrt(max(0.0, 1 - (ddy/cr)**2))
            x0 = max(x0, (ccx-cdx)*S); x1 = min(x1, (ccx+cdx)*S)
        span(x0, x1, yy, col, alpha)

def rellipse(cx, cy, rx, ry, deg, col, alpha=1.0):
    # Analytic scanline spans (fast): solve the rotated-ellipse quadratic per row.
    a = math.radians(deg); ca, sa = math.cos(a), math.sin(a)
    R = max(rx, ry)
    A = (ca/rx)**2 + (sa/ry)**2
    for yy in range(int((cy-R)*S), int((cy+R)*S) + 1):
        py = yy/S - cy
        B = 2*py*ca*sa*(1/rx**2 - 1/ry**2)
        Cc = (py*sa/rx)**2 + (py*ca/ry)**2 - 1
        disc = B*B - 4*A*Cc
        if disc < 0:
            continue
        root = math.sqrt(disc)
        span((cx + (-B-root)/(2*A))*S, (cx + (-B+root)/(2*A))*S, yy, col, alpha)

def poly(pts, col, alpha=1.0):
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)*S), int(max(ys)*S) + 1):
        y = yy / S; xs = []
        for i in range(len(pts)):
            x1, y1 = pts[i]; x2, y2 = pts[(i+1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y-y1) * (x2-x1) / (y2-y1))
        xs.sort()
        for i in range(0, len(xs)-1, 2):
            span(xs[i]*S, xs[i+1]*S, yy, col, alpha)

def line(x1, y1, x2, y2, w, col, alpha=1.0):
    # Capsule as a rotated rectangle plus round caps (fast scanline fill).
    d = math.hypot(x2-x1, y2-y1) or 1.0
    nx, ny = -(y2-y1)/d*w/2, (x2-x1)/d*w/2
    poly([(x1+nx, y1+ny), (x2+nx, y2+ny), (x2-nx, y2-ny), (x1-nx, y1-ny)], col, alpha)
    ellipse(x1, y1, w/2, w/2, col, alpha)
    ellipse(x2, y2, w/2, w/2, col, alpha)

def curve(pts, w, col, alpha=1.0):
    for i in range(len(pts)-1):
        line(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], w, col, alpha)

def ring(cx, cy, r, w, col, alpha=1.0):
    for yy in range(int((cy-r-w)*S), int((cy+r+w)*S) + 1):
        dy = yy/S - cy
        for rr, sign in ((r+w/2, 1),):
            pass
        if abs(dy) > r + w/2:
            continue
        outer = math.sqrt(max(0.0, (r+w/2)**2 - dy*dy))
        inner = math.sqrt(max(0.0, (r-w/2)**2 - dy*dy)) if abs(dy) < r-w/2 else 0
        if inner:
            span((cx-outer)*S, (cx-inner)*S, yy, col, alpha)
            span((cx+inner)*S, (cx+outer)*S, yy, col, alpha)
        else:
            span((cx-outer)*S, (cx+outer)*S, yy, col, alpha)

def arc(cx, cy, r, a0, a1, w, col, alpha=1.0):
    steps = max(8, int(abs(a1-a0) * r / 4))
    pts = [(cx + r*math.cos(math.radians(a0+(a1-a0)*i/steps)),
            cy + r*math.sin(math.radians(a0+(a1-a0)*i/steps))) for i in range(steps+1)]
    curve(pts, w, col, alpha)

def wavy(x1, y1, x2, y2, amp, waves, w, col):
    pts = []
    for i in range(61):
        t = i/60
        x = x1+(x2-x1)*t + math.sin(t*waves*2*math.pi)*amp*(1-t*0.4)
        y = y1+(y2-y1)*t + math.cos(t*waves*2*math.pi)*amp*0.35
        pts.append((x, y))
    curve(pts, w+5, C("d9902f"))
    curve(pts, w, col)

def draw():
    # cabin wall gradient
    top, bot = C("17475e"), C("0d2c40")
    for y in range(H):
        col = blend(top, bot, y/H)
        rect(0, y, W, 1, col)
    # wall panels
    for x in (70, 950):
        rect(x, 0, 6, H, C("0a2436"))
    rect(0, 905, W, 6, C("0a2436"))
    for x, y in [(120,120),(120,850),(920,850),(90,500)]:
        ellipse(x, y, 10, 10, C("7fb3c8")); ellipse(x-3, y-3, 4, 4, WHITE)

    # round window with Earth
    wx, wy, wr = 705, 300, 252
    ellipse(wx, wy, wr+34, wr+34, INK)
    ellipse(wx, wy, wr+24, wr+24, C("9fc6d4"))
    ellipse(wx, wy, wr, wr, C("071527"))
    seed = 7
    for i in range(90):
        seed = (seed * 1103515245 + 12345) % (2**31)
        sx = wx - wr + (seed % (2*wr)); sy = wy - wr + ((seed >> 8) % (2*wr))
        if math.hypot(sx-wx, sy-wy) < wr-12:
            r = 2 + seed % 3
            ellipse(sx, sy, r, r, WHITE)
    clip = (wx, wy, wr)
    ellipse(790, 500, 205, 205, C("2f8fe8"), clip=clip)
    ellipse(720, 430, 95, 55, C("43c46a"), clip=clip)
    ellipse(850, 500, 80, 48, C("43c46a"), clip=clip)
    ellipse(760, 545, 110, 42, C("35a85c"), clip=clip)
    ellipse(700, 485, 90, 24, WHITE, 0.85, clip)
    ellipse(855, 425, 75, 20, WHITE, 0.8, clip)
    ellipse(680, 405, 55, 34, C("43c46a"), clip=clip)
    ellipse(905, 545, 70, 36, C("2f8fe8"), 0.55, clip)
    ellipse(790, 500, 205, 205, C("9fd8ff"), 0.10, clip)
    arc(790, 500, 196, 120, 215, 14, WHITE, 0.35)
    ring(wx, wy, wr+10, 10, C("d9eef5"))
    for a in range(0, 360, 45):
        bx = wx + (wr+24)*math.cos(math.radians(a)); by = wy + (wr+24)*math.sin(math.radians(a))
        ellipse(bx, by, 9, 9, C("527d90")); ellipse(bx-3, by-3, 3, 3, WHITE)

    # floating props
    ellipse(150, 250, 26, 26, C("ffcf4d")); ring(150, 250, 26, 5, INK)
    line(150, 250, 150, 232, 6, INK); line(150, 250, 164, 258, 6, INK)
    poly([(120,700),(190,675),(205,730),(135,755)], C("ff7a59"))
    poly([(120,700),(190,675),(205,730),(135,755)], C("ff7a59"))
    ellipse(162, 714, 22, 15, CREAM)
    for x, y, r, col in [(250,150,9,"ffd166"),(880,700,11,"7ee0c3"),(150,560,8,"ff9fb2"),(905,620,7,"ffd166")]:
        ellipse(x, y, r, r, C(col))

    # backpack behind corgi
    rellipse(300, 610, 95, 150, -18, INK)
    rellipse(300, 610, 86, 141, -18, C("d7e6ee"))
    rellipse(292, 560, 52, 70, -18, C("ff8a3d"))
    ellipse(300, 690, 30, 30, C("35b6c9")); ring(300, 690, 30, 6, INK)

    # tail nub + legs (short, kicking)
    ellipse(255, 735, 48, 42, INK); ellipse(255, 735, 40, 34, C("f2a65a"))
    ellipse(252, 728, 20, 17, CREAM)
    # left leg
    line(400, 760, 330, 845, 74, INK); line(400, 760, 330, 845, 62, WHITE)
    rellipse(318, 862, 58, 34, -25, INK); rellipse(318, 862, 50, 27, -25, C("ff8a3d"))
    # right leg
    line(520, 765, 600, 840, 74, INK); line(520, 765, 600, 840, 62, WHITE)
    rellipse(622, 855, 58, 34, 20, INK); rellipse(622, 855, 50, 27, 20, C("ff8a3d"))

    # suit body, tilted as if floating
    rellipse(450, 640, 198, 168, -14, INK)
    rellipse(450, 640, 188, 158, -14, WHITE)
    rellipse(470, 665, 128, 112, -14, C("eef6fa"))
    # chest control pack
    poly([(405,600),(505,585),(520,665),(420,682)], INK)
    poly([(412,606),(498,592),(511,658),(427,672)], C("33566e"))
    for x, y, col in [(445,622,"ff5d5d"),(478,618,"ffd166"),(455,648,"5ee08a")]:
        ellipse(x, y, 13, 13, C(col))
    rect(482, 638, 26, 10, C("9fd8ff"))
    # suit stripes
    arc(450, 640, 165, 120, 205, 18, C("ff8a3d"))
    arc(450, 640, 165, -35, 35, 18, C("35b6c9"))

    # left arm waving / balancing
    line(315, 600, 215, 505, 70, INK); line(315, 600, 215, 505, 58, WHITE)
    ellipse(202, 492, 42, 42, INK); ellipse(202, 492, 34, 34, C("f2a65a"))
    for dx, dy in [(-22,-24),(0,-32),(24,-22)]:
        ellipse(202+dx, 492+dy, 13, 18, INK); ellipse(202+dx, 492+dy, 9, 14, C("f2a65a"))

    # head: big rounded corgi ears first (revision: wider, less pointy)
    poly([(330,360),(285,215),(330,190),(435,265)], INK)
    poly([(338,348),(303,228),(335,210),(420,275)], C("f2a65a"))
    poly([(345,325),(325,250),(350,238),(398,290)], C("ffb3c1"))
    poly([(570,360),(615,215),(570,190),(465,265)], INK)
    poly([(562,348),(597,228),(565,210),(480,275)], C("f2a65a"))
    poly([(555,325),(575,250),(550,238),(502,290)], C("ffb3c1"))
    ellipse(450, 405, 142, 132, INK)
    ellipse(450, 405, 133, 123, C("f2a65a"))
    # white blaze + muzzle
    rellipse(450, 395, 52, 105, 0, CREAM)
    ellipse(450, 472, 82, 58, CREAM)
    ellipse(365, 455, 34, 24, C("ffb3c1"), 0.75)
    ellipse(535, 455, 34, 24, C("ffb3c1"), 0.75)
    # happy closed eyes (arcs)
    arc(390, 408, 26, 195, 345, 11, INK)
    arc(512, 408, 26, 195, 345, 11, INK)
    # brows
    arc(390, 372, 24, 210, 330, 8, C("b96a2e"))
    arc(512, 372, 24, 210, 330, 8, C("b96a2e"))
    # nose + open slurping mouth + tongue
    rellipse(450, 452, 30, 21, 0, INK)
    ellipse(440, 445, 9, 6, WHITE)
    ellipse(450, 505, 34, 28, INK)
    ellipse(450, 512, 24, 19, C("8c3b4a"))
    rellipse(450, 528, 20, 13, 0, C("ff8fa3"))

    # helmet bubble ring + glass shine (over head, mostly transparent)
    ring(450, 400, 178, 16, C("cfeaf5"), 0.95)
    ring(450, 400, 178, 5, WHITE, 0.9)
    arc(450, 400, 150, 150, 235, 20, WHITE, 0.35)
    arc(450, 400, 158, -55, -15, 12, WHITE, 0.25)
    # revision: two small orange helmet latch tabs at the sides of the neck
    rellipse(322, 540, 26, 16, 35, INK); rellipse(322, 540, 20, 11, 35, C("ff8a3d"))
    rellipse(578, 540, 26, 16, -35, INK); rellipse(578, 540, 20, 11, -35, C("ff8a3d"))
    # paw-print mission patch on the suit belly
    ellipse(545, 735, 34, 34, C("35b6c9")); ring(545, 735, 34, 5, INK)
    ellipse(545, 745, 15, 12, WHITE)
    for dx, dy in [(-18,-8),(-6,-16),(7,-16),(18,-8)]:
        ellipse(545+dx, 735+dy, 6, 8, WHITE)

    # right arm reaching to ramen, holding chopsticks
    line(575, 620, 665, 565, 70, INK); line(575, 620, 665, 565, 58, WHITE)
    ellipse(678, 558, 40, 40, INK); ellipse(678, 558, 32, 32, C("f2a65a"))

    # ramen cup floating
    poly([(610,690),(810,690),(772,845),(648,845)], INK)
    poly([(620,698),(800,698),(766,835),(654,835)], C("e8452c"))
    poly([(638,760),(782,760),(766,835),(654,835)], C("fff3d6"))
    # revision: noodle-swirl emblem on the cup instead of concentric rings
    arc(710, 800, 34, 0, 330, 10, C("e8452c"))
    arc(710, 800, 20, 40, 360, 9, C("f7b733"))
    arc(710, 800, 9, 90, 380, 7, C("e8452c"))
    ellipse(710, 692, 108, 38, INK)
    ellipse(710, 690, 100, 32, C("f7b733"))
    ellipse(710, 686, 88, 26, C("ffd166"))
    # noodle mound curls
    for cx, cy, r in [(655,680,24),(705,668,28),(758,682,22),(680,692,20),(735,694,18)]:
        arc(cx, cy, r, 180, 360, 9, C("fff0b3"))
        arc(cx, cy, r*0.55, 180, 360, 7, C("f7b733"))
    # egg, peas, carrot in cup
    ellipse(770, 678, 26, 18, WHITE); ellipse(770, 678, 13, 10, C("ffb703"))
    for x, y in [(640,700),(675,705),(745,705)]:
        ellipse(x, y, 10, 10, C("43c46a"))
    poly([(700,700),(722,700),(711,718)], C("ff8a3d"))

    # chopsticks from paw into noodles
    line(678, 558, 735, 672, 13, INK); line(678, 558, 735, 672, 8, C("b96a2e"))
    line(700, 545, 765, 665, 13, INK); line(700, 545, 765, 665, 8, C("d9902f"))

    # floating noodle strands from cup to mouth
    wavy(700, 670, 470, 505, 26, 3, 11, C("fff0b3"))
    wavy(735, 665, 485, 512, 20, 4, 9, C("ffe08a"))
    wavy(665, 675, 455, 500, 18, 3, 8, C("fff6c9"))
    # stray zero-g noodle curls + droplets
    arc(845, 600, 30, 0, 300, 10, C("fff0b3"))
    arc(845, 600, 16, 30, 320, 8, C("ffe08a"))
    arc(600, 300, 24, 40, 330, 9, C("ffe08a"))
    arc(600, 300, 12, 70, 340, 7, C("fff0b3"))
    for x, y, r in [(580,470,11),(620,420,8),(555,540,7),(830,520,9),(500,250,8)]:
        ellipse(x, y, r, r, C("9fd8ff")); ellipse(x-r//3, y-r//3, max(2,r//3), max(2,r//3), WHITE)
    for x, y in [(855,665),(575,360),(240,390)]:
        ellipse(x, y, 12, 12, C("43c46a")); ellipse(x-4, y-4, 4, 4, WHITE)

    # motion / float sparkles
    for cx, cy, r in [(180,360,22),(890,790,26),(330,150,18)]:
        line(cx-r, cy, cx+r, cy, 7, C("ffd166")); line(cx, cy-r, cx, cy+r, 7, C("ffd166"))
        ellipse(cx, cy, 7, 7, WHITE)

def save(path):
    # box downsample 2x2
    raw = bytearray()
    stride = SW * 3
    for y in range(H):
        raw.append(0)
        r0 = (y * S) * stride
        row0 = bytes(buf[r0:r0 + stride])
        row1 = bytes(buf[r0 + stride:r0 + 2 * stride])
        out = bytearray(W * 3)
        for ch in range(3):
            a = row0[ch::6]; b = row0[ch+3::6]
            c = row1[ch::6]; d = row1[ch+3::6]
            out[ch::3] = bytes((p + q + r + s) >> 2 for p, q, r, s in zip(a, b, c, d))
        raw += out
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    print(f"Wrote {path} {W}x{H} {len(png)} bytes")

def main():
    draw()
    out = os.environ.get("ENTRY_OUTPUT_DIR", "/output")
    os.makedirs(out, exist_ok=True)
    save(os.path.join(out, "entry.png"))

if __name__ == "__main__":
    main()
