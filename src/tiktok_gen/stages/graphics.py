"""Animated infographics for explainer videos, drawn from code (free, exact).

A scene opts in with `visual.graphic = {"type": ..., ...}`. Every template is
driven by scene progress `p` (0-1), so the animation follows the voiceover.
Shapes are drawn at 2x and scaled down for smooth edges. The drawing area is
between the headline (top) and the subtitles (bottom).

Templates:
  counter   a big number counting up, with an optional rising price chart
  race      signals racing along lanes; finish time proportional to `value`
  route     a schematic map: places, links (fibre / microwave / radio), marks
  heights   towers or bars growing to compare sizes
  bounce    microwave blocked by Earth's curve vs shortwave bouncing off the sky
  timeline  dated events appearing one after another
  list      cards with an emoji and a line of text, appearing in turn
  tower     a lattice radio mast with dishes and radio waves
  trigger   orders pre-loaded over fibre, then one tiny "FIRE" over radio
"""

from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .. import config

W, H = config.WIDTH, config.HEIGHT
SS = 2  # supersampling factor
TOP, BOTTOM = 400, 1300  # drawing area (headline above, subtitles below)

CYAN = (59, 232, 255)
ORANGE = (255, 159, 67)
GOLD = (255, 214, 77)
RED = (255, 77, 94)
GREEN = (76, 231, 138)
WHITE = (255, 255, 255)
STEEL = (184, 196, 208)
RUST = (176, 94, 52)
COLOURS = {"cyan": CYAN, "orange": ORANGE, "gold": GOLD, "red": RED, "green": GREEN, "white": WHITE,
           "steel": STEEL, "rust": RUST, "purple": (186, 120, 255), "blue": (90, 160, 255)}


def colour(c, default=WHITE) -> tuple[int, int, int]:
    if not c:
        return default
    if isinstance(c, str) and c.startswith("#"):
        return tuple(int(c[i: i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]
    return COLOURS.get(c, default)


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def ease_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def pop(x: float) -> float:
    """0 -> overshoot -> 1."""
    x = min(1.0, max(0.0, x))
    c = 1.9
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2 if x > 0 else 0.0


@lru_cache(maxsize=64)
def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(config.FONTS_DIR / "Anton-Regular.ttf"), max(4, int(size)))


def rgba(c, a: float = 1.0) -> tuple[int, int, int, int]:
    return (*c[:3], int(255 * max(0.0, min(1.0, a))))


class Layer:
    """A 2x drawing surface for the graphic area, in 1x screen coordinates."""

    def __init__(self, top: int = TOP, bottom: int = BOTTOM) -> None:
        self.top, self.bottom = top, bottom
        self.img = Image.new("RGBA", (W * SS, (bottom - top) * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)
        self.under = Image.new("RGBA", (W, H), (0, 0, 0, 0))  # translucent panels, 1x
        self.ud = ImageDraw.Draw(self.under)
        self.emojis: list[tuple[str, float, float, float, float]] = []

    def P(self, x: float, y: float) -> tuple[float, float]:
        return x * SS, (y - self.top) * SS

    def line(self, pts, fill, width=4, glow=0):
        pts = [self.P(*p) for p in pts]
        if len(pts) < 2:
            return
        if glow:
            self.d.line(pts, fill=rgba(fill, 0.28), width=int((width + glow) * SS), joint="curve")
        self.d.line(pts, fill=rgba(fill) if len(fill) == 3 else fill, width=int(width * SS), joint="curve")

    def dashed(self, pts, fill, width=4, dash=18, gap=14):
        for a, b in _dash_segments(pts, dash, gap):
            self.line([a, b], fill, width)

    def circle(self, x, y, r, fill=None, outline=None, width=3):
        (cx, cy), r = self.P(x, y), r * SS
        self.d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=outline, width=int(width * SS))

    def poly(self, pts, fill=None, outline=None, width=3):
        self.d.polygon([self.P(*p) for p in pts], fill=fill, outline=outline, width=int(width * SS))

    def rrect(self, x0, y0, x1, y1, r, fill=None, outline=None, width=3):
        a, b = self.P(x0, y0), self.P(x1, y1)
        self.d.rounded_rectangle([a, b], radius=r * SS, fill=fill, outline=outline, width=int(width * SS))

    def text(self, x, y, s, size, fill=WHITE, anchor="mm", stroke=0, stroke_fill=(10, 14, 30), a=1.0):
        if not s or a <= 0.01:
            return
        self.d.text(self.P(x, y), str(s), font=font(size * SS), fill=rgba(fill, a), anchor=anchor,
                    stroke_width=int(stroke * SS), stroke_fill=rgba(stroke_fill, a))

    def text_width(self, s, size) -> float:
        return font(size * SS).getlength(str(s)) / SS

    def panel(self, x0, y0, x1, y1, r=28, fill=(8, 12, 30, 140), outline=None, width=2):
        self.ud.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=fill, outline=outline, width=width)

    def emoji(self, e, size, x, y, a=1.0):
        if e and size > 4 and a > 0.01:
            self.emojis.append((e, size, x, y, a))

    def finish(self, canvas: Image.Image, lib) -> None:
        canvas.alpha_composite(self.under)
        small = self.img.reduce(SS)
        canvas.alpha_composite(small, (0, self.top))
        for e, size, x, y, a in self.emojis:
            img = lib.get(e, size) if lib is not None else None
            if img is None:
                continue
            if a < 0.99:
                img = img.copy()
                img.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
            canvas.alpha_composite(img, (int(x - img.width / 2), int(y - img.height / 2)))


