"""Stage 2+3: voiceover with Kokoro (local, free) and word-level timings.

Each line is synthesised on its own with its speaker's voice, then the lines
are laid out with pauses. The measured audio becomes the Timeline that the
visuals and subtitles follow, so everything stays in sync.

Word timings: the stock Kokoro ONNX model doesn't report durations, so we
split each line's audio at the pauses after punctuation (found by silence
detection) and share the time inside each piece by phoneme count.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

from .. import config
from ..models import LineTiming, SceneTiming, Script, Timeline, WordTiming

SR = 24000
LEAD_IN = 0.35  # silence before the first line
LINE_GAP = 0.30  # between lines in a scene
SCENE_GAP = 0.60  # between scenes
TAIL = 1.2  # hold after the last line


class DurationError(RuntimeError):
    """The script can't be fitted into the 30-45 s window."""

    def __init__(self, msg: str, seconds: float):
        super().__init__(msg)
        self.seconds = seconds


@dataclass
class VoicedLine:
    scene_id: int
    speaker: str
    text: str
    audio: np.ndarray


@lru_cache(maxsize=1)
def _kokoro():
    from kokoro_onnx import Kokoro

    if not config.KOKORO_MODEL.exists():
        raise RuntimeError("Kokoro model missing. Run: tiktok-gen setup")
    return Kokoro(str(config.KOKORO_MODEL), str(config.KOKORO_VOICES))


def _pitch_shift(audio: np.ndarray, factor: float) -> np.ndarray:
    """Raise/lower pitch without changing speed (ffmpeg asetrate + atempo)."""
    if abs(factor - 1.0) < 0.01:
        return audio
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.wav"), Path(tmp, "out.wav")
        sf.write(src, audio, SR)
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af",
             f"asetrate={int(SR * factor)},aresample={SR},atempo={1 / factor:.5f}", str(dst)],
            check=True,
        )
        out, _ = sf.read(dst, dtype="float32")
    return out


def _trim(audio: np.ndarray, thresh: float = 0.01) -> np.ndarray:
    loud = np.flatnonzero(np.abs(audio) > thresh)
    if len(loud) == 0:
        return audio
    pad = int(0.03 * SR)
    return audio[max(0, loud[0] - pad): loud[-1] + pad]


@lru_cache(maxsize=512)
def _synth_cached(text: str, voice: str, speed: float, pitch: float, lang: str) -> np.ndarray:
    audio, sr = _kokoro().create(text, voice=voice, speed=speed, lang=lang)
    assert sr == SR, f"unexpected sample rate {sr}"
    return _trim(_pitch_shift(audio.astype(np.float32), pitch))


def _voice_lines(script: Script, speed: float) -> list[VoicedLine]:
    lang = config.LANGUAGES[script.language]["kokoro"]
    out = []
    for scene in script.scenes:
        for line in scene.lines:
            ch = script.character(line.speaker)
            out.append(VoicedLine(scene.id, line.speaker, line.text,
                                  _synth_cached(line.say or line.text, ch.voice, round(speed, 3), ch.pitch, lang)))
    return out


def _layout_seconds(lines: list[VoicedLine], gap_scale: float, tail: float) -> float:
    total = LEAD_IN + tail + sum(len(v.audio) / SR for v in lines)
    for prev, cur in zip(lines, lines[1:]):
        total += (SCENE_GAP if cur.scene_id != prev.scene_id else LINE_GAP) * gap_scale
    return total


def fit_duration(script: Script, lo: float = config.MIN_SECONDS, hi: float = config.MAX_SECONDS):
    """Pick speech speed, pause length and tail so the video lands in [lo, hi]."""
    last = 0.0
    for factor in (1.0, 0.92, 0.85, 1.1, 1.2):
        speed = script.speed * factor
        lines = _voice_lines(script, speed)
        for gap_scale, tail in ((1.0, TAIL), (1.4, 1.8), (1.8, 2.5), (0.7, 1.0)):
            last = _layout_seconds(lines, gap_scale, tail)
            if lo <= last <= hi:
                return lines, gap_scale, tail, speed
    words = script.word_count()
    if last < lo:
        raise DurationError(f"script too short ({words} words, ~{last:.1f}s); aim for 75-110 words", last)
    raise DurationError(f"script too long ({words} words, ~{last:.1f}s); aim for 75-110 words", last)


# ---------- word timings ----------

_PUNCT_PAUSE = re.compile(r"[,.!?;:…।]+[\"')\]]*$")


def _phoneme_weight(word: str, lang: str = "en-us") -> float:
    core = re.sub(r"[^\w']", "", word)
    if not core:
        return 0.5
    try:
        return max(1.0, len(_kokoro().tokenizer.phonemize(core, lang)))
    except Exception:  # tokenizer unavailable: letters are a fine proxy
        return max(1.0, len(core))


