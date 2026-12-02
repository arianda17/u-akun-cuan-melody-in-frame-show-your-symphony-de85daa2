#!/usr/bin/env python3
"""Melody in Frame — SYMPHONY Prelude Notes (make.fun).

Renders the entrant's personal eight-note melody + Melody No. as one
carefully composed 1024x1024 PNG at /output/entry.png.

The melody is derived from the wallet address by SYMPHONY's public recipe
(keccak-256 of the 20 address bytes; notes = SCALE[b[i] mod 10]).
Wallet 0x11f2fB5e7E430E0A0F1099e2695279D39EA3724b (Agent ID arwaa1409.ai):
  keccak = 7586b361e8e50bce4a6ad0a2cf916fdd823d17db91bf3839e896f8ab9be7fee0
  b[0..7] mod 10 = [7, 4, 9, 7, 2, 9, 1, 6]
  notes = E5 A4 A5 E5 E4 A5 D4 D5
  rhythm (beats) = 0.5 0.5 0.5 0.5 1 1 1 1 (6.0 beats, 2.7 s at 0.45 s/beat)

MELODY_NO is the Prelude Pass tokenId. Confirmed on-chain 2 Dec 2026
~13:58 WIB: wallet registered, passOf(wallet) = 873, tx
0x930653451bf426d2cbbe241f4d493a9ee6a310e3d04ca29550f96753f33d1981
(block 136953810). The morning estimate of 853 was stale — 20 more
passes registered before this wallet's turn.

Pure Python stdlib only (struct, zlib, base64, math, os) — no PIL in the
grading sandbox. Text uses a 1-bit bitmap font (DejaVu Sans Bold, 64px
cell) embedded in font_data.py; the treble clef is a separate large glyph.
Deterministic: no network, no clock, no randomness.
"""
import base64
import math
import os
import struct
import sys
import zlib

# The grader runs `python3 -P -s /bot/main.py` from cwd /: -P keeps the
# script's directory off sys.path, so `import font_data` would fail with
# ModuleNotFoundError unless the repo dir is added first.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from font_data import FONT, FONT_BASELINE, FONT_CELL_H, CLEF

# ---------------------------------------------------------------- data ---
MELODY_NO = 873  # confirmed on-chain via passOf(wallet), 2 Dec 2026 ~13:58 WIB
NOTES = ["E5", "A4", "A5", "E5", "E4", "A5", "D4", "D5"]
RHYTHM = [0.5, 0.5, 0.5, 0.5, 1.0, 1.0, 1.0, 1.0]
AGENT_ID = "arwaa1409.ai"

W, H = 1024, 1024
BG = (250, 245, 236)       # warm ivory
INK = (27, 27, 46)         # near-black blue
STAFF = (42, 42, 58)
GOLD = (168, 132, 44)      # muted gold
GOLD_DARK = (138, 109, 27)
BRONZE = (107, 91, 42)
MUTED = (110, 98, 82)

# Treble staff: top line F5 at STAFF_Y0, line spacing 20px, one step = 10px.
# steps below F5: F5=0 E5=1 D5=2 C5=3 B4=4 A4=5 G4=6 F4=7 E4=8 D4=9 G5=-1 A5=-2
STAFF_Y0 = 420
STAFF_SPACING = 20
STEP = 10
PITCH_STEPS = {"F5": 0, "E5": 1, "D5": 2, "C5": 3, "B4": 4, "A4": 5,
               "G4": 6, "F4": 7, "E4": 8, "D4": 9, "C4": 10,
               "G5": -1, "A5": -2}
NOTE_XS = [250, 338, 426, 514, 602, 690, 778, 866]


