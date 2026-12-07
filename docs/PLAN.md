# Text-to-TikTok Pipeline: Build Plan (zero cost)

**Goal:** You type an idea. The pipeline turns it into a 30–45 second vertical video with a voiceover, word-synced subtitles and visuals that match each line of the script. After you approve it, the pipeline can post it to TikTok.

> **Status (Phase 1 MVP built):** `tiktok-gen make` produces a saved MP4 with voiceover, synced subtitles, animated emoji storybook scenes and generated music, all free and local. The first visual style is an emoji storybook; stock footage (Pexels/Pixabay) and TikTok posting come in later phases. See the README to run it on a Mac.

**Constraint: zero cost.** No paid APIs and no subscriptions. Everything is either open-source software running on your own computer, or a free API that needs only a free account. The only things it uses are your computer's time and electricity.

```
idea (text)
   │
   ▼
[1] Script & storyboard ──► [2] Voiceover (TTS) ──► [3] Word timings
   (local LLM)               (Kokoro, local)         (faster-whisper, local)
                                                          │
                                                          ▼
[6] Compose & render ◄── [5] Music ◄──────── [4] Visuals per scene
   (ffmpeg)               (local CC0 library)    (Pexels/Pixabay free API,
   │                                              local AI images if GPU)
   ▼
[7] Automated QA ──► [8] Review ──► [9] Post to TikTok (free official API)
```

The main rule: **the voiceover sets the timing.** We record the narration first and get a timestamp for every word. Scene cuts, subtitles and visual changes all follow those timestamps. That keeps the picture, the subtitles and the story in sync.

---

## 0. The free stack at a glance

| Stage | Tool (free) | Runs where | Licence / terms |
|---|---|---|---|
| Script writing | **Ollama** running an open model (e.g. Qwen 2.5/3 7B–14B, Llama 3.x 8B, Gemma) | Your computer | Open weights |
| Script writing (alternative) | Free tier of a hosted API (e.g. Google AI Studio / Gemini, Groq) | Cloud | Free with rate limits; free tiers may use your prompts for training |
| Voiceover | **Kokoro-82M** (natural-sounding, fast on CPU); **Piper** as a lighter fallback | Your computer | Apache 2.0 / MIT |
| Word timings | **faster-whisper** with word timestamps (or WhisperX forced alignment) | Your computer | MIT / BSD |
| Stock video | **Pexels API** and **Pixabay API** | Cloud | Free API key; free to use commercially, no attribution required |
| AI images (only with a GPU) | **FLUX.1-schnell** or **SDXL-Turbo** via diffusers / ComfyUI | Your computer | Apache 2.0 / open licence (check per model) |
| Visual relevance check | **CLIP** (open_clip) | Your computer, CPU is fine | MIT |
| Music | A local folder of **CC0 / royalty-free tracks** you download once (Pixabay Music, Free Music Archive CC0, YouTube Audio Library) | Your computer | Check each track's licence |
| Subtitles + render | **ffmpeg** with libass | Your computer | LGPL/GPL |
| Posting | **TikTok Content Posting API** | Cloud | Free; needs a TikTok developer app |
| Interface | CLI, then optionally a **Telegram bot** (free) | Your computer | — |

**What "zero cost" trades away:** paid tools like ElevenLabs, AI video generators (Veo, Runway, Kling) and hosted image models are out. Quality comes from careful scripting, good stock footage selection, strong subtitles and pacing instead. Generation is also slower on a normal laptop than with paid cloud APIs (see section 4).

---

## 1. Stages in detail

### Stage 1: Script and storyboard (local LLM)
- **Input:** your idea text, plus optional settings: tone, niche, target length, voice, visual style.
- **Model:** an open model running in **Ollama**. A 7B–8B model runs on a typical laptop with 16 GB RAM; a 14B model writes better if you have the memory or a GPU. Ollama's *structured output* mode makes the model return JSON in a fixed schema, which we validate with Pydantic. If validation fails, the model is asked again with the error.
- **Alternative:** a free-tier hosted API, if your computer is too slow. The LLM sits behind a small interface, so switching is a config change.
- **Output schema (sketch):**
  ```json
  {
    "title": "...",
    "hook": "first line, must grab attention in 1-2 s",
    "scenes": [
      {
        "id": 1,
        "narration": "exact words spoken in this scene",
        "on_screen_text": "optional big caption / emphasis",
        "visual": {
          "search_terms": ["2-4 concrete, filmable terms for stock search"],
          "image_prompt": "used only if AI images are enabled",
          "motion": "slow zoom in | pan left | static"
        },
        "mood": "tense | upbeat | ..."
      }
    ],
    "cta": "closing line",
    "caption": "TikTok caption",
    "hashtags": ["#..."],
    "music_mood": "lofi | cinematic | ..."
  }
  ```
