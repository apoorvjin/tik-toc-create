# Text-to-TikTok Pipeline: Build Plan

**Goal:** You type an idea. The pipeline turns it into a 30–45 second vertical video with a voiceover, word-synced subtitles and visuals that match each line of the script. After you approve it, the pipeline can post it to TikTok.

```
idea (text)
   │
   ▼
[1] Script & storyboard ──► [2] Voiceover (TTS) ──► [3] Word timings
        (LLM)                                             │
                                                          ▼
[6] Compose & render ◄── [5] Music & SFX ◄── [4] Visuals per scene
   │                                           (timed by the voice)
   ▼
[7] Automated QA ──► [8] Review (optional) ──► [9] Post to TikTok
```

The main rule: **the voiceover sets the timing.** We record the narration first and get a timestamp for every word. Scene cuts, subtitles and visual changes all follow those timestamps. That keeps the picture, the subtitles and the story in sync.

---

## 1. Stages in detail

### Stage 1: Script and storyboard (LLM)
- **Input:** your idea text, plus optional settings: tone, niche, target length, voice, visual style.
- **Model:** Claude (Sonnet for speed and cost, Opus when quality matters more). The model returns **structured JSON** that we check with a Pydantic schema, so later stages never parse loose text.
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
          "type": "stock_video | ai_image | ai_video",
          "prompt": "detailed visual description",
          "search_terms": ["for stock footage"],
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
- **Length control:** speech runs at about 2.5 words per second, so 30–45 s is about **75–110 words**. The prompt sets that word budget. If the measured voiceover length (Stage 2) falls outside 30–45 s, the script goes back to the LLM to be shortened or lengthened.
- **Structure:** hook (0–3 s), then 4–7 scenes of about 4–8 s each, then a payoff or call to action.

### Stage 2: Voiceover (TTS)
- **Main option:** **ElevenLabs**. The voices sound natural, and its *with-timestamps* endpoint returns a timestamp for every character, which we need for sync.
- **Other options:** OpenAI TTS or Azure Neural TTS (Azure returns word-boundary events). Free local options are **Kokoro** or **Piper**.
- We generate one audio file **per scene**, then join them. Each scene's exact length is then known, and a single scene can be regenerated without redoing the rest.
- Post-processing: trim silence, normalise loudness, add a short pause between scenes.

### Stage 3: Word-level timings
- If the TTS returns timestamps, we group the character timestamps into words.
- If it does not, we run **WhisperX** (forced alignment) on the voiceover audio to get the start and end of every word.
- **Output:** `timeline.json`, a list of `{word, start, end, scene_id}`. This is the shared timing reference for every later stage.

### Stage 4: Visuals per scene
Each scene's visual lasts exactly as long as that scene's voiceover. Three interchangeable providers:

| Provider | Quality | Cost | Speed | Notes |
|---|---|---|---|---|
| **Stock video** (Pexels / Pixabay APIs) | Real footage | Free | Fast | Best for factual or explainer content. The LLM provides the search terms; an optional ranking step checks the match with CLIP or a vision LLM. |
| **AI image + motion** (Flux, SDXL, gpt-image, etc.) | Stylised | Low | Medium | Pan and zoom (Ken Burns) is applied in ffmpeg. Works for any topic, with a consistent style. |
| **AI video** (Veo, Runway, Kling, Luma) | Highest | High | Slow | Clips of 5–8 s. Use for the hook scene or for premium videos. |

- Start with **stock video, falling back to AI images**. Add AI video later as a premium option.
- Clips are cropped and scaled to 1080×1920 (9:16), trimmed or looped to the scene length, and colour-matched.
- A consistent style prompt (a "style bible") keeps AI-generated scenes looking like one video.

### Stage 5: Music and sound effects
- Royalty-free background music chosen from a local library tagged by mood (or a music API).
- **Ducking:** sidechain compression in ffmpeg lowers the music whenever someone is speaking.
- Optional whoosh sounds on scene cuts.
- **Do not** use copyrighted music through the API. TikTok's trending sounds cannot be added by API; you can add one by hand in the app if you post to drafts.

### Stage 6: Subtitles and composition
- **Subtitles:** generated as an **ASS** file from `timeline.json`. They use the karaoke style common on TikTok:
  - 1–3 words on screen at a time, the word being spoken highlighted, bold font with a thick outline.
  - Placed in the **TikTok safe zone**: clear of the bottom ~20% (caption and music bar) and the right edge (like and share buttons).
  - Also exported as an `.srt` file for accessibility.
