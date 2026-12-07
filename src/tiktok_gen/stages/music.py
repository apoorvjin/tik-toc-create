"""Stage 5: background music.

If assets/music/<mood>/ holds audio files (CC0 / royalty-free tracks you
downloaded), one is used. Otherwise a gentle music-box tune is synthesised
from scratch, so there is never a licensing question.
"""

from __future__ import annotations

import random
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from .. import config

SR = 44100

# mood -> (tempo bpm, root midi note, chord progression as scale-degree triads, minor?)
MOODS = {
    "playful": (112, 72, [0, 4, 5, 3], False),
    "upbeat": (124, 74, [0, 3, 4, 4], False),
    "calm": (84, 69, [0, 5, 3, 4], False),
    "dramatic": (92, 69, [0, 5, 3, 4], True),
}


def _freq(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _bell(freq: float, dur: float, amp: float) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    env = np.exp(-t * 4.0) * (1 - np.exp(-t * 400))
    tone = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * 2 * freq * t) + 0.12 * np.sin(2 * np.pi * 3.01 * freq * t)
    return (amp * env * tone).astype(np.float32)


def synth_music(seconds: float, mood: str, seed: int = 0) -> np.ndarray:
    bpm, root, prog, minor = MOODS.get(mood, MOODS["playful"])
    scale = [0, 2, 3, 5, 7, 8, 10] if minor else [0, 2, 4, 5, 7, 9, 11]
    rng = random.Random(seed)
    beat = 60 / bpm
    out = np.zeros(int((seconds + 3) * SR), np.float32)
    t, bar = 0.0, 0
    while t < seconds:
        degree = prog[bar % len(prog)]
        triad = [root + scale[(degree + k) % 7] + 12 * ((degree + k) // 7) for k in (0, 2, 4)]
        # bass on the downbeat
        _add(out, _bell(_freq(triad[0] - 24), beat * 3.5, 0.22), t)
        # arpeggio: 8 eighth notes per bar, small random variations
        pattern = [0, 1, 2, 1, 0, 2, 1, 2]
        for k, idx in enumerate(pattern):
            note = triad[idx] + (12 if rng.random() < 0.15 else 0)
            _add(out, _bell(_freq(note), beat * 1.5, 0.11), t + k * beat / 2)
        t += 4 * beat
        bar += 1
    out = out[: int(seconds * SR)]
    fade = int(1.5 * SR)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out / max(1e-6, np.abs(out).max()) * 0.6


def _add(buf: np.ndarray, clip: np.ndarray, at: float) -> None:
    i = int(at * SR)
    if i >= len(buf):
        return
    n = min(len(clip), len(buf) - i)
    buf[i: i + n] += clip[:n]


def run(mood: str, seconds: float, run_dir: Path) -> Path:
    path = run_dir / "music.wav"
    folder = config.MUSIC_DIR / mood
    tracks = sorted(p for p in folder.glob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"}) if folder.exists() else []
    if tracks:
        track = random.choice(tracks)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(track),
                        "-t", f"{seconds:.2f}", "-af", f"afade=t=out:st={max(0, seconds - 1.5):.2f}:d=1.5",
                        "-ar", str(SR), "-ac", "1", str(path)], check=True)
        print(f"  music: {track.name}")
    else:
        sf.write(path, synth_music(seconds, mood), SR)
        print(f"  music: generated '{mood}' music-box tune")
    return path