- **Length control:** speech runs at about 2.5 words per second, so 30–45 s is about **75–110 words**. If the measured voiceover length (Stage 2) falls outside 30–45 s, the script goes back to the LLM to be shortened or lengthened.
- **Structure:** hook (0–3 s), then 4–7 scenes of about 4–8 s each, then a payoff or call to action.
- **Smaller models need more help.** The prompt includes 2–3 example scripts per style, and a second short pass rewrites the hook. Search terms are asked to be concrete ("octopus swimming close-up", not "biology").

### Stage 2: Voiceover (Kokoro TTS, local)
- **Kokoro-82M** sounds close to paid voices, has several English voices (and some other languages), and runs faster than real time on a CPU.
- **Piper** is the fallback: lower quality, but very fast and very light.
- We generate one audio file **per scene**, then join them. Each scene's exact length is then known, and a single scene can be regenerated without redoing the rest.
- Post-processing with ffmpeg: trim silence, normalise loudness, add a short pause between scenes.

### Stage 3: Word-level timings (faster-whisper, local)
- We run **faster-whisper** (a small or base model is enough, since we already know the text) on each scene's audio to get the start and end of every word. Because the script text is known, the transcribed words are matched back to the script words so subtitles always show the *script's* spelling.
- **Output:** `timeline.json`, a list of `{word, start, end, scene_id}`. This is the shared timing reference for every later stage.

### Stage 4: Visuals per scene
Each scene's visual lasts exactly as long as that scene's voiceover.

1. **Stock video (default): Pexels and Pixabay APIs.** Both are free with an API key and allow commercial use.
   - Search with the scene's search terms, preferring portrait clips (fewer crop losses).
   - Download the top ~5 candidates' preview frames and rank them with **CLIP** against the scene's narration. Pick the best one not already used in this video.
   - Crop and scale to 1080×1920, then trim, loop or slow down to fit the scene length.
2. **Stock photos with pan and zoom:** if no good video clip is found, use a Pexels/Pixabay photo with a slow Ken Burns move in ffmpeg.
3. **Local AI images (optional, needs a GPU):** FLUX.1-schnell or SDXL-Turbo produce an image in seconds on a GPU with about 8 GB+ of memory. On CPU-only computers this takes minutes per image, so it stays switched off by default there.
4. **Text card (last resort):** a styled background with the scene's key phrase in big animated text. This always works and looks deliberate rather than broken.

A consistent colour grade (a LUT or ffmpeg `eq`/`colorbalance` filter) is applied to all clips so mixed sources look like one video.

### Stage 5: Music
- A local folder `assets/music/<mood>/` filled once with CC0 or royalty-free tracks. A small `licences.csv` records each track's source and licence.
- The script's `music_mood` picks a track. A random start point keeps repeated tracks from sounding identical.
- **Ducking:** sidechain compression in ffmpeg lowers the music whenever someone is speaking.
- TikTok's trending sounds cannot be added through the API; if you post to drafts, you can add one in the app.

### Stage 6: Subtitles and composition (ffmpeg)
- **Subtitles:** generated as an **ASS** file from `timeline.json`, in the karaoke style common on TikTok:
  - 1–3 words on screen at a time, the word being spoken highlighted, bold free font (e.g. Montserrat or Anton, both open-licensed) with a thick outline.
  - Placed in the **TikTok safe zone**: clear of the bottom ~20% (caption and music bar) and the right edge (like and share buttons).
  - Also exported as an `.srt` file.
- **Rendering:** ffmpeg with a filter graph built in Python: scene clips, then short crossfades, then the on-screen text, then the burned-in subtitles, then the mixed audio.
  - Output: 1080×1920, 30 fps, H.264, AAC 44.1 kHz, `+faststart`.