- **Rendering:** **ffmpeg** with a filter graph built in Python: scene clips, then crossfades, then the on-screen text, then the burned-in subtitles, then the mixed audio.
  - Output: 1080×1920, 30 fps, H.264 High, AAC 44.1 kHz, `+faststart`, around 8–12 Mbps.
- **Later option:** **Remotion** (React video templates) for animated titles, progress bars and branded intros. The pipeline is designed so the renderer can be swapped.

### Stage 7: Automated QA
Before anything is posted, the video must pass these checks:
- Duration is between 30 and 45 s. Resolution, codec and file size meet TikTok's limits.
- Loudness is around −14 LUFS and the audio never clips.
- **Subtitle accuracy:** run Whisper on the final video and compare its transcript with the script. Fail the video if the word error rate is too high.
- **Visual relevance:** a vision LLM checks one sampled frame per scene against that scene's narration. Scenes that score low are regenerated.
- **Safety:** the script goes through a content-policy check (medical or financial claims, real people, brands, copyrighted characters).

### Stage 8: Review step (optional, on by default at first)
- The pipeline produces a preview MP4, a thumbnail, the caption and the hashtags.
- You approve with one command or click. You can also regenerate a single scene, the voice, or the whole video.
- An `--auto-post` flag skips this step once you trust the output.

### Stage 9: Posting to TikTok
This uses the **TikTok Content Posting API**:
1. Create an app at developers.tiktok.com and add the **Login Kit** and **Content Posting API** products.
2. Log in once with OAuth 2.0 (scopes `video.publish` and/or `video.upload`). Store the refresh token encrypted, and refresh the access token automatically.
3. Call `creator_info/query` to get the privacy options, the maximum video length, and whether comments, duets and stitches are allowed for your account.
4. Call `post/publish/video/init`, then upload the file with `FILE_UPLOAD` (in chunks), or use `PULL_FROM_URL` from a verified domain.
5. Poll `post/publish/status/fetch` until the post succeeds or fails.

Two posting modes:
- **Direct Post:** the video goes live immediately.
- **Upload to Drafts (Inbox):** the video lands in your TikTok drafts so you can add a trending sound and publish it from the app.

> ⚠️ **Important limitation:** until TikTok **audits and approves your app**, Direct Post can only publish **private (SELF_ONLY)** videos, and there are daily posting limits. Applying for the audit is a project milestone (see Phase 4). Until then, use **Upload to Drafts** and publish from the app with one tap. TikTok also requires AI-generated content to be **labelled as AI-generated**, so the pipeline sets the AI-content disclosure.

---

## 2. Architecture and tech stack

| Concern | Choice |
|---|---|
| Language | Python 3.11+ |
| Data models | Pydantic v2 (script, timeline and job schemas) |
| CLI | Typer: `tiktok-gen make "idea..."`, `tiktok-gen post <job_id>` |
| API and web UI (Phase 3) | FastAPI with a simple web page (or a Telegram bot to submit ideas from your phone) |
| Job queue (Phase 3) | Redis with RQ or Celery. Each stage is an idempotent task |
| Media | ffmpeg, plus pydub/librosa for audio analysis |
| Storage | Local `runs/<job_id>/` directory first; S3/R2 later |
| Secrets | `.env` and pydantic-settings; TikTok tokens encrypted at rest |
| Deployment | Docker image with ffmpeg and fonts included; any VM or Cloud Run with a GPU only if self-hosting models |

### Provider abstraction
Every external service sits behind a small interface, so vendors can be swapped through config:
```python
class TTSProvider(Protocol):
    def synthesize(self, text: str, voice: str) -> TTSResult: ...   # audio + word timings
class VisualProvider(Protocol):
    def get_clip(self, scene: Scene, duration: float) -> Path: ...
class Publisher(Protocol):
    def publish(self, video: Path, meta: PostMeta) -> PublishResult: ...
```

### Run directory (all intermediate files are saved, so any stage can be resumed or rerun)
```
runs/2026-12-07_ab12cd/
  idea.txt
  script.json
  audio/scene_01.mp3 ... voiceover.wav
  timeline.json
  visuals/scene_01.mp4 ...
  music.mp3
  subtitles.ass / subtitles.srt
  final.mp4  thumbnail.jpg
  qa_report.json
  publish.json
```

