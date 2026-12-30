import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from tiktok_gen.models import Script, WordTiming
from tiktok_gen.stages import script as script_stage
from tiktok_gen.stages import subtitles, voice

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "johnny_johnny.json"


def test_example_script_is_valid():
    s = script_stage.load(EXAMPLE)
    assert 60 <= s.word_count() <= 125
    assert s.character("papa").emoji


def test_unknown_speaker_rejected():
    data = json.loads(EXAMPLE.read_text())
    data["scenes"][0]["lines"][0]["speaker"] = "ghost"
    with pytest.raises(ValidationError, match="ghost"):
        Script.model_validate(data)


def _w(word, start, line=0):
    return WordTiming(word=word, start=start, end=start + 0.2, scene_id=1, line_index=line, speaker="papa")


def test_chunks_break_on_punctuation_lines_and_length():
    words = [_w("Johnny,", 0), _w("Johnny!", 0.3), _w("Yes", 1, 1), _w("you", 1.2, 1),
             _w("are", 1.4, 1), _w("here", 1.6, 1)]
    chunks = [[w.word for w in c] for c in subtitles.chunk_words(words)]
    assert chunks == [["Johnny,"], ["Johnny!"], ["Yes", "you", "are"], ["here"]]


def test_word_timings_snap_to_pause_after_comma():
    sr = voice.SR
    tone = lambda s: (0.3 * np.sin(np.linspace(0, 2 * np.pi * 220 * s, int(sr * s)))).astype(np.float32)
    audio = np.concatenate([tone(0.5), np.zeros(int(0.3 * sr), np.float32), tone(0.5)])
    out = voice.word_timings("Johnny, Johnny!", audio)
    (_, s1, e1), (_, s2, e2) = out
    assert s1 == 0 and abs(e1 - 0.5) < 0.05
    assert abs(s2 - 0.8) < 0.05 and abs(e2 - 1.3) < 0.01


def test_llm_retries_until_valid(monkeypatch):
    replies = iter(["{not json", EXAMPLE.read_text()])
    monkeypatch.setattr(script_stage, "_chat", lambda messages, schema: next(replies))
    s = script_stage.generate("Johnny Johnny Yes Papa")
    assert s.title == "Johnny Johnny Yes Papa"


def test_hindi_danda_ends_a_chunk_and_font_has_no_spacing():
    words = [_w("पुराना", 0), _w("है।", 0.3), _w("जी", 1), _w("हाँ,", 1.2)]
    assert [[w.word for w in c] for c in subtitles.chunk_words(words)] == [["पुराना", "है।"], ["जी", "हाँ,"]]
    from tiktok_gen import config
    assert config.LANGUAGES["hi"]["spacing"] == 0  # libass breaks Devanagari otherwise


def test_hindi_example_is_valid():
    s = script_stage.load(EXAMPLE.parent / "hanuman_tal_jain_mandir.json")
    assert s.language == "hi" and len(s.scenes) == 10


def test_photo_camera_stays_inside_image_at_edges():
    from PIL import Image
    from tiktok_gen.stages.visuals import H, W, PhotoCamera
    img = Image.new("RGB", (1290, 1717), "#336699")
    cam = PhotoCamera(img, [0.0, 0.0], [1.0, 1.0], [1.0, 2.6], "#9A0000", True)
    for p in (0.0, 0.5, 1.0):
        frame = cam.view(p, p * 3)
        assert frame.size == (W, H)
        assert frame.getpixel((W // 2, H // 2))[2] > 0  # image content, not black padding


def test_sprite_path_and_effects_draw():
    from PIL import Image
    from tiktok_gen.models import Sprite
    from tiktok_gen.stages.effects import SceneEffects, heartbeat, sprite_pos
    from tiktok_gen.stages.visuals import H, W, emoji_library

    sp = Sprite(emoji="🕊️", path=[[0, 0], [1, 1]], start=0.2, end=0.6, hold=False)
    assert sprite_pos(sp, 0.1) is None              # not yet launched
    assert sprite_pos(sp, 0.2) == (0.0, 0.0)
    assert sprite_pos(sp, 0.6) == (1.0, 1.0)
    assert sprite_pos(sp, 0.9) is None              # flew away
    assert 0 <= heartbeat(0.2) <= 1.6
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    SceneEffects(emoji_library(), seed=1).draw(canvas, ["rays", "petals", "sparkles", "embers"], t=2.0, local=2.0)
    assert canvas.getbbox() is not None and canvas.convert("L").getextrema()[1] > 0


def test_imagegen_calls_engine_once_per_prompt(tmp_path, monkeypatch):
    import stat
    import sys
    from tiktok_gen import config
    from tiktok_gen.stages import imagegen

    calls = tmp_path / "calls.txt"
    fake = tmp_path / "sd-cli"
    fake.write_text(f"""#!{sys.executable}
import sys
from PIL import Image
a = sys.argv
open({str(calls)!r}, "a").write(" ".join(a[1:]) + "\\n")
Image.new("RGB", (int(a[a.index("-W") + 1]), int(a[a.index("-H") + 1])), "red").save(a[a.index("-o") + 1])
""")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    model = tmp_path / "model.safetensors"
    model.write_text("x")
    monkeypatch.setattr(config, "SDCPP_BIN", str(fake))
    monkeypatch.setattr(config, "IMAGE_CACHE", tmp_path / "cache")
    monkeypatch.setitem(config.IMAGE_MODELS, "dreamshaper-8", {**config.IMAGE_MODELS["dreamshaper-8"], "file": model})

    s = script_stage.load(EXAMPLE.parent / "meghrath_ai" / "script.json")
    assert imagegen.run(s, tmp_path / "run") == 18
    lines = calls.read_text().splitlines()
    assert len(lines) == 10                          # shared prompts are generated once
    assert "--steps 20" in lines[0] and "-W 512 -H 896" in lines[0] and "euler_a" in lines[0]
    assert all(Path(sc.visual.image).exists() for sc in s.scenes)


def test_trading_towers_example_valid_and_say_used_for_voice():
    s = script_stage.load(EXAMPLE.parent / "trading_towers" / "script.json")
    first = s.scenes[0].lines[0]
    assert "€250,000" in first.text and "two hundred and fifty thousand" in first.say
    assert all(sc.visual.graphic for sc in s.scenes)


def test_unknown_graphic_rejected():
    from pydantic import ValidationError

    from tiktok_gen.models import Visual

    with pytest.raises(ValidationError):
        Visual(graphic={"type": "hologram"})


def test_every_graphic_template_draws():
    from PIL import Image

    from tiktok_gen.stages import graphics

    s = script_stage.load(EXAMPLE.parent / "trading_towers" / "script.json")
    seen = set()
    for sc in s.scenes:
        g = sc.visual.graphic
        seen.add(g["type"])
        for p in (0.0, 0.5, 1.0):
            canvas = Image.new("RGBA", (1080, 1920), (0, 0, 0, 255))
            graphics.draw(canvas, None, g, p, p * 8, p * 8)
        assert canvas.getbbox() is not None
    assert seen == set(graphics.TEMPLATES)


def test_video_background_fills_vertical_frame_and_loops(tmp_path):
    import subprocess

    from tiktok_gen.stages.footage import VideoBackground

    clip = tmp_path / "wide.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=1",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    bg = VideoBackground(str(clip), dim=0.3)
    first = bg.at(0.0)
    assert first.size == (1080, 1920)
    looped = bg.at(1.5)  # past the 1 s clip: it loops instead of failing
    assert looped.size == (1080, 1920)
    again = bg.at(0.1)  # going back restarts the reader
    assert again.size == (1080, 1920)
    bg.close()
