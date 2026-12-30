"""Stage 1: turn an idea into a structured Script with a local LLM (Ollama)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

from pydantic import ValidationError

from .. import config
from ..models import Script

EXAMPLE = Path(__file__).resolve().parents[3] / "examples" / "johnny_johnny.json"

SYSTEM = """You write scripts for 30-45 second vertical TikTok videos.
The video is an animated storybook: each scene shows emoji characters and
props on a coloured background, a voiceover reads the lines, and word-by-word
subtitles appear.

Rules:
- 75 to 110 spoken words in total (about 2.5 words per second).
- 4 to 7 scenes. Scene 1 is a hook that grabs attention in the first 2 seconds.
  The last scene is a payoff plus a short call to action.
- Every line's speaker must be the id of a character in "characters".
  Use a character with id "narrator" and an empty emoji for storytelling.
- Each on-screen character needs exactly ONE common emoji (e.g. 👦 👨 👵 🐶 🦊).
  Props are 0-4 common emoji objects that match what is being said.
- Kokoro voices: af_heart, af_bella, af_sarah, af_sky, am_michael, am_adam,
  am_echo, am_puck, bf_emma, bm_george. Use pitch 1.15-1.3 for children.
- Make characters easy to tell apart: different emoji shapes (e.g. 🧔 dad,
  👦 son) and scale ~1.15 for adults, ~0.85 for children.
- Give each speaking character a different bright subtitle colour (#RRGGBB).
- background is two #RRGGBB colours (top, bottom) that suit the scene's mood.
- caption is a short headline for the scene (max 5 words) or empty.
- Return ONLY JSON matching the schema."""


def load(path: Path) -> Script:
    path = Path(path)
    script = Script.model_validate_json(path.read_text(encoding="utf-8"))
    for scene in script.scenes:  # photo paths are relative to the script file
        if scene.visual.video:
            vid = (path.parent / scene.visual.video).expanduser().resolve()
            if vid.exists():
                scene.visual.video = str(vid)
            else:  # no clip yet: the scene keeps its drawn graphic
                print(f"  note: scene {scene.id}: no clip at {vid}, using its graphic instead")
                scene.visual.video = ""
        if scene.visual.image:
            img = (path.parent / scene.visual.image).expanduser().resolve()
            if not img.exists():
                raise FileNotFoundError(f"scene {scene.id}: image not found: {img}")
            scene.visual.image = str(img)
    return script


def _chat(messages: list[dict], schema: dict) -> str:
    body = json.dumps({
        "model": config.OLLAMA_MODEL,
        "messages": messages,
        "format": schema,
        "stream": False,
        "options": {"temperature": 0.7},
    }).encode()
    req = urllib.request.Request(f"{config.OLLAMA_URL}/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return json.loads(resp.read())["message"]["content"]
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Can't reach Ollama at {config.OLLAMA_URL} ({e.reason}). Start it with `ollama serve` "
            f"and pull the model with `ollama pull {config.OLLAMA_MODEL}`, or pass --script FILE."
        ) from e


def generate(idea: str, feedback: str | None = None, attempts: int = 3) -> Script:
    schema = Script.model_json_schema()
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "Example idea: Johnny Johnny Yes Papa nursery rhyme"},
        {"role": "assistant", "content": EXAMPLE.read_text(encoding="utf-8")},
        {"role": "user", "content": f"Idea: {idea}" + (f"\n\nFix this: {feedback}" if feedback else "")},
    ]
    last_err = ""
    for _ in range(attempts):
        raw = _chat(messages, schema)
        try:
            script = Script.model_validate_json(raw)
        except ValidationError as e:
            last_err = str(e)
        else:
            words = script.word_count()
            if 60 <= words <= 125:
                return script
            last_err = f"The script has {words} spoken words; it must have 75-110."
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": f"That JSON is not valid: {last_err}\nReturn corrected JSON only."}]
    raise RuntimeError(f"LLM did not produce a valid script after {attempts} attempts: {last_err}")
