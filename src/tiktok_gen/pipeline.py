"""Runs the stages in order and keeps every intermediate file in runs/<job>/."""

from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path

import soundfile as sf

from .assets import missing_assets
from .models import Script
from .stages import imagegen, music, qa, render, subtitles, visuals, voice
from .stages import script as script_stage


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "video"


def make(idea: str | None = None, script_path: Path | None = None, runs_dir: Path = Path("runs"),
         min_seconds: float = 30.0, max_seconds: float = 45.0) -> Path:
    if missing_assets():
        raise RuntimeError("Models/artwork not downloaded yet. Run: tiktok-gen setup")
    t0 = time.time()

    print("[1/6] script")
    if script_path:
        script = script_stage.load(script_path)
    elif idea:
        script = script_stage.generate(idea)
    else:
        raise ValueError("give an idea or --script")

    name = _slug(script.slug or script.title)
    run_dir = runs_dir / f"{datetime.now():%Y%m%d-%H%M%S}_{name}"
    run_dir.mkdir(parents=True, exist_ok=True)
    if idea:
        (run_dir / "idea.txt").write_text(idea)

    print("[2/6] voiceover + word timings")
    for attempt in range(3):
        try:
            voice_path, timeline = voice.run(script, run_dir, min_seconds, max_seconds)
            break
        except voice.DurationError as e:
            if not idea or attempt == 2:
                raise
            print(f"  {e}; asking the LLM to adjust")
            script = script_stage.generate(idea, feedback=str(e))
    (run_dir / "script.json").write_text(script.model_dump_json(indent=2))

    if any(s.visual.prompt and not s.visual.image for s in script.scenes):
        print("[2b] generating scene images (stable-diffusion.cpp, local)")
        imagegen.run(script, run_dir)
        (run_dir / "script.json").write_text(script.model_dump_json(indent=2))

    print("[3/6] music")
    music_path = music.run(script.music_mood, timeline.duration, run_dir)
    mix = render.mix_audio(voice_path, music_path, run_dir / "mix.wav")

    print("[4/6] subtitles")
    ass = subtitles.run(script, timeline, run_dir)

    print("[5/6] visuals + render")
    audio, sr = sf.read(voice_path, dtype="float32")
    renderer = visuals.StoryboardRenderer(script, timeline, audio, sr)
    video = render.render_video(renderer, timeline.duration, mix, ass, run_dir / f"{name}.mp4")
    renderer.cover(script.title).save(run_dir / "cover.jpg", quality=92)
    tags = " ".join(h if h.startswith("#") else f"#{h}" for h in script.hashtags)
    (run_dir / "post.txt").write_text(
        f"{script.caption}\n\n{tags}\n\n"
        "(When posting, switch on TikTok's 'AI-generated content' label.)\n"
    )

    print("[6/6] checks")
    report = qa.run(video, run_dir, min_seconds, max_seconds)
    for name, ok in report["checks"].items():
        print(f"  {'✔' if ok else '✘'} {name}")
    print(f"\nDone in {time.time() - t0:.0f}s -> {video}")
    return video
