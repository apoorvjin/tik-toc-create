"""One-time download of free models and artwork (`tiktok-gen setup`)."""

from __future__ import annotations

import io
import shutil
import tarfile
import urllib.request
from pathlib import Path

from . import config


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  downloading {dest.name} ...", flush=True)
    with urllib.request.urlopen(url, timeout=60) as resp, open(tmp, "wb") as out:
        shutil.copyfileobj(resp, out, length=1 << 20)
    tmp.replace(dest)


def ensure_assets(force: bool = False) -> None:
    for dest, url in config.DOWNLOADS.items():
        if force or not dest.exists():
            _download(url, dest)
    if force or not config.EMOJI_SPRITE.exists():
        print("  downloading Noto emoji artwork ...", flush=True)
        with urllib.request.urlopen(config.EMOJI_TARBALL, timeout=60) as resp:
            data = resp.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            sprite = tar.extractfile("package/sprites/all.svg")
            licence = tar.extractfile("package/LICENSE")
            if sprite is None:
                raise RuntimeError("emoji package layout changed: package/sprites/all.svg missing")
            config.EMOJI_DIR.mkdir(parents=True, exist_ok=True)
            config.EMOJI_SPRITE.write_bytes(sprite.read())
            if licence is not None:
                (config.EMOJI_DIR / "LICENSE").write_bytes(licence.read())


def missing_assets() -> list[Path]:
    return [p for p in [*config.DOWNLOADS, config.EMOJI_SPRITE] if not p.exists()]
