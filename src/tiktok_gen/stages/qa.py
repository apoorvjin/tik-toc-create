"""Stage 7: automatic checks on the finished video."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .. import config


def _probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def _loudness(path: Path) -> float | None:
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    return float(m[-1]) if m else None


def run(video: Path, run_dir: Path, lo: float = config.MIN_SECONDS, hi: float = config.MAX_SECONDS) -> dict:
    info = _probe(video)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    duration = float(info["format"]["duration"])
    lufs = _loudness(video)
    size_mb = video.stat().st_size / 1e6
    checks = {
        f"duration_{lo:g}_{hi:g}s": lo - 0.5 <= duration <= hi + 0.5,
        "vertical_1080x1920": (v["width"], v["height"]) == (config.WIDTH, config.HEIGHT),
        "h264": v["codec_name"] == "h264",
        "has_audio": a is not None,
        "loudness_near_-14_LUFS": lufs is not None and -17 <= lufs <= -11,
        "under_250MB": size_mb < 250,
    }
    report = {"duration": round(duration, 2), "loudness_lufs": lufs, "size_mb": round(size_mb, 2),
              "checks": checks, "passed": all(checks.values())}
    (run_dir / "qa_report.json").write_text(json.dumps(report, indent=2))
    return report
