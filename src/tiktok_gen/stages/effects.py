"""Animated layers drawn over a scene: flying sprites and particle effects."""

from __future__ import annotations

import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

from .. import config
from ..models import Sprite

W, H = config.WIDTH, config.HEIGHT


def _ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def heartbeat(t: float) -> float:
    """0..1 double-thump pulse, about 72 beats per minute."""
    ph = 2 * math.pi * 1.2 * t
    return max(0.0, math.sin(ph)) ** 12 + 0.6 * max(0.0, math.sin(ph - 0.9)) ** 12


@lru_cache(maxsize=1)
def _rays_levels() -> list[Image.Image]:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    ox, oy = W / 2, -250
    for k in range(9):
        a = math.radians(60 + k * 7.5)
        spread = math.radians(2.2)
        far = H * 1.6
        pts = [(ox, oy),
               (ox + far * math.cos(a - spread), oy + far * math.sin(a - spread)),
               (ox + far * math.cos(a + spread), oy + far * math.sin(a + spread))]
        d.polygon(pts, fill=(255, 236, 170, 70 if k % 2 else 45))
    layer = layer.filter(ImageFilter.GaussianBlur(28))
    levels = []
    for f in (0.45, 0.65, 0.85, 1.0):
        lv = layer.copy()
        lv.putalpha(layer.getchannel("A").point(lambda v, f=f: int(v * f)))
        levels.append(lv)
    return levels


@lru_cache(maxsize=1)
def _ember() -> Image.Image:
    g = Image.new("RGBA", (36, 36), (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse((10, 10, 26, 26), fill=(255, 140, 40, 230))
    return g.filter(ImageFilter.GaussianBlur(4))


class SceneEffects:
    def __init__(self, lib, seed: int) -> None:
        self.lib = lib
        rng = random.Random(seed)
        self.petals = [dict(x=rng.uniform(0, W), y0=-rng.uniform(80, H * 1.2), v=rng.uniform(170, 300),
                            amp=rng.uniform(30, 90), f=rng.uniform(0.4, 1.0), ph=rng.uniform(0, 6.3),
                            spin=rng.uniform(-90, 90), size=rng.randint(46, 82), e=rng.choice(["🌸", "🌸", "🌼"]))
                       for _ in range(38)]
        self.sparkles = [dict(x=rng.uniform(60, W - 60), y=rng.uniform(150, H * 0.7), f=rng.uniform(0.5, 1.2),
                              ph=rng.uniform(0, 6.3), size=rng.randint(36, 86)) for _ in range(22)]
        self.embers = [dict(x=rng.uniform(0, W), y0=rng.uniform(0, H), v=rng.uniform(60, 160),
                            amp=rng.uniform(10, 40), ph=rng.uniform(0, 6.3)) for _ in range(46)]
        self._rot: dict[tuple, Image.Image] = {}

    def _rotated(self, emoji: str, size: int, angle: float) -> Image.Image | None:
        key = (emoji, size // 4 * 4, int(angle) // 15 * 15)
        if key not in self._rot:
            img = self.lib.get(emoji, key[1])
            self._rot[key] = None if img is None else img.rotate(key[2], resample=Image.BILINEAR, expand=True)
        return self._rot[key]

    def draw(self, canvas: Image.Image, fx: list[str], t: float, local: float) -> None:
        if "rays" in fx:
            levels = _rays_levels()
            k = int((0.5 + 0.5 * math.sin(t * 1.4)) * (len(levels) - 1) + 0.5)
            canvas.alpha_composite(levels[k])
        if "embers" in fx:
            ember = _ember()
            for p in self.embers:
                y = (p["y0"] - p["v"] * local) % (H + 60) - 30
                x = p["x"] + p["amp"] * math.sin(t * 1.3 + p["ph"])
                if math.sin(t * 7 + p["ph"] * 3) > -0.6:
                    canvas.alpha_composite(ember, (int(x) - 18, int(y) - 18))
        if "sparkles" in fx:
            for p in self.sparkles:
                s = max(0.0, math.sin(2 * math.pi * p["f"] * t + p["ph"])) ** 2
                if s > 0.08:
                    img = self.lib.get("✨", p["size"] * s)
                    if img is not None:
                        canvas.alpha_composite(img, (int(p["x"] - img.width / 2), int(p["y"] - img.height / 2)))
        if "petals" in fx:
            for p in self.petals:
                y = p["y0"] + p["v"] * local
                if y < -100 or y > H + 100:
                    continue
                x = p["x"] + p["amp"] * math.sin(2 * math.pi * p["f"] * t + p["ph"])
                img = self._rotated(p["e"], p["size"], p["spin"] * t)
                if img is not None:
                    canvas.alpha_composite(img, (int(x - img.width / 2), int(y - img.height / 2)))


def sprite_pos(sp: Sprite, progress: float) -> tuple[float, float] | None:
    """Where the sprite is at this scene progress (0-1), or None if hidden."""
    if progress < sp.start:
        return None if sp.start > 0 else tuple(sp.path[0])  # type: ignore[return-value]
    if progress > sp.end and not sp.hold:
        return None
    u = _ease((progress - sp.start) / max(1e-6, sp.end - sp.start))
    seg = u * (len(sp.path) - 1)
    i = min(int(seg), len(sp.path) - 2)
    f = seg - i
    (x0, y0), (x1, y1) = sp.path[i], sp.path[i + 1]
    return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f


def draw_sprites(canvas: Image.Image, lib, sprites: list[Sprite], progress: float, t: float) -> None:
    for sp in sprites:
        pos = sprite_pos(sp, progress)
        if pos is None:
            continue
        img = lib.get(sp.emoji, sp.size)
        if img is None:
            continue
        moving = sp.start <= progress <= sp.end
        if sp.flip:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
        if sp.flap and moving:
            squash = 1 - 0.18 * abs(math.sin(t * 13))
            img = img.resize((img.width, max(1, int(img.height * squash))), Image.BILINEAR)
        bob = 0 if moving else 8 * math.sin(t * 2.2)
        x, y = pos[0] * W, pos[1] * H + bob
        canvas.alpha_composite(img, (int(x - img.width / 2), int(y - img.height / 2)))