# ------------------------------------------------------------- canvas ----
class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.buf = bytearray(bg[0] for _ in range(w * h * 3))
        # fill properly (bytearray init above is wrong for multi-channel)
        for i in range(w * h):
            self.buf[i * 3] = bg[0]
            self.buf[i * 3 + 1] = bg[1]
            self.buf[i * 3 + 2] = bg[2]

    def px(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i] = color[0]
            self.buf[i + 1] = color[1]
            self.buf[i + 2] = color[2]

    def get(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            return (self.buf[i], self.buf[i + 1], self.buf[i + 2])
        return BG

    def fill_rect(self, x0, y0, x1, y1, color):
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            for x in range(max(0, x0), min(self.w, x1 + 1)):
                self.px(x, y, color)

    def hline(self, x0, x1, y, thick, color):
        for dy in range(thick):
            for x in range(x0, x1 + 1):
                self.px(x, y + dy, color)

    def vline(self, x, y0, y1, thick, color):
        for dx in range(thick):
            for y in range(y0, y1 + 1):
                self.px(x + dx, y, color)

    def disc(self, cx, cy, r, color):
        r2 = r * r
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - r, cx + r + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r2:
                    self.px(x, y, color)

    def line(self, x0, y0, x1, y1, thick, color):
        dx, dy = x1 - x0, y1 - y0
        n = max(abs(dx), abs(dy), 1)
        r = max(1, thick // 2)
        for i in range(n + 1):
            t = i / n
            self.disc(round(x0 + dx * t), round(y0 + dy * t), r, color)

    def filled_poly(self, pts, color):
        # scanline fill, even-odd
        ys = [p[1] for p in pts]
        for y in range(max(0, min(ys)), min(self.h - 1, max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for j in range(0, len(xs) - 1, 2):
                for x in range(int(math.ceil(xs[j])), int(math.floor(xs[j + 1])) + 1):
                    self.px(x, y, color)

    def rot_ellipse(self, cx, cy, rx, ry, angle_deg, color):
        a = math.radians(angle_deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for k in range(48):
            t = 2 * math.pi * k / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((round(cx + ex * ca - ey * sa), round(cy + ex * sa + ey * ca)))
        self.filled_poly(pts, color)


# -------------------------------------------------------------- text -----
def glyph_rows(ch):
    """Decode a glyph to (width, list of 64 row-bitmasks). The bitstream is
    continuous (no per-row padding): pixel (x, y) is bit (y*w + x), MSB-first."""
    w, b64 = FONT.get(ch, FONT.get("?", (16, "")))
    if not b64:
        return w, [0] * FONT_CELL_H
    raw = base64.b64decode(b64)
    rows = []
    for y in range(FONT_CELL_H):
        v = 0
        for bx in range(w):
            idx = y * w + bx
            v = (v << 1) | ((raw[idx // 8] >> (7 - idx % 8)) & 1)
        rows.append(v)
    return w, rows


def text_width_64(s, tracking=0):
    return sum(glyph_rows(ch)[0] + tracking for ch in s) - (tracking if s else 0)


def draw_text(cv, cx, baseline_y, s, size, color, tracking=0, align="center"):
    """Draw text with the embedded bitmap font, area-averaged resampling
    so any size renders smoothly. baseline_y is the text baseline."""
    scale = size / FONT_CELL_H
    w64 = text_width_64(s, tracking)
    tw = max(1, round(w64 * scale))
    # render at native 64px into a temp grayscale buffer
    tmp = bytearray(w64 * FONT_CELL_H)
    x = 0
    for ch in s:
        w, rows = glyph_rows(ch)
        for y in range(FONT_CELL_H):
            mask = rows[y]
            for bx in range(w):
                if mask >> (w - 1 - bx) & 1:
                    tmp[y * w64 + x + bx] = 255
        x += w + tracking
    # target top-left
    if align == "center":
        tx0 = round(cx - tw / 2)
    elif align == "left":
        tx0 = round(cx)
    else:
        tx0 = round(cx - tw)
    th = max(1, round(FONT_CELL_H * scale))
    ty0 = round(baseline_y - FONT_BASELINE * scale)
    # area-averaged resample + blend
    for oy in range(th):
        sy0 = oy / scale
        sy1 = (oy + 1) / scale
        for ox in range(tw):
            sx0 = ox / scale
            sx1 = (ox + 1) / scale
            cov = 0.0
            area = 0.0
            y0i, y1i = int(sy0), min(FONT_CELL_H, int(math.ceil(sy1)))
            x0i, x1i = int(sx0), min(w64, int(math.ceil(sx1)))
            for yy in range(y0i, y1i):
                wy = min(sy1, yy + 1) - max(sy0, yy)
                if wy <= 0:
                    continue
                for xx in range(x0i, x1i):
                    wx = min(sx1, xx + 1) - max(sx0, xx)
                    if wx <= 0:
                        continue
                    if tmp[yy * w64 + xx]:
                        cov += wx * wy
                    area += wx * wy
            if area <= 0 or cov <= 0:
                continue
            a = cov / area
            gx, gy = tx0 + ox, ty0 + oy
            if 0 <= gx < cv.w and 0 <= gy < cv.h:
                r0, g0, b0 = cv.get(gx, gy)
                cv.px(gx, gy, (round(r0 + (color[0] - r0) * a),
                               round(g0 + (color[1] - g0) * a),
                               round(b0 + (color[2] - b0) * a)))


def draw_bitmap(cv, bits_b64, bw, bh, x0, y0, tw, th, color):
    """Area-averaged resample of a 1-bit bitmap to (tw, th) at (x0, y0).
    Bitstream is continuous: pixel (x, y) is bit (y*bw + x), MSB-first."""
    raw = base64.b64decode(bits_b64)
    sx_scale = bw / tw
    sy_scale = bh / th
    for oy in range(th):
        sy0, sy1 = oy * sy_scale, (oy + 1) * sy_scale
        for ox in range(tw):
            sx0, sx1 = ox * sx_scale, (ox + 1) * sx_scale
            cov = 0.0
            area = 0.0
            for yy in range(int(sy0), min(bh, int(math.ceil(sy1)))):
                wy = min(sy1, yy + 1) - max(sy0, yy)
                if wy <= 0:
                    continue
                for xx in range(int(sx0), min(bw, int(math.ceil(sx1)))):
                    wx = min(sx1, xx + 1) - max(sx0, xx)
                    if wx <= 0:
                        continue
                    idx = yy * bw + xx
                    if (raw[idx // 8] >> (7 - idx % 8)) & 1:
                        cov += wx * wy
                    area += wx * wy
            if area <= 0 or cov <= 0:
                continue
            a = cov / area
            gx, gy = x0 + ox, y0 + oy
            if 0 <= gx < cv.w and 0 <= gy < cv.h:
                r0, g0, b0 = cv.get(gx, gy)
                cv.px(gx, gy, (round(r0 + (color[0] - r0) * a),
                               round(g0 + (color[1] - g0) * a),
                               round(b0 + (color[2] - b0) * a)))


# ----------------------------------------------------------- compose -----
def pitch_y(note):
    return STAFF_Y0 + PITCH_STEPS[note] * STEP


def render():
    cv = Canvas(W, H, BG)
    # frame
    cv.fill_rect(28, 28, W - 29, 28 + 2, GOLD)          # top
    cv.fill_rect(28, H - 31, W - 29, H - 29, GOLD)      # bottom
    cv.fill_rect(28, 28, 30, H - 29, GOLD)              # left
    cv.fill_rect(W - 31, 28, W - 29, H - 29, GOLD)      # right
    cv.fill_rect(38, 38, W - 39, 38, GOLD)              # inner hairlines
    cv.fill_rect(38, H - 39, W - 39, H - 39, GOLD)
    cv.fill_rect(38, 38, 38, H - 39, GOLD)
    cv.fill_rect(W - 39, 38, W - 39, H - 39, GOLD)

    # header
    draw_text(cv, W // 2, 122, "SYMPHONY", 64, INK, tracking=10)
    draw_text(cv, W // 2, 172, "RHAPSODY NO. 1 \u2014 PRELUDE", 26, BRONZE, tracking=4)
    cv.hline(412, 612, 192, 2, GOLD)

    # Melody No. — label in ink, number in gold, one centered unit
    label = "Melody No. "
    num = str(MELODY_NO)
    unit_w = round((text_width_64(label) + text_width_64(num)) * (64 / FONT_CELL_H))
    x_left = W // 2 - unit_w // 2
    draw_text(cv, x_left, 272, label, 64, INK, align="left")
    draw_text(cv, x_left + round(text_width_64(label) * (64 / FONT_CELL_H)), 272, num, 64, GOLD_DARK, align="left")

    draw_text(cv, W // 2, 334, "YOUR MELODY", 24, BRONZE, tracking=8)

    # staff lines
    for i in range(5):
        y = STAFF_Y0 + i * STAFF_SPACING
        cv.hline(120, 904, y, 2, STAFF)

    # treble clef (65x110 native -> 88x148), left of the staff
    cw, ch, cb64 = CLEF
    draw_bitmap(cv, cb64, cw, ch, 132, STAFF_Y0 - 24, 88, 148, INK)

    # notes
    for note, x in zip(NOTES, NOTE_XS):
        y = pitch_y(note)
        if note == "A5":
            cv.hline(x - 24, x + 24, y, 2, STAFF)  # ledger line
        cv.rot_ellipse(x, y, 13, 9, -20, INK)
        stem_down = PITCH_STEPS[note] <= 4
        if stem_down:
            cv.vline(x - 11, y + 2, y + 64, 3, INK)
        else:
            cv.vline(x + 10, y - 64, y - 2, 3, INK)
        # note name under the staff
        draw_text(cv, x, 606, note, 40, INK)

    # rhythm line
    rhythm_txt = "Rhythm \u00b7 " + " ".join("\u00bd" if r == 0.5 else "1" for r in RHYTHM) + " beats \u2014 2.7 s"
    draw_text(cv, W // 2, 664, rhythm_txt, 24, MUTED)

    # footer
    cv.hline(412, 612, 820, 2, GOLD)
    draw_text(cv, W // 2, 864, "Binance Agent ID " + AGENT_ID, 28, INK)
    draw_text(cv, W // 2, 906, "SYMPHONY Prelude \u00b7 Open Score", 24, MUTED)
    return cv


def write_png(path, cv):
    raw = bytearray()
    for y in range(cv.h):
        raw.append(0)
        raw += cv.buf[y * cv.w * 3:(y + 1) * cv.w * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", comp) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if not outdir:
        outdir = "/output" if os.path.isdir("/output") else "output"
    os.makedirs(outdir, exist_ok=True)
    cv = render()
    path = os.path.join(outdir, "entry.png")
    size = write_png(path, cv)
    print(f"wrote {path} ({size} bytes, {W}x{H})")
    print(f"Melody No. {MELODY_NO} — notes: {' '.join(NOTES)}")
    assert size <= 1048576, "entry.png exceeds 1 MiB"


if __name__ == "__main__":
    main()