### Proposed repo layout
```
tik-toc-create/
  src/tiktok_gen/
    cli.py
    config.py
    models.py            # Script, Scene, Timeline, Job
    pipeline.py          # orchestrates stages, resume/retry
    stages/
      script.py          # LLM storyboard
      voice.py           # TTS + alignment
      visuals.py         # stock / AI image / AI video
      music.py
      subtitles.py       # ASS karaoke generation
      render.py          # ffmpeg composition
      qa.py
      publish.py         # TikTok Content Posting API
    providers/           # elevenlabs.py, pexels.py, flux.py, tiktok.py ...
  assets/fonts/  assets/music/
  tests/
  Dockerfile
  .env.example
```

---

## 3. Delivery phases

**Phase 0: Setup (≈1 day)**
- Repo skeleton, config and secrets handling, Dockerfile with ffmpeg and fonts.
- Get API keys: Anthropic, ElevenLabs, Pexels. Register the TikTok developer app (TikTok's review takes time, so start early).

**Phase 1: MVP, idea to MP4 on disk (≈1 week)**
- Script generation with schema checks and the word-budget loop.
- ElevenLabs voiceover per scene, plus word timings.
- Pexels stock clips with AI-image fallback, cropped to 9:16 and fitted to each scene's length.
- Karaoke ASS subtitles and ffmpeg render with ducked music.
- CLI: `tiktok-gen make "Why octopuses have three hearts"` produces `final.mp4`.
- **Done when:** 10 different ideas all produce watchable 30–45 s videos with subtitles in sync.

**Phase 2: Quality and QA (≈1 week)**
- Whisper-based subtitle check, vision-LLM relevance scoring, regenerating individual scenes.
- Style presets (e.g. "explainer", "storytime", "facts", "motivational"), a font and colour theme per preset.
- Hook optimisation: the LLM writes three hooks and keeps the best one.
- Thumbnail or cover frame selection.

**Phase 3: Posting and interface (≈1 week)**
- TikTok OAuth flow, token storage, `creator_info`, chunked upload, status polling.
- Upload to Drafts by default; Direct Post (private until audited).
- Job queue, plus a FastAPI web page or Telegram bot: paste an idea, get a preview, tap "Post".

**Phase 4: Production (ongoing)**
- Apply for the TikTok app audit so Direct Post can publish public videos.
- Scheduling (post at chosen times), batch generation from a list of ideas.
- AI-video provider for hook scenes, voice cloning (your own voice), multi-language versions.
- Analytics loop: pull post performance and feed what works back into the script prompts.

---

## 4. Estimated cost per video (rough; check current provider pricing)

| Item | Low-cost setup | Premium setup |
|---|---|---|
| Script (LLM) | a few cents | a few cents to ~$0.25 |
| Voiceover (~100 words) | ~$0.02–0.10 | ~$0.10–0.30 |
| Visuals | $0 (stock) to ~$0.30 (AI images) | $2–10+ (AI video) |
| QA (Whisper + vision checks) | a few cents | a few cents |
| **Total** | **≈ $0.10–0.50** | **≈ $3–10+** |

Rendering runs on a CPU; a 45 s video takes about 30–90 s to render with ffmpeg.

---

## 5. Risks and how we handle them

| Risk | Mitigation |
|---|---|
| TikTok app not audited, so posts are private only | Post to Drafts until the audit is approved; apply early |
| Stock footage doesn't match the narration | Rank clips with a vision model, fall back to AI images |
| Voiceover too long or short | Measure the real audio length and send the script back to the LLM to adjust |
| Subtitles drift from the audio | Timings come from the TTS/alignment itself, never estimated; Whisper check before posting |
| Copyright and policy issues | Royalty-free music only, safety check on the script, AI-content label on every post |
| Provider outage or price change | Provider interfaces with configured fallbacks |
| "Generic AI slop" feel | Hook optimisation, style presets, strong subtitles, scene pacing of 2–6 s, regenerating individual scenes |

---

## 6. Decisions needed from you

1. **Visual style:** realistic stock footage, a stylised AI-art look, or a mix?
2. **Voice:** a stock ElevenLabs voice, or clone your own voice?
3. **Posting mode:** drafts with one-tap publish (recommended at first) or fully automatic?
4. **Interface:** CLI only, a small web page, or a Telegram/WhatsApp bot to send ideas from your phone?
5. **Budget per video:** low-cost (~$0.50) or premium AI video (~$5+)?
6. **Niche or format:** facts, storytime, motivational, product, news? This decides the default presets and prompts.

Once these are decided, start with Phase 0 and Phase 1. The first end-to-end MP4 should come out of the MVP.
