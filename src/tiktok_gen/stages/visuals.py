"""Stage 4: animated storybook scenes drawn from free Noto emoji artwork.

Each scene is a colour-gradient backdrop with its characters and props.
Animation is driven by the voiceover timeline:
  * scenes change exactly when the narration moves to the next scene,
  * the character who is speaking glows and bounces with the loudness of
    their voice, everyone else idles,
  * characters, props and the headline pop in at the start of a scene.

Stock-footage providers (Pexels/Pixabay) can plug in later behind the same
`frame(t)` interface.
"""

from __future__ import annotations

import math
import random
import xml.etree.ElementTree as ET
from collections import OrderedDict
from functools import lru_cache
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .. import config
from ..models import Script, Timeline
from . import graphics
from .footage import VideoBackground
from .effects import SceneEffects, draw_sprites, heartbeat

W, H = config.WIDTH, config.HEIGHT
SVG_NS = "http://www.w3.org/2000/svg"
CHAR_Y = 820
PROP_Y = 1150
CAPTION_Y = 300
XFADE = 0.24  # seconds of crossfade between scenes
POP = 0.45  # seconds for pop-in


# ---------- emoji artwork ----------

class EmojiLibrary:
    def __init__(self) -> None:
        if not config.EMOJI_SPRITE.exists():
            raise RuntimeError("Emoji artwork missing. Run: tiktok-gen setup")
        ET.register_namespace("", SVG_NS)
        ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
        root = ET.parse(config.EMOJI_SPRITE).getroot()
        self._svgs = {el.get("id"): el for el in root if el.tag == f"{{{SVG_NS}}}svg" and el.get("id")}
        self._base: dict[str, Image.Image | None] = {}
        self._scaled: OrderedDict[tuple[str, int], Image.Image] = OrderedDict()

    @staticmethod
    def key(emoji: str) -> list[str]:
        cps = [f"{ord(c):04X}" for c in emoji]
        no_vs = [c for c in cps if c != "FE0F"]
        return ["-".join(cps), "-".join(no_vs), no_vs[0] if no_vs else ""]

    def has(self, emoji: str) -> bool:
        return any(k in self._svgs for k in self.key(emoji))

    def base(self, emoji: str) -> Image.Image | None:
        if emoji not in self._base:
            import resvg_py

            el = next((self._svgs[k] for k in self.key(emoji) if k in self._svgs), None)
            img = None
            if el is not None:
                svg = ET.tostring(el, encoding="unicode")
                png = resvg_py.svg_to_bytes(svg_string=svg, width=640, height=640)
                img = Image.open(BytesIO(bytes(png))).convert("RGBA")
            self._base[emoji] = img
        return self._base[emoji]

    def get(self, emoji: str, size: int) -> Image.Image | None:
        size = max(8, int(size) // 6 * 6)
        k = (emoji, size)
        if k in self._scaled:
            self._scaled.move_to_end(k)
            return self._scaled[k]
        base = self.base(emoji)
        if base is None:
            return None
        img = base.resize((size, size), Image.BILINEAR)
        self._scaled[k] = img
        if len(self._scaled) > 400:
            self._scaled.popitem(last=False)
        return img


@lru_cache(maxsize=1)
def emoji_library() -> EmojiLibrary:
    return EmojiLibrary()


# ---------- drawing helpers ----------

def _rgb(hex_: str) -> tuple[int, int, int]:
    return tuple(int(hex_[i: i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def _font(size: int, font_file: str = "Anton-Regular.ttf") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(config.FONTS_DIR / font_file), size)


def _ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _shade() -> Image.Image:
    """Darken the top and bottom so headlines and subtitles stay readable on photos."""
    ramp = np.concatenate([np.linspace(160, 0, H // 4), np.zeros(H - H // 4 - H * 2 // 5),
                           np.linspace(0, 180, H * 2 // 5)])[:H]
    alpha = np.repeat(ramp[:, None], W, axis=1).astype(np.uint8)
    return Image.fromarray(np.dstack([np.zeros_like(alpha)] * 3 + [alpha]), "RGBA")


class PhotoCamera:
    """A virtual camera over a still image: zooms and pans a 9:16 window."""

    def __init__(self, img: Image.Image, focus, focus_to, zoom, tint: str, shake: bool) -> None:
        self.img = img
        self.f0 = focus
        self.f1 = focus_to or focus
        self.z0, self.z1 = zoom
        self.shake = shake
        # tint + top/bottom shade merged into one overlay, composited once per frame
        self.overlay = _photo_shade()
        if tint:
            self.overlay = Image.alpha_composite(Image.new("RGBA", (W, H), (*_rgb(tint), 70)), self.overlay)
        ar = W / H
        self.base_w = min(img.width, img.height * ar)  # widest 9:16 window that fits
        self.base_h = self.base_w / ar

    def view(self, progress: float, t: float, pulse: float = 0.0) -> Image.Image:
        e = _ease(progress)
        z = (self.z0 + (self.z1 - self.z0) * e) * (1 + 0.04 * pulse)
        fx = self.f0[0] + (self.f1[0] - self.f0[0]) * e
        fy = self.f0[1] + (self.f1[1] - self.f0[1]) * e
        cw, ch = self.base_w / z, self.base_h / z
        cx = min(max(fx * self.img.width, cw / 2), self.img.width - cw / 2)
        cy = min(max(fy * self.img.height, ch / 2), self.img.height - ch / 2)
        if self.shake:
            amp = cw * 0.012
            cx += amp * math.sin(t * 47.0) * math.sin(t * 3.1)
            cy += amp * math.cos(t * 41.0) * math.sin(t * 2.3)
        box = (max(0.0, cx - cw / 2), max(0.0, cy - ch / 2),
               min(self.img.width, cx + cw / 2), min(self.img.height, cy + ch / 2))
        frame = self.img.resize((W, H), Image.BICUBIC, box=box).convert("RGBA")
        frame.alpha_composite(self.overlay)
        return frame


@lru_cache(maxsize=1)
def _photo_shade() -> Image.Image:
    return _shade()


@lru_cache(maxsize=8)
def _load_image(path: str) -> Image.Image:
    """Load once; small images are upscaled and sharpened so close zooms stay crisp."""
    img = Image.open(path).convert("RGB")
    factor = min(3.0, 2600 / max(1, min(img.width, img.height)))
    if factor > 1.2:
        img = img.resize((round(img.width * factor), round(img.height * factor)), Image.LANCZOS)
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=90, threshold=2))
    return img


def _gradient(top: str, bottom: str, seed: int) -> Image.Image:
    a, b = np.array(_rgb(top), float), np.array(_rgb(bottom), float)
    ramp = np.linspace(0, 1, H)[:, None]
    col = (a * (1 - ramp) + b * ramp).astype(np.uint8)
    img = Image.fromarray(np.repeat(col[:, None, :], W, axis=1), "RGB")
    # soft bokeh circles for depth
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rng = random.Random(seed)
    for _ in range(14):
        r = rng.randint(40, 170)
        x, y = rng.randint(0, W), rng.randint(0, H)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rng.randint(14, 34)))
    layer = layer.filter(ImageFilter.GaussianBlur(18))
    img = Image.alpha_composite(img.convert("RGBA"), layer)
    # vignette
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.75)) ** 2)
    shade = (np.clip(dist - 0.5, 0, 1) * 150).astype(np.uint8)
    vig = Image.fromarray(np.dstack([np.zeros_like(shade)] * 3 + [shade]), "RGBA")
    return Image.alpha_composite(img, vig)


