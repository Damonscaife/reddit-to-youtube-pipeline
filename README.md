# Reddit to YouTube Automation Pipeline

An end to end Python pipeline that turns viral Reddit posts into narrated, fully edited YouTube Shorts and long form videos, with zero manual editing. Built and run in production for an active YouTube channel.

## What it does

1. **Fetch** — pulls top storytelling posts from curated subreddits (r/AmItheAsshole, r/pettyrevenge, etc.) using Reddit's public JSON and RSS endpoints. No API key required.
2. **Generate audio** — converts the cleaned story text into a natural voiceover using `edge-tts`.
3. **Add SFX** — scans the narration for keyword cues and mixes in matching sound effects at the right timestamps.
4. **Assemble** — renders a 9:16 Short (gameplay background, voiceover, and a styled Reddit post card overlay) or a 16:9 long form compilation of 3 to 5 stories with title cards between them.
5. **Generate metadata** — writes a title, description, and hashtag set for each video based on its content.
6. **Upload** — publishes the finished video to YouTube via the YouTube Data API v3, tracking what has already been uploaded so nothing gets posted twice.

## Why this exists

This was built to answer a simple question: can one person run a content channel with genuinely zero manual editing? Every step from source material to a published, monetizable video is scripted. The one deliberately manual decision left in the loop is which stories to feature and how to frame the title and description, since that's what separates a channel worth returning to from generic, forgettable AI content.

## Tech stack

- **Python 3** for the entire pipeline
- **Reddit public JSON/RSS** for source content (no API key needed)
- **edge-tts** for free, natural sounding text to speech
- **Pillow** for rendering the Reddit post card overlay
- **FFmpeg** for all audio/video mixing and rendering (called via subprocess, install separately)
- **YouTube Data API v3** (`google-api-python-client`, OAuth via `google-auth-oauthlib`) for publishing

## Setup

```bash
pip install -r requirements.txt
```

FFmpeg must also be installed and available on your PATH (`brew install ffmpeg` on macOS).

For uploads, you'll need your own YouTube Data API credentials:

1. Create a project in Google Cloud Console and enable the YouTube Data API v3.
2. Create OAuth client credentials and download them as `client_secrets.json` in this folder.
3. The first upload run will open a browser for one time authorization; after that, `token.json` is saved locally and reused.

Neither `client_secrets.json` nor `token.json` are included in this repo (see `.gitignore`) since they're personal credentials.

## Usage

```bash
python3 1_fetch_stories.py --limit 5
python3 2_generate_audio.py stories/stories_<timestamp>.json
python3 2b_add_sfx.py stories/stories_<timestamp>_with_audio.json
python3 3_assemble_longform.py stories/stories_<timestamp>_with_audio.json --background gameplay.mp4
python3 4_metadata.py --batch-dir longform/
python3 5_upload.py --dir longform/
```

Each script can also be run independently, and manifests are passed forward between steps as JSON so you can inspect or edit the content at any stage.

## Notes

This is a working production pipeline, not a demo or proof of concept. It's shared here as a portfolio piece showing full ownership of an automated content system, from raw source data through a published, revenue eligible video, with no manual editing step in between.
