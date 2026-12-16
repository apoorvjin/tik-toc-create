"""Stage 4a: generate a picture for every scene that has a `prompt`.

Uses stable-diffusion.cpp locally (free), the same engine and model settings
as Open-Generative-AI's "Local Models" (Dreamshaper 8, 20 steps, CFG 7.5,
euler_a, 512x896 for 9:16). Images are cached by prompt, so re-running a
script only generates what changed.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import time
from pathlib import Path

from .. import config
from ..models import Script


def find_binary() -> Path | None:
    if config.SDCPP_BIN:
        return Path(config.SDCPP_BIN)
    if config.SDCPP_DIR.exists():
        for name in ("sd-cli", "sd"):
            for found in sorted(config.SDCPP_DIR.rglob(name)):
                if found.is_file():
                    return found
    return None


def _cache_key(prompt: str, negative: str, seed: int, model: str, spec: dict) -> str:
    raw = "|".join([model, prompt, negative, str(seed), str(spec["steps"]), str(spec["cfg"]),
                    spec["sampler"], "x".join(map(str, spec["size"]))])
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def generate(prompt: str, negative: str, seed: int, out: Path, model: str = config.IMAGE_MODEL) -> Path:
    spec = config.IMAGE_MODELS[model]
    cached = config.IMAGE_CACHE / f"{_cache_key(prompt, negative, seed, model, spec)}.png"
    if not cached.exists():
        binary = find_binary()
        if binary is None or not binary.exists():
            raise RuntimeError("stable-diffusion.cpp not found. Run: tiktok-gen setup --images  (or set SDCPP_BIN)")
        if not spec["file"].exists():
            raise RuntimeError(f"Image model missing: {spec['file']}. Run: tiktok-gen setup --images")
        config.IMAGE_CACHE.mkdir(parents=True, exist_ok=True)
        w, h = spec["size"]
        tmp = cached.with_suffix(".part.png")
        cmd = [str(binary), "-m", str(spec["file"]), "-p", prompt, "-n", negative,
               "-o", str(tmp), "--steps", str(spec["steps"]), "-W", str(w), "-H", str(h),
               "--cfg-scale", str(spec["cfg"]), "--seed", str(seed), "--sampling-method", spec["sampler"]]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not tmp.exists():
            raise RuntimeError(f"stable-diffusion.cpp failed:\n{(res.stderr or res.stdout)[-1500:]}")
        tmp.replace(cached)
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cached, out)
    return out


def run(script: Script, run_dir: Path) -> int:
    """Fill in scene.visual.image for scenes that have a prompt. Returns images made."""
    made = 0
    todo = [s for s in script.scenes if s.visual.prompt and not s.visual.image]
    for i, scene in enumerate(todo, 1):
        prompt = ", ".join(p for p in (scene.visual.prompt, script.image_style) if p)
        # identical prompts share one picture (and one seed), so scenes can reuse a shot
        seed = script.seed + int(hashlib.sha1(scene.visual.prompt.encode()).hexdigest()[:6], 16) % 10000
        t0 = time.time()
        out = generate(prompt, script.negative_prompt, seed, run_dir / "images" / f"scene_{scene.id:02d}.png")
        scene.visual.image = str(out.resolve())
        made += 1
        print(f"  image {i}/{len(todo)} (scene {scene.id}) {time.time() - t0:.0f}s")
    return made