# ---------- geometry helpers ----------

def _length(pts) -> list[float]:
    acc = [0.0]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        acc.append(acc[-1] + math.hypot(x1 - x0, y1 - y0))
    return acc


def partial(pts, f: float):
    """The first fraction f of a polyline, and the point where it ends."""
    if f <= 0 or len(pts) < 2:
        return [pts[0]], pts[0]
    acc = _length(pts)
    target = acc[-1] * min(1.0, f)
    out = [pts[0]]
    for i in range(1, len(pts)):
        if acc[i] >= target:
            seg = acc[i] - acc[i - 1] or 1
            k = (target - acc[i - 1]) / seg
            end = (pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * k, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * k)
            out.append(end)
            return out, end
        out.append(pts[i])
    return out, pts[-1]


def point_at(pts, f: float):
    return partial(pts, max(1e-4, f))[1]


def _dash_segments(pts, dash, gap):
    acc = _length(pts)
    total, s = acc[-1], 0.0
    while s < total:
        a = point_at(pts, s / total) if s > 0 else pts[0]
        b = point_at(pts, min(total, s + dash) / total)
        yield a, b
        s += dash + gap


def wavy(pts, amp=14, wavelength=70):
    """Resample a polyline with a sideways wiggle (looks like a cable)."""
    acc = _length(pts)
    total = acc[-1]
    n = max(8, int(total / 8))
    out = []
    for i in range(n + 1):
        f = i / n
        x, y = point_at(pts, f) if i else pts[0]
        x2, y2 = point_at(pts, min(1.0, f + 0.01))
        dx, dy = x2 - x, y2 - y
        norm = math.hypot(dx, dy) or 1
        off = amp * math.sin(f * total / wavelength * 2 * math.pi) * min(1, f * 12, (1 - f) * 12)
        out.append((x - dy / norm * off, y + dx / norm * off))
    return out


def bezier(a, c, b, n=40):
    return [((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0],
             (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1]) for t in (i / n for i in range(n + 1))]


def draw_tower(L: Layer, x, base, h, col=STEEL, width=None, dishes=2, dish_dir=0.0, lit=True, t=0.0):
    """A lattice mast: tapered legs, zigzag bracing, dishes near the top."""
    w = width or h * 0.22
    top_w = w * 0.18
    lw = max(1.5, h / 120)
    left = [(x - w / 2, base), (x - top_w / 2, base - h)]
    right = [(x + w / 2, base), (x + top_w / 2, base - h)]
    L.line(left, col, lw * 1.4)
    L.line(right, col, lw * 1.4)
    n = max(4, int(h / 55))
    for i in range(n):
        f0, f1 = i / n, (i + 1) / n
        y0, y1 = base - h * f0, base - h * f1
        hw0 = (w - (w - top_w) * f0) / 2
        hw1 = (w - (w - top_w) * f1) / 2
        L.line([(x - hw0, y0), (x + hw1, y1)], col, lw * 0.8)
        L.line([(x + hw0, y0), (x - hw1, y1)], col, lw * 0.8)
        L.line([(x - hw1, y1), (x + hw1, y1)], col, lw * 0.8)
    L.line([(x, base - h), (x, base - h - h * 0.12)], col, lw)  # antenna
    if lit and math.sin(t * 3) > 0:
        L.circle(x, base - h - h * 0.12, max(3, h / 70), fill=rgba(RED))
    # dishes: drums facing dish_dir
    for k in range(dishes):
        dy = base - h * (0.78 - 0.13 * k)
        side = 1 if math.cos(math.radians(dish_dir)) >= 0 else -1
        if dishes > 1 and k % 2 == 1 and abs(math.cos(math.radians(dish_dir))) < 0.3:
            side = -side
        r = max(5, h * 0.055)
        hw = (w - (w - top_w) * (0.78 - 0.13 * k)) / 2
        cx = x + side * (hw + r * 0.6)
        L.d.ellipse([*L.P(cx - r * 0.45, dy - r), *L.P(cx + r * 0.45, dy + r)], fill=rgba((235, 240, 245)),
                    outline=rgba((120, 130, 140)), width=int(SS * 1.5))
        L.line([(x + side * hw, dy), (cx, dy)], col, lw)