### Stage 7: Automated QA (all local)
- Duration between 30 and 45 s; resolution, codec and file size within TikTok's limits.
- Loudness around −14 LUFS, no clipping (ffmpeg `loudnorm` / `ebur128`).
- **Subtitle accuracy:** faster-whisper transcribes the final video; the transcript is compared with the script, and the video fails if the word error rate is too high.
- **Visual relevance:** CLIP scores one frame per scene against its narration; low-scoring scenes get the next-best clip.
- **Safety:** the local LLM checks the script for risky claims (medical, financial), real people, brands and copyrighted characters.

### Stage 8: Review step (on by default)
- The pipeline produces a preview MP4, a cover frame, the caption and the hashtags.
- You approve with one command (or a button in the Telegram bot). You can regenerate one scene, the voice, or the whole video.
- An `--auto-post` flag skips this once you trust the output.

### Stage 9: Posting to TikTok (free)
This uses the official **TikTok Content Posting API**, which costs nothing:
1. Create an app at developers.tiktok.com and add the **Login Kit** and **Content Posting API** products.
2. Log in once with OAuth 2.0 (scopes `video.publish` and/or `video.upload`). The refresh token is stored encrypted on your computer and the access token is refreshed automatically.
3. Call `creator_info/query` for the allowed privacy options, maximum video length and comment/duet/stitch settings.
4. Call `post/publish/video/init`, then upload the file in chunks with `FILE_UPLOAD` (no public web server needed).
5. Poll `post/publish/status/fetch` until the post succeeds or fails.

Two posting modes:
- **Upload to Drafts:** the video lands in your TikTok drafts; you publish it from the app with one tap.
- **Direct Post:** the video goes live immediately.

> ⚠️ **Important limitation:** until TikTok **audits and approves your app**, Direct Post can only publish **private (SELF_ONLY)** videos, and daily limits apply. The audit is free but takes time, so apply early. Until it is approved, use **Upload to Drafts**. TikTok also requires AI-generated content to be **labelled**; the pipeline sets the AI-content disclosure on every post.

---

## 2. Architecture

| Concern | Choice |
|---|---|
| Language | Python 3.11+ |
| Data models | Pydantic v2 (script, timeline and job schemas) |
| CLI | Typer: `tiktok-gen make "idea..."`, `tiktok-gen post <job_id>` |
| Phone interface (Phase 3) | Telegram bot (free): send an idea, receive the preview, tap "Post" |
| Job running | Simple local queue (SQLite) — no Redis or cloud services needed |
| Media | ffmpeg, plus pydub for audio handling |
| Storage | Local `runs/<job_id>/` directories |
| Secrets | `.env` file; TikTok tokens encrypted at rest |
| Packaging | Docker image (ffmpeg, fonts, models) or a plain `pip install` with a setup script |

### Swappable providers
Every engine sits behind a small interface, so a better free option (or a paid one later, if you ever want it) is a config change:
```python
class LLMProvider(Protocol):
    def generate_script(self, idea: str, style: Style) -> Script: ...
class TTSProvider(Protocol):
    def synthesize(self, text: str, voice: str) -> Path: ...
class VisualProvider(Protocol):
    def get_clip(self, scene: Scene, duration: float) -> Path: ...
class Publisher(Protocol):
    def publish(self, video: Path, meta: PostMeta) -> PublishResult: ...
```

### Run directory (all intermediate files are kept, so any stage can be resumed or rerun)
```
runs/2026-12-07_ab12cd/
  idea.txt  script.json
  audio/scene_01.wav ... voiceover.wav
  timeline.json
  visuals/scene_01.mp4 ...
  subtitles.ass  subtitles.srt
  final.mp4  cover.jpg
  qa_report.json  publish.json
```

### Repo layout
```
tik-toc-create/
  src/tiktok_gen/
    cli.py  config.py  models.py  pipeline.py
    stages/   script.py voice.py timing.py visuals.py music.py
              subtitles.py render.py qa.py publish.py
    providers/ ollama.py kokoro.py piper.py pexels.py pixabay.py
               clip_rank.py flux_local.py tiktok.py
  assets/fonts/  assets/music/<mood>/  assets/music/licences.csv
  prompts/       # script prompts + example scripts per style
  tests/
  Dockerfile  .env.example
```