def _silences(audio: np.ndarray, min_len: float = 0.06, thresh: float = 0.012) -> list[tuple[float, float]]:
    hop = int(0.01 * SR)
    n = len(audio) // hop
    if n == 0:
        return []
    rms = np.sqrt((audio[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    quiet = rms < thresh
    out, start = [], None
    for i, q in enumerate(quiet):
        if q and start is None:
            start = i
        elif not q and start is not None:
            if (i - start) * 0.01 >= min_len:
                out.append((start * 0.01, i * 0.01))
            start = None
    return out


def word_timings(text: str, audio: np.ndarray, lang: str = "en-us") -> list[tuple[str, float, float]]:
    """Return (word, start, end) relative to the start of this line's audio."""
    words = text.split()
    dur = len(audio) / SR
    weights = [_phoneme_weight(w, lang) for w in words]
    total_w = sum(weights)

    # Anchors: word indices that end with punctuation (not the last word) where
    # a pause is expected. Snap each to the nearest detected silence.
    gaps = _silences(audio)
    cuts: list[tuple[int, float, float]] = []  # (word index, silence start, silence end)
    acc = 0.0
    for i, (w, wt) in enumerate(zip(words[:-1], weights[:-1])):
        acc += wt
        if not _PUNCT_PAUSE.search(w) or not gaps:
            continue
        guess = dur * acc / total_w
        s, e = min(gaps, key=lambda g: abs((g[0] + g[1]) / 2 - guess))
        prev_end = cuts[-1][2] if cuts else 0.0
        if abs((s + e) / 2 - guess) < 0.45 and s > prev_end:
            cuts.append((i, s, e))

    out: list[tuple[str, float, float]] = []
    seg_start_word, seg_start_t = 0, 0.0
    for idx, s, e in [*cuts, (len(words) - 1, dur, dur)]:
        seg = list(range(seg_start_word, idx + 1))
        seg_w = sum(weights[j] for j in seg)
        t = seg_start_t
        for j in seg:
            d = (s - seg_start_t) * weights[j] / seg_w
            out.append((words[j], t, t + d))
            t += d
        seg_start_word, seg_start_t = idx + 1, e
    return out


def build_timeline(script: Script, lines: list[VoicedLine], gap_scale: float, tail: float):
    """Lay the voiced lines out on one track and record every timing."""
    chunks: list[np.ndarray] = [np.zeros(int(LEAD_IN * SR), np.float32)]
    t = LEAD_IN
    line_timings: list[LineTiming] = []
    words: list[WordTiming] = []
    scene_bounds: dict[int, list[float]] = {}
    for i, v in enumerate(lines):
        if i > 0:
            gap = (SCENE_GAP if v.scene_id != lines[i - 1].scene_id else LINE_GAP) * gap_scale
            chunks.append(np.zeros(int(gap * SR), np.float32))
            t += int(gap * SR) / SR
        start = t
        chunks.append(v.audio)
        t += len(v.audio) / SR
        line_timings.append(LineTiming(scene_id=v.scene_id, speaker=v.speaker, text=v.text, start=start, end=t))
        for w, ws, we in word_timings(v.text, v.audio, config.LANGUAGES[script.language]["kokoro"]):
            words.append(WordTiming(word=w, start=start + ws, end=start + we, scene_id=v.scene_id,
                                    line_index=i, speaker=v.speaker))
        scene_bounds.setdefault(v.scene_id, [start, t])[1] = t
    chunks.append(np.zeros(int(tail * SR), np.float32))
    audio = np.concatenate(chunks)
    duration = len(audio) / SR

    # Scenes run back to back: each starts halfway through the gap before it.
    ids = [s.id for s in script.scenes]
    scenes = []
    for k, sid in enumerate(ids):
        start = 0.0 if k == 0 else (scene_bounds[ids[k - 1]][1] + scene_bounds[sid][0]) / 2
        end = duration if k == len(ids) - 1 else (scene_bounds[sid][1] + scene_bounds[ids[k + 1]][0]) / 2
        scenes.append(SceneTiming(id=sid, start=start, end=end))
    return audio, Timeline(duration=duration, scenes=scenes, lines=line_timings, words=words)


def run(script: Script, run_dir: Path, lo: float = config.MIN_SECONDS,
        hi: float = config.MAX_SECONDS) -> tuple[Path, Timeline]:
    lines, gap_scale, tail, speed = fit_duration(script, lo, hi)
    audio, timeline = build_timeline(script, lines, gap_scale, tail)
    path = run_dir / "voiceover.wav"
    sf.write(path, audio, SR)
    (run_dir / "timeline.json").write_text(timeline.model_dump_json(indent=2))
    print(f"  voiceover {timeline.duration:.1f}s (speed {speed:.2f}, pauses x{gap_scale})")
    return path, timeline
