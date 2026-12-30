"""Real video clips as scene backgrounds.

Each clip is decoded by ffmpeg, scaled and centre-cropped to fill the 9:16
frame, and looped if the scene is longer than the clip. Frames are read in
order; asking for an earlier frame (e.g. during a crossfade) restarts the
reader, which is rare.
"""

from __future__ import annotations

import subprocess

from PIL import Image

from .. import config

W, H, FPS = config.WIDTH, config.HEIGHT, config.FPS


class VideoBackground:
    def __init__(self, path: str, start: float = 0.0, dim: float = 0.25) -> None:
        self.path, self.start, self.dim = path, start, dim
        self.proc: subprocess.Popen | None = None
        self.index = -1
        self.frame: Image.Image | None = None
        self._shade = Image.new("RGBA", (W, H), (0, 0, 0, int(255 * dim))) if dim > 0 else None

    def _open(self) -> None:
        self.close()
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={W}:{H},fps={FPS},format=rgb24")
        cmd = ["ffmpeg", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{self.start:.3f}",
               "-i", self.path, "-an", "-vf", vf, "-f", "rawvideo", "-"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.index = -1

    def _read(self) -> bool:
        assert self.proc is not None and self.proc.stdout is not None
        buf = self.proc.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            return False
        self.index += 1
        img = Image.frombuffer("RGB", (W, H), buf, "raw", "RGB", 0, 1).convert("RGBA")
        if self._shade is not None:
            img.alpha_composite(self._shade)
        self.frame = img
        return True

    def at(self, local: float) -> Image.Image:
        want = max(0, int(local * FPS))
        if self.proc is None or want < self.index:
            self._open()
        while self.index < want:
            if not self._read():
                break
        if self.frame is None:
            raise RuntimeError(f"could not read video {self.path}")
        return self.frame.copy()

    def close(self) -> None:
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
            self.proc = None


def probe_ok(path: str) -> bool:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    return r.returncode == 0 and r.stdout.strip().isdigit()
