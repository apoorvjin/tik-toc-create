# tik-toc-create

Type an idea, get a 30–45 second vertical (1080×1920) video with a voiceover, word-by-word subtitles and animated scenes that follow the story. **Zero cost:** everything runs on your own computer with free, open-source models and artwork.

What each run produces in `runs/<date>_<title>/`:

| File | What it is |
|---|---|
| `<title>.mp4` | **The video**, ready to save and upload to TikTok |
| `cover.jpg` | Cover image |
| `post.txt` | Caption and hashtags to paste into TikTok |
| `script.json`, `timeline.json` | The script and the measured timing of every word |
| `subtitles.srt` | Plain subtitles |
| `qa_report.json` | Automatic checks: length, size, format, loudness |

## Set up on a Mac (Apple M1 or newer)

```bash
# 1. Tools (Homebrew: https://brew.sh)
brew install python@3.12 ffmpeg ollama

# 2. Get the code and install
git clone https://github.com/apoorvjin/tik-toc-create.git
cd tik-toc-create
git checkout claude/focused-ride-ngdm5c   # until this branch is merged
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e .

# 3. Download the free voice model and emoji artwork (~380 MB, once)
tiktok-gen setup

# 4. A local script-writing model, only needed for free-text ideas
ollama serve &            # or open the Ollama app
ollama pull qwen2.5:7b    # 16 GB Mac. On an 8 GB Mac: ollama pull llama3.2:3b
                          # and run: export OLLAMA_MODEL=llama3.2:3b
```

## Make a video

From a ready-made script (no LLM needed):

```bash
tiktok-gen make --script examples/johnny_johnny.json
open runs/*/johnny-johnny-yes-papa.mp4
```

From an idea (the local LLM writes the script):

```bash
tiktok-gen make "Why do cats always land on their feet?"
```

To post it: AirDrop the `.mp4` to your phone (or open tiktok.com/upload on the Mac), paste the text from `post.txt`, and switch on TikTok's **AI-generated content** label. Automatic posting through TikTok's API is a later phase (see `docs/PLAN.md`).

## How it works

1. **Script:** the local LLM (Ollama) writes a structured script with characters, scenes, lines, emojis, colours and captions. It is checked against a schema and retried if invalid.
2. **Voiceover:** each line is spoken by its character's [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) voice (pitch raised for children). Pauses and speed adjust automatically so the video lands between 30 and 45 s.
3. **Timing:** every word's start and end time is measured from the audio. Scene changes, subtitles and animation all follow these times.
4. **Music:** a gentle music-box tune is generated from scratch. To use your own royalty-free tracks instead, put them in `assets/music/<mood>/` (moods: playful, calm, dramatic, upbeat).
5. **Subtitles:** 1–3 words at a time, with the spoken word highlighted in the speaker's colour, placed clear of TikTok's buttons.
6. **Visuals:** an animated storybook made with [Noto Emoji](https://github.com/googlefonts/noto-emoji) artwork. The character who is talking glows and bounces with their voice.
7. **Checks:** length, resolution, codec, loudness and file size.

## Hindi videos and your own photos

- Set `"language": "hi"` in the script to get Hindi voices (`hm_omega`, `hm_psi`, `hf_alpha`, `hf_beta`) and Devanagari subtitles (Mukta font). See `examples/hanuman_tal_jain_mandir.json`.
- Longer narrations: pass `--max-seconds`, e.g. `tiktok-gen make --script examples/hanuman_tal_jain_mandir.json --max-seconds 180`.
- Paintings and photos with camera moves: each scene can set `focus` ([x, y] from 0 to 1), `focus_to` (pan target), `zoom` ([start, end]), `tint` (colour wash, e.g. red for anger) and `shake`. See `examples/mahavir_chandkaushik/script.json` (put your `painting.jpg` beside it).
- Animation on top of an image: `fx` adds `petals` (flower shower), `sparkles`, `rays` (divine light), `embers` (tension) or `pulse` (heartbeat zoom). `sprites` makes an emoji fly along a path, e.g. a dove flying in: `{"emoji": "🕊️", "path": [[-0.2, 0.2], [0.45, 0.6]], "start": 0.1, "end": 0.6, "flip": true, "flap": true}`. See `examples/meghrath/script.json`.
- Small images are upscaled and sharpened automatically so close zooms stay crisp.
- Real photos: put images next to the script and add `"image": "temple.jpg"` to a scene's `visual`. The photo fills the screen with a slow zoom. Use `"props": []` on that scene if you don't want emojis over it.

## AI-generated scene images (free, local)

Give a scene a `prompt` instead of an `image`, and the pipeline paints it with
[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp), the local engine bundled by
[Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI), using the same model and settings
as its "Local Models" mode (Dreamshaper 8, 20 steps, CFG 7.5, euler_a, 512x896). No API key, no cost.

```bash
tiktok-gen setup --images    # ~2.1 GB model + the Metal engine build for Apple Silicon
tiktok-gen make --script examples/meghrath_ai/script.json --max-seconds 240
```

`image_style` (script level) is added to every prompt so all scenes share one look. Scenes with the same
prompt reuse one picture, and every picture is cached in `~/.tiktok-gen/cache/images`, so re-runs are fast.
On an M1 expect very roughly 20-60 s per image; this was tested on a Linux CPU build, not yet on a Mac.

## Explainer videos with animated graphics

For fact-heavy topics, a scene can show an infographic drawn from code
instead of emoji or pictures. It is free and fast, the numbers are exact, and it
animates in time with the voice. Set `visual.graphic` to one of these types:

| type | shows |
|---|---|
| `counter` | a number counting up (optionally with a rising price chart) |
| `race` | signals racing along lanes; each lane finishes in proportion to its `value` |
| `route` | a schematic map with places, links (`fibre`, `microwave`, `radio`, `detour`), seas and marks |
| `heights` | towers or bars growing side by side (`mast`, `eiffel`, `clock`, `bar`) |
| `bounce` | microwave blocked by Earth's curve vs shortwave bouncing off the sky |
| `timeline` | dated events appearing one after another |
| `list` | cards with an emoji and a line of text |
| `tower` | a lattice radio mast with dishes, radio waves and an optional price tag |
| `trigger` | orders sent ahead over fibre, then a tiny "FIRE" over radio |

When a number is written in a way the voice reads badly (for example `€250,000`),
add `"say"` to the line with the spoken form. The subtitles still show `text`.
See `examples/trading_towers/script.json` (about 3.5 minutes long):

    tiktok-gen make --script examples/trading_towers/script.json --max-seconds 330

## Writing your own script by hand

Copy `examples/johnny_johnny.json` and edit it. Characters each have an emoji, a voice, a pitch, a subtitle colour and a size (`scale`). Each scene lists its spoken lines and what is on screen. Available voices include `af_heart`, `af_bella`, `af_sarah`, `af_sky`, `am_michael`, `am_adam`, `am_puck`, `bf_emma` and `bm_george`.

## Licences

Code: this repository. Voice model: Kokoro-82M (Apache 2.0). Emoji artwork: Noto Emoji (Apache 2.0). Fonts: Anton and Mukta (SIL OFL, `assets/fonts/*-OFL.txt`).
