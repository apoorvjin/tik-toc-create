"""Command line: `tiktok-gen setup`, `tiktok-gen make "idea"`."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from . import assets, pipeline

app = typer.Typer(add_completion=False, help="Zero-cost idea -> TikTok video pipeline.")


@app.command()
def setup(force: bool = typer.Option(False, help="Download again even if present.")) -> None:
    """Download the free voice model and emoji artwork (~380 MB, once)."""
    assets.ensure_assets(force=force)
    typer.echo("Ready.")


@app.command()
def make(
    idea: Optional[str] = typer.Argument(None, help="Your idea, in plain text."),
    script: Optional[Path] = typer.Option(None, "--script", "-s", help="Use a ready-made script JSON instead of the LLM."),
    out: Path = typer.Option(Path("runs"), help="Folder for results."),
) -> None:
    """Make a 30-45 s vertical video with voiceover and subtitles."""
    if not idea and not script:
        raise typer.BadParameter("give an idea or --script FILE")
    pipeline.make(idea=idea, script_path=script, runs_dir=out)


if __name__ == "__main__":
    app()