def _glow(size: int, colour: str) -> Image.Image:
    g = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    r, gg, b = _rgb(colour)
    ImageDraw.Draw(g).ellipse((size * 0.18, size * 0.18, size * 0.82, size * 0.82), fill=(r, gg, b, 150))
    return g.filter(ImageFilter.GaussianBlur(size * 0.09))


def _caption_layer(text: str, lang: str = "en") -> Image.Image | None:
    if not text.strip():
        return None
    spec = config.LANGUAGES[lang]
    text = text.upper() if spec["upper"] else text
    size = 104
    while size > 50:
        font = _font(size, spec["font_file"])
        lines = _wrap(text, font, W - 160)
        if len(lines) <= 2:
            break
        size -= 8
    layer = Image.new("RGBA", (W, int(2.4 * size) + 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    y = 20
    for ln in lines:
        d.text((W // 2, y), ln, font=font, anchor="ma", fill="white", stroke_width=9, stroke_fill="black")
        y += int(size * 1.08)
    return layer


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if font.getlength(trial) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def _ease_back(x: float) -> float:
    """0 -> 1 with a small overshoot (pop)."""
    x = min(1.0, max(0.0, x))
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def _paste_center(canvas: Image.Image, img: Image.Image, cx: float, cy: float) -> None:
    canvas.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))


# ---------- scene renderer ----------

class StoryboardRenderer:
    def __init__(self, script: Script, timeline: Timeline, voice: np.ndarray, sample_rate: int) -> None:
        self.script, self.timeline = script, timeline
        self.lib = emoji_library()
        self.scenes = {s.id: s for s in script.scenes}
        self.bg = {s.id: _gradient(*s.visual.background, seed=s.id) for s in script.scenes}
        self.captions = {s.id: _caption_layer(s.visual.caption, script.language) for s in script.scenes}
        self.photos = {
            s.id: PhotoCamera(_load_image(s.visual.image), s.visual.focus, s.visual.focus_to,
                              s.visual.zoom, s.visual.tint, s.visual.shake)
            for s in script.scenes if s.visual.image
        }
        self.videos = {
            s.id: VideoBackground(s.visual.video, s.visual.video_start, s.visual.dim)
            for s in script.scenes if s.visual.video
        }
        self.glows: dict[tuple[str, int], Image.Image] = {}
        self.effects: dict[int, SceneEffects] = {}
        self.env = self._envelope(voice, sample_rate)
        for s in script.scenes:
            for e in [script.character(c).emoji for c in s.visual.show] + s.visual.props:
                if e and not self.lib.has(e):
                    print(f"  warning: no artwork for emoji {e!r} (scene {s.id}); it will be skipped")

    @staticmethod
    def _envelope(voice: np.ndarray, sr: int) -> np.ndarray:
        hop = sr // config.FPS
        n = len(voice) // hop
        rms = np.sqrt((voice[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
        rms = rms / max(1e-6, np.percentile(rms, 95))
        smooth = np.convolve(np.clip(rms, 0, 1.2), np.ones(3) / 3, mode="same")
        return smooth

    def _speaker_at(self, t: float) -> str | None:
        for ln in self.timeline.lines:
            if ln.start - 0.05 <= t <= ln.end + 0.05:
                return ln.speaker
        return None

    def _env_at(self, t: float) -> float:
        i = int(t * config.FPS)
        return float(self.env[i]) if 0 <= i < len(self.env) else 0.0

    def render_scene(self, sid: int, t: float) -> Image.Image:
        scene = self.scenes[sid]
        timing = next(s for s in self.timeline.scenes if s.id == sid)
        local = t - timing.start
        photo = self.photos.get(sid)
        video = self.videos.get(sid)
        if video is not None:
            canvas = video.at(local)
        elif photo is not None:
            span = max(0.1, timing.end - timing.start)
            pulse = heartbeat(t) if "pulse" in scene.visual.fx else 0.0
            canvas = photo.view(local / span, t, pulse)
        else:
            canvas = self.bg[sid].copy()
        if scene.visual.graphic:
            span = max(0.1, timing.end - timing.start)
            graphics.draw(canvas, self.lib, scene.visual.graphic, local / span, local, t)

        props = list(scene.visual.props)
        has_chars = any(self.script.character(c).emoji for c in scene.visual.show)
        if props and not has_chars and photo is None and video is None and not scene.visual.graphic:
            # no characters on screen: the first prop is the hero of the scene
            hero = props.pop(0)
            pop = _ease_back((local - XFADE / 2) / POP)
            if pop > 0.01:
                breathe = 1 + 0.035 * math.sin(t * 2.4) + 0.08 * min(1.0, local / 6)
                img = self.lib.get(hero, 560 * breathe * pop)
                if img is not None:
                    gsize = 900
                    glow = self.glows.setdefault(("#FFFFFF", gsize), _glow(gsize, "#FFFFFF"))
                    _paste_center(canvas, glow, W / 2, CHAR_Y - 50)
                    _paste_center(canvas, img, W / 2, CHAR_Y - 50 + 12 * math.sin(t * 1.7))

        # props: floating row, popping in one after another
        psize = 230 if len(props) <= 2 else 190
        for i, p in enumerate(props):
            pop = _ease_back((local - XFADE / 2 - 0.15 - i * 0.12) / POP)
            if pop <= 0.01:
                continue
            img = self.lib.get(p, psize * pop)
            if img is None:
                continue
            img = img.rotate(6 * math.sin(t * 1.6 + i), resample=Image.BILINEAR)
            x = W * (i + 1) / (len(props) + 1)
            y = PROP_Y + 14 * math.sin(t * 2.2 + i * 1.3)
            _paste_center(canvas, img, x, y)

        # characters
        speaker = self._speaker_at(t)
        env = self._env_at(t)
        shown = scene.visual.show
        base = {1: 560, 2: 400, 3: 310}.get(len(shown), 310)
        xs = {1: [0.5], 2: [0.28, 0.72], 3: [0.2, 0.5, 0.8]}.get(len(shown), [0.2, 0.5, 0.8])
        for i, cid in enumerate(shown):
            ch = self.script.character(cid)
            if not ch.emoji:
                continue
            pop = _ease_back((local - XFADE / 2 - i * 0.1) / POP)
            if pop <= 0.01:
                continue
            x = W * xs[i]
            size = base * ch.scale
            ground = CHAR_Y + base * (1 - ch.scale) / 2  # keep feet level when sizes differ
            talking = cid == speaker
            if talking:
                scale = 1.06 + 0.12 * env
                y = ground - 28 * env
                gsize = int(size * 1.6) // 20 * 20
                glow = self.glows.setdefault((ch.color, gsize), _glow(gsize, ch.color))
                _paste_center(canvas, glow, x, ground)
            else:
                scale = 0.94
                y = ground + 10 * math.sin(t * 2.0 + i * 2.1)
            img = self.lib.get(ch.emoji, size * scale * pop)
            if img is not None:
                if not talking and speaker is not None:
                    img = img.copy()
                    img.putalpha(img.getchannel("A").point(lambda a: int(a * 0.8)))
                _paste_center(canvas, img, x, y)

        # animated layers
        span = max(0.1, timing.end - timing.start)
        if scene.visual.sprites:
            draw_sprites(canvas, self.lib, scene.visual.sprites, local / span, t)
        if scene.visual.fx:
            fx = self.effects.setdefault(sid, SceneEffects(self.lib, seed=sid))
            fx.draw(canvas, scene.visual.fx, t, local)

        # headline
        cap = self.captions[sid]
        if cap is not None:
            pop = _ease_back((local - XFADE / 2) / POP)
            if pop > 0.01:
                c = cap.resize((max(1, int(cap.width * pop)), max(1, int(cap.height * pop))), Image.BILINEAR)
                canvas.alpha_composite(c, (int((W - c.width) / 2), int(CAPTION_Y - c.height * 0.25)))
        return canvas

    def frame(self, t: float) -> Image.Image:
        scenes = self.timeline.scenes
        k = next((i for i, s in enumerate(scenes) if s.start <= t < s.end), len(scenes) - 1)
        img = self.render_scene(scenes[k].id, t)
        # crossfade into the next scene around the boundary
        if k + 1 < len(scenes) and t > scenes[k].end - XFADE / 2:
            a = (t - (scenes[k].end - XFADE / 2)) / XFADE
            img = Image.blend(img, self.render_scene(scenes[k + 1].id, t), min(1.0, a))
        elif k > 0 and t < scenes[k].start + XFADE / 2:
            a = (t - (scenes[k].start - XFADE / 2)) / XFADE
            img = Image.blend(self.render_scene(scenes[k - 1].id, t), img, max(0.0, a))
        return img.convert("RGB")

    def cover(self, title: str) -> Image.Image:
        first = self.timeline.scenes[0]
        img = self.render_scene(first.id, min(first.end - 0.1, first.start + 1.2)).copy()
        cap = _caption_layer(title, self.script.language)
        if cap is not None:
            img.alpha_composite(cap, (0, 1350))
        return img.convert("RGB")
