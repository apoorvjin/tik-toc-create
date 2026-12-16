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


def ensure_image_engine(force: bool = False) -> None:
    """Download the Dreamshaper 8 model and, on Apple Silicon, Open-Generative-AI's
    Metal build of stable-diffusion.cpp."""
    import platform
    import stat
    import zipfile

    spec = config.IMAGE_MODELS[config.IMAGE_MODEL]
    if force or not spec["file"].exists():
        _download(spec["url"], spec["file"])
    if config.SDCPP_BIN:
        return
    from .stages.imagegen import find_binary

    if find_binary() is not None and not force:
        return
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        zpath = config.SDCPP_DIR / "sd-metal.zip"
        _download(config.SDCPP_MAC_ZIP, zpath)
        with zipfile.ZipFile(zpath) as z:
            z.extractall(config.SDCPP_DIR)
        zpath.unlink()
        for f in config.SDCPP_DIR.rglob("*"):
            if f.is_file() and (f.name in ("sd", "sd-cli") or f.suffix == ".dylib"):
                f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        if find_binary() is None:
            raise RuntimeError(f"Downloaded engine but found no sd/sd-cli binary in {config.SDCPP_DIR}")
    else:
        raise RuntimeError(
            "No prebuilt engine for this platform. Build stable-diffusion.cpp "
            "(github.com/leejet/stable-diffusion.cpp) and set SDCPP_BIN to its sd-cli binary."
        )