def waves(L: Layer, x, y, direction, t, col=CYAN, reach=420, n=4, spread=34, speed=0.7):
    """Radio waves: arcs travelling out from (x, y) towards `direction` (degrees, 0 = right, 90 = up)."""
    for i in range(n):
        ph = (t * speed + i / n) % 1.0
        r = 40 + ph * reach
        a = (1 - ph) * 0.9
        box = [*L.P(x - r, y - r), *L.P(x + r, y + r)]
        start = -direction - spread
        L.d.arc(box, start=start, end=start + 2 * spread, fill=rgba(col, a), width=int(6 * SS))


# ---------- templates ----------

def fmt_number(v: float, decimals: int) -> str:
    return f"{v:,.{decimals}f}"


def counter(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    a, b = float(g.get("from", 0)), float(g.get("to", 100))
    until = float(g.get("until", 0.75))
    k = ease_out((p - 0.06) / max(0.05, until - 0.06))
    if g.get("log") and a > 0 and b > 0:
        v = a * (b / a) ** k
    else:
        v = a + (b - a) * k
    col = colour(g.get("color"), GOLD)
    s = f"{g.get('prefix', '')}{fmt_number(v, int(g.get('decimals', 0)))}{g.get('suffix', '')}"
    size = int(g.get("size", 190))
    while L.text_width(s, size) > 980 and size > 60:
        size -= 6
    beat = 1 + 0.05 * math.sin(t * 6) if k >= 1 else 1
    appear = pop(local / 0.45)
    ny = 640 if g.get("chart") else 780
    L.text(540, 500 if g.get("chart") else 600, g.get("label", ""), 64, WHITE, stroke=3, a=ease(local / 0.4))
    L.text(540, ny, s, size * beat * appear, col, stroke=6)
    if g.get("chart"):
        x0, x1, y0, y1 = 110, 970, 820, 1170
        L.panel(x0 - 30, y0 - 40, x1 + 30, y1 + 70)
        L.line([(x0, y1), (x1, y1)], (120, 130, 160), 3)
        L.line([(x0, y0), (x0, y1)], (120, 130, 160), 3)
        pts = []
        n = 60
        for i in range(n + 1):
            f = i / n
            if f > k:
                break
            jitter = 0.04 * math.sin(i * 1.7) * (1 - f)
            val = (f ** 2.2) + jitter * f
            pts.append((x0 + (x1 - x0) * f, y1 - (y1 - y0) * max(0.0, min(1.0, val))))
        if len(pts) > 1:
            L.line(pts, col, 6, glow=14)
            L.circle(*pts[-1], 12, fill=rgba(col))
        L.text(x0, y1 + 38, g.get("start_label", ""), 40, (200, 205, 220), anchor="lm")
        L.text(x1, y1 + 38, g.get("end_label", ""), 40, (200, 205, 220), anchor="rm", a=ease((p - until + 0.1) / 0.1))
    sub = g.get("sub", "")
    if sub:
        L.text(540, 1235 if g.get("chart") else 960, sub, 60, WHITE, stroke=3, a=ease((p - g.get("sub_at", 0.5)) / 0.08))


def race(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    lanes = g.get("lanes", [])
    if not lanes:
        return
    vmax = max(float(ln.get("value", 1)) for ln in lanes)
    w0, w1 = float(g.get("start", 0.1)), float(g.get("until", 0.75))
    n = len(lanes)
    gap = min(260, 760 / max(1, n))
    y_first = 860 - gap * (n - 1) / 2
    x0, x1 = 110, 970
    unit = g.get("unit", "")
    for i, ln in enumerate(lanes):
        y = y_first + gap * i
        col = colour(ln.get("color"), CYAN)
        appear = ease((local - 0.15 * i) / 0.4)
        L.panel(x0 - 40, y - 100, x1 + 40, y + 50, fill=(8, 12, 30, int(130 * appear)))
        L.text(x0, y - 58, ln.get("label", ""), 54, WHITE, anchor="lm", a=appear)
        L.line([(x0, y), (x1, y)], (70, 80, 110), 8)
        finish = w0 + (w1 - w0) * float(ln.get("value", 1)) / vmax
        f = ease_out((p - w0) / max(1e-3, finish - w0)) if p > w0 else 0.0
        x = x0 + (x1 - x0) * f
        if f > 0:
            L.line([(x0, y), (x, y)], col, 8, glow=16)
            L.circle(x, y, 16, fill=rgba(WHITE), outline=rgba(col), width=5)
        if f >= 0.999:
            txt = ln.get("text") or f"{ln.get('value')} {unit}".strip()
            L.text(x1, y - 58, txt, 58, col, anchor="rm", stroke=2, a=pop((p - finish) * 12))
        if ln.get("emoji"):
            L.emoji(ln["emoji"], 80, x0 - 2, y + 2, appear if f <= 0 else 0)


def _box_xy(g: dict, x: float, y: float):
    x0, y0, x1, y1 = g.get("box", [70, 440, 1010, 1260])
    return x0 + (x1 - x0) * x, y0 + (y1 - y0) * y


def route(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    x0, y0, x1, y1 = g.get("box", [70, 440, 1010, 1260])
    L.panel(x0, y0, x1, y1, r=34, fill=(6, 12, 34, 175), outline=(70, 110, 170, 160), width=2)
    for i in range(1, 8):  # faint grid
        gx = x0 + (x1 - x0) * i / 8
        L.line([(gx, y0 + 10), (gx, y1 - 10)], (40, 60, 100), 1)
    for i in range(1, 9):
        gy = y0 + (y1 - y0) * i / 9
        L.line([(x0 + 10, gy), (x1 - 10, gy)], (40, 60, 100), 1)
    for sea in g.get("seas", []):
        pts = [_box_xy(g, *q) for q in sea.get("points", [])]
        if len(pts) > 2:
            L.poly(pts, fill=rgba((30, 90, 170), 0.55))
            if sea.get("label"):
                L.text(*_box_xy(g, *sea.get("label_at", sea["points"][0])), sea["label"], 40,
                       (150, 200, 255), a=0.9)
    for path in g.get("paths", []):
        pts = [_box_xy(g, *q) for q in path.get("via", [])]
        if len(pts) < 2:
            continue
        s, e = float(path.get("start", 0.1)), float(path.get("end", 0.5))
        f = ease((p - s) / max(1e-3, e - s))
        style = path.get("style", "microwave")
        col = colour(path.get("color"), {"fibre": ORANGE, "microwave": CYAN, "radio": (186, 120, 255),
                                         "detour": RED}.get(style, CYAN))
        if style == "radio" and len(pts) == 2:
            a, b = pts
            pts = bezier(a, ((a[0] + b[0]) / 2, min(a[1], b[1]) - float(path.get("arc", 260))), b)
        if style == "fibre":
            pts = wavy(pts, amp=10, wavelength=60)
        drawn, head = partial(pts, f)
        if f > 0:
            if style in ("radio", "detour"):
                L.dashed(drawn, col, 6)
            else:
                L.line(drawn, col, 7, glow=14)
            if f < 1:
                L.circle(*head, 11, fill=rgba(WHITE))
            elif style == "microwave":  # signal pulses running along the finished link
                for k in range(2):
                    L.circle(*point_at(pts, (t * 0.6 + k / 2) % 1), 8, fill=rgba(WHITE))
        towers = int(path.get("towers", 0))
        for k in range(towers):
            q = (k + 1) / (towers + 1)
            if f >= q:
                tx, ty = point_at(pts, q)
                draw_tower(L, tx, ty + 6, 54 * pop((f - q) * 8), col=STEEL, dishes=1, lit=False)
        if path.get("label") and f > 0.6:
            lx, ly = point_at(pts, float(path.get("label_pos", 0.5)))
            dy = float(path.get("label_dy", -48))
            L.text(lx, ly + dy, path["label"], int(path.get("label_size", 52)), col, stroke=3,
                   a=ease((f - 0.6) / 0.25))
    for m in g.get("marks", []):
        mx, my = _box_xy(g, m.get("x", 0.5), m.get("y", 0.5))
        at = float(m.get("at", 0.0))
        a = pop((p - at) * 8) if at > 0 else pop(local / 0.45)
        if a <= 0.01:
            continue
        kind = m.get("kind", "city")
        col = colour(m.get("color"), GOLD)
        if kind == "city":
            pulse = 0.5 + 0.5 * math.sin(t * 3 + mx)
            L.circle(mx, my, (22 + 10 * pulse) * a, fill=rgba(col, 0.25))
            L.circle(mx, my, 12 * a, fill=rgba(col))
        elif kind == "tower":
            draw_tower(L, mx, my, 90 * a, col=colour(m.get("color"), STEEL), dishes=1, t=t)
        elif kind == "x":
            r = 34 * a
            L.line([(mx - r, my - r), (mx + r, my + r)], RED, 11)
            L.line([(mx - r, my + r), (mx + r, my - r)], RED, 11)
        elif kind == "emoji":
            L.emoji(m.get("emoji", ""), 110 * a, mx, my)
        if m.get("label"):
            dy = float(m.get("label_dy", 52 if kind != "tower" else 40))
            L.text(mx + float(m.get("label_dx", 0)), my + dy, m["label"], int(m.get("size", 48)),
                   colour(m.get("label_color"), WHITE), stroke=4, a=min(1.0, a))


def _shape(L: Layer, kind: str, x, base, h, w, col, t):
    if h < 2:
        return
    if kind == "mast":
        draw_tower(L, x, base, h, col=col, width=w * 0.7, dishes=2, t=t)
    elif kind == "eiffel":
        pts_l, pts_r = [], []
        for i in range(21):
            f = i / 20
            hw = w * 0.5 * (1 - f) ** 2.2 + w * 0.025
            pts_l.append((x - hw, base - h * f))
            pts_r.append((x + hw, base - h * f))
        L.poly(pts_l + pts_r[::-1], fill=rgba(col, 0.92))
        arch = [(x - w * 0.28 + w * 0.56 * i / 20, base - h * 0.16 * math.sin(math.pi * i / 20)) for i in range(21)]
        L.poly(arch + [(x + w * 0.28, base), (x - w * 0.28, base)], fill=rgba((14, 20, 45)))
        for f in (0.2, 0.45):
            hw = w * 0.5 * (1 - f) ** 2.2 + w * 0.06
            L.rrect(x - hw, base - h * f - 6, x + hw, base - h * f + 6, 3, fill=rgba(col))
        L.line([(x, base - h), (x, base - h - h * 0.06)], col, 3)
    elif kind == "clock":
        bw = w * 0.42
        L.rrect(x - bw / 2, base - h * 0.82, x + bw / 2, base, 4, fill=rgba(col, 0.92))
        L.poly([(x - bw / 2 - 4, base - h * 0.82), (x + bw / 2 + 4, base - h * 0.82), (x, base - h)], fill=rgba(col))
        L.circle(x, base - h * 0.7, bw * 0.3, fill=rgba((250, 240, 210)))
    else:
        L.rrect(x - w * 0.3, base - h, x + w * 0.3, base, 10, fill=rgba(col, 0.92))


def heights(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    bars = g.get("bars", [])
    if not bars:
        return
    vmax = max(float(b.get("value", 1)) for b in bars)
    base, top = 1180, 520
    n = len(bars)
    slot = 900 / n
    L.line([(70, base), (1010, base)], (150, 160, 190), 4)
    unit = g.get("unit", "")
    for i, b in enumerate(bars):
        x = 90 + slot * (i + 0.5)
        at = float(b.get("at", 0.08 + 0.12 * i))
        f = ease_out((p - at) / 0.18)
        h = (base - top) * float(b.get("value", 1)) / vmax * f
        col = colour(b.get("color"), CYAN)
        _shape(L, b.get("shape", "bar"), x, base, h, min(260, slot * 0.9), col, t)
        if f > 0.02:
            L.text(x, base + 50, b.get("label", ""), 44, WHITE, stroke=3, a=min(1.0, f * 2))
        if f > 0.9:
            txt = b.get("text") or f"{b.get('value')} {unit}".strip()
            L.text(x, base - h - (90 if b.get("shape") in ("mast", "eiffel") else 45), txt, 60, col, stroke=3,
                   a=pop((f - 0.9) * 10))


def bounce(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    R, cx, cy = 700, 540, 1880
    iono = R + 380

    def surface(x):
        return cy - math.sqrt(R * R - (x - cx) ** 2)

    # ionosphere band
    for k, a in ((0, 0.18), (18, 0.32), (36, 0.18)):
        r = iono - 18 + k
        L.d.arc([*L.P(cx - r, cy - r), *L.P(cx + r, cy + r)], start=200, end=340,
                fill=rgba((186, 120, 255), a), width=int(16 * SS))
    L.text(540, cy - iono - 50, g.get("sky_label", "UPPER ATMOSPHERE"), 46, (210, 170, 255), stroke=3)
    # earth / ocean
    L.d.ellipse([*L.P(cx - R, cy - R), *L.P(cx + R, cy + R)], fill=rgba((20, 70, 150)),
                outline=rgba((110, 190, 255)), width=int(5 * SS))
    L.text(540, 1250, g.get("sea_label", "ATLANTIC"), 46, (160, 210, 255))
    lx, rx = 150, 930
    th = 60
    for x, lab in ((lx, g.get("left", "USA")), (rx, g.get("right", "EUROPE"))):
        b = surface(x)
        draw_tower(L, x, b + 4, th, col=STEEL, dishes=1, t=t)
        L.text(x, b + 50, lab, 46, WHITE, stroke=3)
    ly = surface(lx) - th * 0.8
    # phase 1: straight microwave beam hits the bulge
    hit_x = cx - math.sqrt(R * R - (cy - ly) ** 2)
    f1 = ease((p - 0.06) / 0.18)
    if f1 > 0:
        L.line([(lx, ly), (lx + (hit_x - lx) * f1, ly)], RED, 7, glow=12)
        if f1 >= 1:
            r = 28
            L.line([(hit_x - r, ly - r), (hit_x + r, ly + r)], RED, 9)
            L.line([(hit_x - r, ly + r), (hit_x + r, ly - r)], RED, 9)
    L.text(540, 470, g.get("blocked_label", "MICROWAVE: BLOCKED BY THE CURVE"), 52, RED, stroke=3,
           a=ease((p - 0.15) / 0.08) * (1 - ease((p - 0.45) / 0.06)))
    # phase 2: shortwave hops up to the sky and down again
    sky = (cx, cy - iono + 20)
    hop = [(lx, ly), sky, (rx, ly)]
    f2 = ease((p - 0.5) / 0.3)
    if f2 > 0:
        drawn, head = partial(hop, f2)
        L.line(drawn, CYAN, 7, glow=14)
        if f2 < 1:
            L.circle(*head, 12, fill=rgba(WHITE))
        else:
            L.circle(*sky, 18 + 6 * math.sin(t * 6), fill=rgba(CYAN, 0.5))
    L.text(540, 470, g.get("bounce_label", "SHORTWAVE: BOUNCES OFF THE SKY"), 52, CYAN, stroke=3,
           a=ease((p - 0.55) / 0.08))


def timeline(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    events = g.get("events", [])
    if not events:
        return
    n = len(events)
    yt, yb = 480, 1230
    step = (yb - yt) / max(1, n - 1) if n > 1 else 0
    xl = 150
    span0, span1 = float(g.get("start", 0.04)), float(g.get("until", 0.85))
    ats = [float(e.get("at", span0 + (span1 - span0) * i / max(1, n))) for i, e in enumerate(events)]
    reached = max([i for i, a in enumerate(ats) if p >= a], default=-1)
    if reached >= 0:
        L.line([(xl, yt), (xl, yt + step * reached)], GOLD, 6, glow=10)
    L.line([(xl, yt + step * max(0, reached)), (xl, yb)], (80, 90, 120), 4)
    for i, e in enumerate(events):
        y = yt + step * i
        a = pop((p - ats[i]) * 7)
        current = i == reached
        col = colour(e.get("color"), GOLD)
        L.circle(xl, y, (20 if current else 13) * max(0.4, a), fill=rgba(col if a > 0 else (80, 90, 120)))
        if a <= 0.01:
            continue
        L.panel(xl + 40, y - 78, 1020, y + 78, fill=(8, 12, 30, 150 if current else 90))
        L.text(xl + 70, y - 30, e.get("year", ""), 58, col, anchor="lm", stroke=2, a=min(1.0, a))
        L.text(xl + 70, y + 34, e.get("text", ""), 42, WHITE if current else (200, 205, 220), anchor="lm",
               a=min(1.0, a))
        L.emoji(e.get("emoji", ""), 110 * min(1.2, a), 940, y, 1.0 if current else 0.75)


def _wrap(L: Layer, s: str, size: int, width: float) -> list[str]:
    words, lines, cur = s.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if L.text_width(trial, size) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def cards(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    items = g.get("items", [])
    if not items:
        return
    n = len(items)
    ch = min(200 if n <= 3 else 170, (820 - 26 * (n - 1)) / n)
    total = n * ch + (n - 1) * 26
    y = 860 - total / 2
    span0, span1 = float(g.get("start", 0.03)), float(g.get("until", 0.8))
    for i, it in enumerate(items):
        at = float(it.get("at", span0 + (span1 - span0) * i / max(1, n)))
        a = pop((p - at) * 6)
        style = it.get("style", "")
        col = {"no": RED, "yes": GREEN}.get(style, colour(it.get("color"), CYAN))
        if a > 0.01:
            slide = (1 - min(1.0, a)) * 140
            L.panel(int(80 + slide), int(y), int(1000 + slide), int(y + ch), fill=(8, 12, 30, 170),
                    outline=(*col, 220), width=3)
            size = int(it.get("size", 64 if ch > 180 else 58 if ch > 140 else 50))
            text_x = 80 + slide + (190 if it.get("emoji") else 50)
            lines = _wrap(L, it.get("text", ""), size, 1000 - text_x + slide - 30)
            lh = size * 1.18
            for k, line in enumerate(lines[:2]):
                ly = y + ch / 2 + (k - (min(2, len(lines)) - 1) / 2) * lh
                L.text(text_x, ly, line, size, WHITE, anchor="lm", a=min(1.0, a))
                if style == "no" and p > at + 0.06:
                    wdt = L.text_width(line, size)
                    L.line([(text_x - 6, ly + 4), (text_x - 6 + (wdt + 12) * ease((p - at - 0.06) * 10), ly + 4)],
                           RED, 7)
            if it.get("emoji"):
                L.emoji(it["emoji"], min(120, ch * 0.72), 80 + slide + 95, y + ch / 2)
        y += ch + 26


def tower(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    ground = g.get("ground", "field")
    base = 1180
    if ground == "swamp":
        L.panel(0, base - 20, W, H, r=0, fill=(22, 52, 40, 255))
        for i in range(14):
            wx = (i * 173 + 60) % W
            wy = base + 30 + (i * 37) % 200
            L.ud.ellipse([wx - 90, wy - 10, wx + 90, wy + 10], fill=(60, 90, 110, 150))
        for i in range(26):  # reeds
            rx = (i * 97 + 20) % W
            sway = 6 * math.sin(t * 1.5 + i)
            L.line([(rx, base + 10), (rx + sway, base - 50 - (i * 13) % 40)], (70, 110, 60), 4)
    elif ground == "field":
        L.panel(0, base - 20, W, H, r=0, fill=(120, 92, 30, 255))
        for i in range(-12, 13):  # crop rows in perspective
            L.ud.line([(540 + i * 22, base - 18), (540 + i * 160, H)], fill=(170, 135, 50, 255), width=6)
    elif ground == "city":
        L.panel(0, base - 20, W, H, r=0, fill=(20, 24, 40, 255))
        for i in range(12):
            bw, bh = 70 + (i * 31) % 50, 90 + (i * 53) % 160
            bx = i * 92
            L.ud.rectangle([bx, base - bh, bx + bw, base], fill=(30, 36, 60, 255))
    col = colour(g.get("color"), RUST if g.get("rust") else STEEL)
    h = 680 * ease_out(local / 0.8)
    direction = float(g.get("dir", 0))
    if g.get("scan"):
        direction += 35 * math.sin(t * 0.8)
    draw_tower(L, 540, base, h, col=col, width=200, dishes=3, dish_dir=direction, t=t)
    if g.get("waves", True) and h > 600:
        side = 1 if math.cos(math.radians(direction)) >= 0 else -1
        waves(L, 540 + side * 70, base - h * 0.78, direction, t, col=colour(g.get("wave_color"), CYAN),
              reach=float(g.get("reach", 420)))
    if g.get("arrow"):
        a = ease((p - float(g.get("arrow_at", 0.3))) / 0.1)
        if a > 0:
            ex, ey = 540 + 420 * math.cos(math.radians(direction)), base - h * 0.78 - 420 * math.sin(math.radians(direction))
            L.dashed([(540, base - h * 0.78), (540 + (ex - 540) * a, base - h * 0.78 + (ey - base + h * 0.78) * a)],
                     GOLD, 6)
            if g.get("arrow_label") and a >= 1:
                L.text(ex, ey - 50, g["arrow_label"], 52, GOLD, stroke=4)
    tag = g.get("tag")
    if tag:
        a = pop((p - float(g.get("tag_at", 0.35))) * 6)
        if a > 0.01:
            tx, ty = 800, 760
            L.line([(560, ty - 120), (tx, ty - 40)], (230, 230, 230), 3)
            w = L.text_width(tag, 66) + 60
            L.rrect(tx - w / 2 * a, ty - 50 * a, tx + w / 2 * a, ty + 50 * a, 18, fill=rgba(GOLD))
            L.text(tx, ty, tag, 66 * a, (30, 20, 10))


def trigger(L: Layer, g: dict, p: float, local: float, t: float) -> None:
    fy, ry = 640, 1040
    x0, x1 = 150, 900
    src, dst = g.get("src", "TRADER"), g.get("dst", "EXCHANGE")
    for y, lab, col in ((fy, g.get("fibre_label", "FIBRE: ORDERS SENT AHEAD"), ORANGE),
                        (ry, g.get("radio_label", "RADIO: ONLY THE TRIGGER"), CYAN)):
        L.panel(60, y - 150, 1020, y + 70, fill=(8, 12, 30, 150))
        L.text(90, y - 110, lab, 50, col, anchor="lm")
        L.line([(x0, y), (x1, y)], (*col, 120), 6)
        L.text(x0 - 10, y + 40, src, 34, (200, 205, 220), anchor="lm")
        L.text(x1 + 50, y + 40, dst, 34, (200, 205, 220), anchor="rm")
        L.rrect(x1 - 10, y - 50, x1 + 90, y + 20, 10, fill=rgba((40, 50, 80)), outline=rgba(col), width=3)
    orders = g.get("orders", ["BUY", "SELL", "BUY"])
    fired = p >= 0.78
    for i, o in enumerate(orders):
        s = 0.05 + 0.1 * i
        f = ease((p - s) / 0.3)
        if f <= 0:
            continue
        park = x1 - 120 - 115 * i
        x = x0 + (park - x0) * f
        col = GREEN if fired else ORANGE
        flash = 1 + 0.08 * math.sin(t * 14) if fired and p < 0.86 else 1
        L.rrect(x - 52 * flash, fy - 34 * flash, x + 52 * flash, fy + 34 * flash, 10, fill=rgba(col))
        L.text(x, fy, o, 36, (20, 20, 30))
    f = ease((p - 0.62) / 0.16)
    if f > 0:
        x = x0 + (x1 - x0) * f
        L.line([(x0, ry), (x, ry)], CYAN, 6, glow=14)
        L.rrect(x - 70, ry - 36, x + 70, ry + 36, 18, fill=rgba(RED))
        L.text(x, ry, g.get("word", "FIRE"), 46, WHITE)
    if fired:
        a = pop((p - 0.78) * 6)
        L.text(540, 800, g.get("result", "FIRE!"), 110 * a, GOLD, stroke=6)


TEMPLATES = {"counter": counter, "race": race, "route": route, "heights": heights, "bounce": bounce,
             "timeline": timeline, "list": cards, "tower": tower, "trigger": trigger}


def draw(canvas: Image.Image, lib, g: dict, p: float, local: float, t: float) -> None:
    fn = TEMPLATES.get(g.get("type", ""))
    if fn is None:
        raise ValueError(f"unknown graphic type {g.get('type')!r}; use one of {sorted(TEMPLATES)}")
    L = Layer(top=int(g.get("top", TOP)), bottom=int(g.get("bottom", BOTTOM)))
    fn(L, g, max(0.0, min(1.0, p)), local, t)
    L.finish(canvas, lib)
