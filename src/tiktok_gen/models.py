"""Data models shared by every stage.

`Script` is what the LLM (or a hand-written JSON file) produces.
`Timeline` is what the voice stage measures; every later stage follows it.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
NARRATOR = "narrator"


class Character(BaseModel):
    id: str = Field(description="short lowercase id, e.g. 'papa'. Use 'narrator' for the storyteller.")
    emoji: str = Field("", description="one emoji that draws this character on screen; empty for the narrator")
    voice: str = Field("af_heart", description="Kokoro voice name")
    pitch: float = Field(1.0, ge=0.7, le=1.5, description=">1 sounds younger/higher, <1 deeper")
    color: str = Field("#FFE14D", description="subtitle highlight colour for this speaker")
    scale: float = Field(1.0, ge=0.6, le=1.4, description="on-screen size: ~1.15 for adults, ~0.85 for children")

    @field_validator("id")
    @classmethod
    def _slug(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9_]+", v):
            raise ValueError(f"character id must be lowercase letters/digits/underscore, got {v!r}")
        return v

    @field_validator("color")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not HEX.match(v):
            raise ValueError(f"color must look like #RRGGBB, got {v!r}")
        return v


class Line(BaseModel):
    speaker: str = Field(description="id of the character speaking this line")
    text: str = Field(min_length=1, description="exact words spoken (also the subtitle text)")
    say: str = Field("", description="optional spelled-out version for the voice, e.g. "
                                     "'two hundred and fifty thousand euros' for '€250,000'")


class Sprite(BaseModel):
    """An emoji that moves along a path on screen, e.g. a bird flying in."""
    emoji: str
    path: list[list[float]] = Field(min_length=2, description="screen points [x, y], 0-1 (may go off-screen)")
    start: float = Field(0.0, ge=0, le=1, description="scene progress when it starts moving")
    end: float = Field(0.5, ge=0, le=1, description="scene progress when it arrives")
    size: int = Field(260, ge=40, le=900)
    flip: bool = Field(False, description="mirror horizontally")
    flap: bool = Field(False, description="wing-flap squash while moving")
    hold: bool = Field(True, description="stay at the last point after arriving")


FX = Literal["petals", "sparkles", "rays", "embers", "pulse"]


class Visual(BaseModel):
    background: list[str] = Field(
        default_factory=lambda: ["#1E2A78", "#7B4BC4"],
        description="two #RRGGBB colours: top and bottom of the background gradient",
    )
    show: list[str] = Field(default_factory=list, description="character ids on screen, left to right (max 3)")
    props: list[str] = Field(default_factory=list, description="up to 4 emoji objects in the scene")
    caption: str = Field("", description="optional short headline shown at the top (max ~5 words)")
    image: str = Field("", description="optional path to a photo/painting for this scene")
    prompt: str = Field("", description="describe a picture to generate for this scene (local AI image)")
    video: str = Field("", description="optional path to a real video clip used as this scene's background")
    video_start: float = Field(0.0, ge=0, description="seconds into the clip where this scene starts")
    dim: float = Field(0.25, ge=0, le=0.8, description="darkening over a video so text stays readable")
    focus: list[float] = Field(default_factory=lambda: [0.5, 0.5],
                               description="where in the image the camera looks at the start: [x, y], 0-1")
    focus_to: list[float] = Field(default_factory=list, description="optional [x, y] the camera pans to")
    zoom: list[float] = Field(default_factory=lambda: [1.0, 1.1],
                              description="[start, end] zoom; 1 = the widest 9:16 view of the image")
    tint: str = Field("", description="optional #RRGGBB colour wash, e.g. red for anger, gold for calm")
    shake: bool = Field(False, description="camera shake, for shocking moments")
    fx: list[FX] = Field(default_factory=list,
                         description="animated layers: petals (flower shower), sparkles, rays (divine light), "
                                     "embers (tension), pulse (heartbeat zoom)")
    sprites: list[Sprite] = Field(default_factory=list)
    graphic: dict = Field(default_factory=dict,
                          description="optional animated infographic: {'type': counter|race|route|heights|"
                                      "bounce|timeline|list|tower|trigger, ...settings}")

    @field_validator("graphic")
    @classmethod
    def _graphic(cls, v: dict) -> dict:
        types = {"counter", "race", "route", "heights", "bounce", "timeline", "list", "tower", "trigger"}
        if v and v.get("type") not in types:
            raise ValueError(f"graphic type must be one of {sorted(types)}")
        return v

    @field_validator("focus", "focus_to")
    @classmethod
    def _point(cls, v: list[float]) -> list[float]:
        if v and (len(v) != 2 or not all(0 <= c <= 1 for c in v)):
            raise ValueError("focus must be [x, y] with values between 0 and 1")
        return v

    @field_validator("zoom")
    @classmethod
    def _zoom(cls, v: list[float]) -> list[float]:
        if len(v) != 2 or not all(1 <= z <= 4 for z in v):
            raise ValueError("zoom must be [start, end] with values between 1 and 4")
        return v

    @field_validator("tint")
    @classmethod
    def _tint(cls, v: str) -> str:
        if v and not HEX.match(v):
            raise ValueError("tint must look like #RRGGBB")
        return v
    search_terms: list[str] = Field(default_factory=list, description="stock-footage search terms (future use)")

    @field_validator("background")
    @classmethod
    def _bg(cls, v: list[str]) -> list[str]:
        if len(v) != 2 or not all(HEX.match(c) for c in v):
            raise ValueError("background must be exactly two #RRGGBB colours")
        return v

    @field_validator("show")
    @classmethod
    def _show(cls, v: list[str]) -> list[str]:
        if len(v) > 3:
            raise ValueError("show at most 3 characters per scene")
        return [s.strip().lower() for s in v]

    @field_validator("props")
    @classmethod
    def _props(cls, v: list[str]) -> list[str]:
        return v[:4]


class Scene(BaseModel):
    id: int
    lines: list[Line] = Field(min_length=1)
    visual: Visual = Field(default_factory=Visual)


class Script(BaseModel):
    title: str
    slug: str = Field("", description="optional ASCII file name for the video")
    language: Literal["en", "hi"] = "en"
    speed: float = Field(1.0, ge=0.7, le=1.4, description="base speaking speed")
    image_style: str = Field("", description="appended to every scene's image prompt for a consistent look")
    negative_prompt: str = Field(
        "blurry, lowres, deformed, disfigured, extra limbs, extra fingers, bad anatomy, text, watermark, "
        "signature, nsfw, nudity, gore, blood", description="things generated images should avoid")
    seed: int = Field(42, description="base seed for generated images")
    characters: list[Character] = Field(min_length=1)
    scenes: list[Scene] = Field(min_length=2, max_length=30)
    caption: str = Field("", description="TikTok post caption")
    hashtags: list[str] = Field(default_factory=list)
    music_mood: Literal["playful", "calm", "dramatic", "upbeat"] = "playful"

    @model_validator(mode="after")
    def _references(self) -> "Script":
        ids = {c.id for c in self.characters}
        for scene in self.scenes:
            for line in scene.lines:
                line.speaker = line.speaker.strip().lower()
                if line.speaker not in ids:
                    raise ValueError(f"scene {scene.id}: speaker {line.speaker!r} is not in characters {sorted(ids)}")
            for cid in scene.visual.show:
                if cid not in ids:
                    raise ValueError(f"scene {scene.id}: visual.show has unknown character {cid!r}")
        return self

    def character(self, cid: str) -> Character:
        return next(c for c in self.characters if c.id == cid)

    def word_count(self) -> int:
        return sum(len(line.text.split()) for s in self.scenes for line in s.lines)


class WordTiming(BaseModel):
    word: str
    start: float
    end: float
    scene_id: int
    line_index: int  # index into Timeline.lines
    speaker: str


class LineTiming(BaseModel):
    scene_id: int
    speaker: str
    text: str
    start: float
    end: float


class SceneTiming(BaseModel):
    id: int
    start: float
    end: float


class Timeline(BaseModel):
    duration: float
    scenes: list[SceneTiming]
    lines: list[LineTiming]
    words: list[WordTiming]
