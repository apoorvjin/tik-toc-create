"""Command line: `tiktok-gen setup`, `tiktok-gen make "idea"`."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from . import assets, pipeline

app = typer.Typer(add_completion=False, help="Zero-cost idea -> TikTok video pipeline.")


@app.command()
def setup(
    force: bool = typer.Option(False, help="Download again even if present."),
    images: bool = typer.Option(False, "--images", help="Also get the local AI image engine + model (~2.1 GB)."),
) -> None:
    """Download the free voice model and emoji artwork (~380 MB, once)."""
    assets.ensure_assets(force=force)
    if images:
        assets.ensure_image_engine(force=force)
    typer.echo("Ready.")


@app.command()
def make(
    idea: Optional[str] = typer.Argument(None, help="Your idea, in plain text."),
    script: Optional[Path] = typer.Option(None, "--script", "-s", help="Use a ready-made script JSON instead of the LLM."),
    out: Path = typer.Option(Path("runs"), help="Folder for results."),
    min_seconds: float = typer.Option(30.0, help="Shortest allowed video."),
    max_seconds: float = typer.Option(45.0, help="Longest allowed video (TikTok allows up to 10 min)."),
) -> None:
    """Make a 30-45 s vertical video with voiceover and subtitles."""
    if not idea and not script:
        raise typer.BadParameter("give an idea or --script FILE")
    pipeline.make(idea=idea, script_path=script, runs_dir=out, min_seconds=min_seconds, max_seconds=max_seconds)


if __name__ == "__main__":
    app()
