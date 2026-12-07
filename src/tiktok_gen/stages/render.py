"""Stage 6b: mix audio and render the final MP4 with ffmpeg."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .. import config
from .visuals import StoryboardRenderer


def mix_audio(voice: Path, music: Path, out: Path) -> Path:
    """Voice on top, music ducked under it, loudness normalised for TikTok."""
    graph = (
        "[0:a]aresample=44100,asplit=2[v][key];"
        "[1:a]aresample=44100,volume=0.30[m];"
        "[m][key]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[duck];"
        "[v][duck]amix=inputs=2:normalize=0:duration=first,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[out]"
    )
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice), "-i", str(music),
                    "-filter_complex", graph, "-map", "[out]", "-ac", "2", str(out)], check=True)
    return out


def render_video(renderer: StoryboardRenderer, duration: float, audio: Path, ass: Path, out: Path) -> Path:
    run_dir = out.parent
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{config.WIDTH}x{config.HEIGHT}",
        "-r", str(config.FPS), "-i", "-",
        "-i", audio.name,
        "-vf", f"ass={ass.name}:fontsdir={config.FONTS_DIR}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-profile:v", "high", "-r", str(config.FPS),
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-movflags", "+faststart", "-shortest", out.name,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=run_dir)
    assert proc.stdin is not None
    frames = int(round(duration * config.FPS))
    try:
        for i in range(frames):
            proc.stdin.write(renderer.frame(i / config.FPS).tobytes())
            if i % (config.FPS * 5) == 0:
                print(f"  rendering {i / config.FPS:5.1f}s / {duration:.1f}s", flush=True)
    finally:
        proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed while rendering the video")
    return out
