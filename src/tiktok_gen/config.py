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

# Local image generation with stable-diffusion.cpp, the engine Open-Generative-AI bundles.
# Settings mirror that app's catalog (electron/lib/modelCatalog.js, localInference.js).
SDCPP_BIN = os.environ.get("SDCPP_BIN", "")  # optional explicit path to the sd / sd-cli binary
SDCPP_DIR = HOME / "bin" / "sdcpp"  # where `tiktok-gen setup --images` unpacks it
IMAGE_CACHE = HOME / "cache" / "images"
IMAGE_MODELS = {
    "dreamshaper-8": {
        "file": MODELS_DIR / "DreamShaper_8_pruned.safetensors",
        "url": "https://huggingface.co/Lykon/DreamShaper/resolve/main/DreamShaper_8_pruned.safetensors",
        "steps": 20, "cfg": 7.5, "sampler": "euler_a", "size": (512, 896),
    },
}
IMAGE_MODEL = os.environ.get("IMAGE_MODEL", "dreamshaper-8")
# Optional speed overrides (e.g. on a CPU-only machine: IMAGE_STEPS=12 IMAGE_SAMPLER=dpm++2m)
for _spec in IMAGE_MODELS.values():
    _spec["steps"] = int(os.environ.get("IMAGE_STEPS", _spec["steps"]))
    _spec["sampler"] = os.environ.get("IMAGE_SAMPLER", _spec["sampler"])
SDCPP_MAC_ZIP = ("https://github.com/Anil-matcha/Open-Generative-AI/releases/download/"
                 "v1.0.3-binaries/sd-cli-metal-macos-arm64.zip")

# Video format
WIDTH, HEIGHT, FPS = 1080, 1920, 30
MIN_SECONDS, MAX_SECONDS = 30.0, 45.0

# Local LLM (Ollama). On an 8 GB Mac use a 3B model, e.g. "llama3.2:3b".
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
