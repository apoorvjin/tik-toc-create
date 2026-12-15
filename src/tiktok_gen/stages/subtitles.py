"""Stage 6a: TikTok-style word-by-word subtitles (ASS, burned in) + SRT."""

from __future__ import annotations

import re
from pathlib import Path

from .. import config
from ..models import Script, Timeline, WordTiming

SUB_Y = 1400  # centre line of the subtitles; TikTok's own UI covers the bottom ~20%
MAX_WORDS = 3


def _ass_time(t: float) -> str:
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _srt_time(t: float) -> str:
    ms = max(0, round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _ass_colour(hex_rgb: str) -> str:
    r, g, b = hex_rgb[1:3], hex_rgb[3:5], hex_rgb[5:7]
    return f"&H00{b}{g}{r}&".upper()


def _clean(word: str) -> str:
    return word.replace("{", "(").replace("}", ")").replace("\\", "/")


def chunk_words(words: list[WordTiming], max_words: int = MAX_WORDS) -> list[list[WordTiming]]:
    """Group words into short on-screen chunks that never cross a line and
    break after punctuation."""
    chunks: list[list[WordTiming]] = []
    cur: list[WordTiming] = []
    for w in words:
        if cur and (w.line_index != cur[-1].line_index or len(cur) >= max_words):
            chunks.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[,.!?;:…।]$", w.word.rstrip("\"')")):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def build_ass(script: Script, timeline: Timeline) -> str:
    lang = config.LANGUAGES[script.language]
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.WIDTH}
PlayResY: {config.HEIGHT}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,{lang["font"]},{lang["sub_size"]},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,{lang["spacing"]},0,1,7,3,5,90,90,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    chunks = chunk_words(timeline.words)
    for ci, chunk in enumerate(chunks):
        line_end = timeline.lines[chunk[-1].line_index].end
        nxt = chunks[ci + 1][0].start if ci + 1 < len(chunks) else timeline.duration
        chunk_end = min(nxt, max(chunk[-1].end, line_end) + 0.25)
        colour = _ass_colour(script.character(chunk[0].speaker).color)
        for wi, w in enumerate(chunk):
            start = w.start
            end = chunk[wi + 1].start if wi + 1 < len(chunk) else chunk_end
            if end - start < 0.02:
                continue
            parts = []
            for k, other in enumerate(chunk):
                text = _clean(other.word.upper() if lang["upper"] else other.word)
                if k == wi:
                    parts.append(f"{{\\c{colour}\\fscx112\\fscy112}}{text}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}")
                else:
                    parts.append(text)
            body = f"{{\\pos({config.WIDTH // 2},{SUB_Y})}}" + " ".join(parts)
            events.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Word,,0,0,0,,{body}")
    return header + "\n".join(events) + "\n"


def build_srt(timeline: Timeline) -> str:
    out = []
    for i, line in enumerate(timeline.lines, 1):
        out.append(f"{i}\n{_srt_time(line.start)} --> {_srt_time(line.end)}\n{line.text}\n")
    return "\n".join(out)


def run(script: Script, timeline: Timeline, run_dir: Path) -> Path:
    ass = run_dir / "subtitles.ass"
    ass.write_text(build_ass(script, timeline), encoding="utf-8")
    (run_dir / "subtitles.srt").write_text(build_srt(timeline), encoding="utf-8")
    return ass
