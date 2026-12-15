"""Paths, download locations and default settings."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ASSETS_DIR = REPO_ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
MUSIC_DIR = ASSETS_DIR / "music"  # optional: assets/music/<mood>/*.mp3|wav

# Per-language settings: Kokoro language code, voices, and a font with the right script.
LANGUAGES = {
    "en": {"kokoro": "en-us", "font": "Anton", "font_file": "Anton-Regular.ttf", "upper": True,
           "sub_size": 110, "spacing": 2},
    "hi": {"kokoro": "hi", "font": "Mukta ExtraBold", "font_file": "Mukta-ExtraBold.ttf", "upper": False,
           "sub_size": 100, "spacing": 0},  # libass breaks Devanagari shaping if spacing != 0
}

# Large downloaded files (models, emoji artwork) live outside the repo.
HOME = Path(os.environ.get("TIKTOK_GEN_HOME", Path.home() / ".tiktok-gen"))
MODELS_DIR = HOME / "models"
EMOJI_DIR = HOME / "emoji"

KOKORO_MODEL = MODELS_DIR / "kokoro-v1.0.onnx"
KOKORO_VOICES = MODELS_DIR / "voices-v1.0.bin"
EMOJI_SPRITE = EMOJI_DIR / "noto-all.svg"

DOWNLOADS = {
    # Kokoro-82M TTS (Apache 2.0), ONNX export by the kokoro-onnx project.
    KOKORO_MODEL: "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    KOKORO_VOICES: "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
# Noto Emoji artwork (Apache 2.0) packaged as one SVG sprite on npm.
EMOJI_TARBALL = "https://registry.npmjs.org/@svgmoji/noto/-/noto-3.2.0.tgz"

# Video format
WIDTH, HEIGHT, FPS = 1080, 1920, 30
MIN_SECONDS, MAX_SECONDS = 30.0, 45.0

# Local LLM (Ollama). On an 8 GB Mac use a 3B model, e.g. "llama3.2:3b".
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