---

## 3. Delivery phases

**Phase 0: Setup (≈1 day)**
- Repo skeleton, config, Dockerfile.
- Install Ollama and pull a model; download Kokoro and faster-whisper models.
- Free API keys: Pexels, Pixabay. Register the TikTok developer app now (its review takes time).
- Download a starter music library (~20 CC0 tracks across 4–5 moods) and two open-licensed fonts.

**Phase 1: MVP, idea to MP4 on disk (≈1 week)**
- Script generation with schema validation and the word-budget loop.
- Kokoro voiceover per scene, faster-whisper word timings.
- Pexels/Pixabay clips ranked by CLIP, photo and text-card fallbacks.
- Karaoke subtitles, ducked music, ffmpeg render.
- **Done when:** 10 different ideas all produce watchable 30–45 s videos with subtitles in sync, at no cost.

**Phase 2: Quality (≈1 week)**
- QA checks with automatic scene regeneration.
- Style presets ("explainer", "storytime", "facts", "motivational") with their own fonts, colours, voices and example scripts.
- Better hooks: generate three, have the LLM pick the strongest.
- Optional local AI images if you have a GPU.

**Phase 3: Posting and phone interface (≈1 week)**
- TikTok OAuth, token storage, chunked upload, status polling; drafts by default.
- Telegram bot: send an idea from your phone, get the preview back, tap to post.

**Phase 4: Ongoing**
- TikTok app audit for public Direct Post.
- Scheduling and batch generation from a list of ideas.
- Pull post statistics from TikTok and feed what performs well back into the prompts.

---

## 4. What it needs from your computer

| Setup | Script (7–8B LLM) | Voice + timings | Visuals | Render | **≈ Total per video** |
|---|---|---|---|---|---|
| Laptop, CPU only, 16 GB RAM | 1–3 min | < 1 min | stock: < 1 min | 1–2 min | **≈ 3–7 min** |
| Desktop with NVIDIA GPU (8 GB+) | < 30 s | < 30 s | stock < 1 min; AI images ~1 min | ~1 min | **≈ 2–4 min** |

These are estimates to verify in Phase 1. Minimum suggested: 16 GB RAM and ~20 GB free disk for models. With only 8 GB RAM, use a 3–4B model or the free-tier hosted LLM.

**Can it run without your computer?** A free option is GitHub Actions (free minutes; unlimited for public repos, a monthly allowance for private ones) triggered by a Telegram message or a GitHub issue. It is CPU-only and slower, but costs nothing. This is an optional extra for Phase 4.

---

## 5. Risks and how we handle them

| Risk | Mitigation |
|---|---|
| Local LLM writes weaker scripts than paid models | Example scripts in the prompt, strict JSON schema, a separate hook-rewrite pass, larger model if hardware allows |
| Stock footage doesn't match the narration | Concrete search terms, CLIP ranking, photo and text-card fallbacks |
| Voiceover too long or short | Measure the real audio and send the script back to adjust |
| Subtitles drift from the audio | Timings come from the audio itself, never estimated; Whisper check before posting |
| Free API limits (Pexels/Pixabay rate limits, free-tier LLM limits) | Cache downloaded clips locally; well within limits for a few videos a day |
| TikTok app not audited, so direct posts are private | Post to drafts until approved |
| Copyright and policy | Only CC0/royalty-free music with a licence log; stock with commercial-use licences; AI-content label on every post |
| Slow on older computers | Smaller models, Piper instead of Kokoro, stock-only visuals |

---

## 6. Decisions needed from you

1. **Your computer:** Windows, Mac or Linux? How much RAM? Do you have an NVIDIA GPU (or Apple Silicon)? This decides the model sizes and whether AI images are possible.
2. **Script model:** fully local (private, slower) or a free-tier hosted API (faster, rate-limited, prompts may be used for training)?
3. **Posting:** drafts with one-tap publish (recommended at first) or automatic?
4. **Interface:** command line only, or a Telegram bot as well?
5. **Content type:** facts, storytime, motivational, or something else? This sets the default style, voice and example scripts.
6. **Language:** English only, or others too? (Kokoro's quality varies by language.)
