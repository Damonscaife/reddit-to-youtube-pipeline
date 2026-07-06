#!/usr/bin/env python3
"""
REDDIT SHORTS — Step 3: Assemble Final Short
Combines gameplay background + AI voiceover + Reddit card overlay into a 9:16 Short.

Usage:
  python3 3_assemble.py "stories/stories_with_audio.json" --background gameplay.mp4
"""

import argparse
import json
import os
import random
import subprocess
import sys
from datetime import datetime
from pathlib import Path


OUTPUT_DIR    = "shorts"
SHORTS_WIDTH  = 1080
SHORTS_HEIGHT = 1920

# The Reddit card occupies the center strip of the frame
CARD_MARGIN   = 50          # px from each side edge
CARD_Y_START  = 630         # top of card (~33% down) — leaves room for gameplay above
CARD_Y_END    = 1290        # bottom of card (~67% down) — leaves room for gameplay below
CARD_AREA_H   = CARD_Y_END - CARD_Y_START   # = 660px visible card area


def get_duration(path: str) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True
    )
    return float(result.stdout.strip() or "0")


def get_random_start(bg_path: str, audio_duration: float) -> float:
    bg_duration = get_duration(bg_path)
    max_start = max(0, bg_duration - audio_duration - 2)
    return random.uniform(0, max_start) if max_start > 0 else 0


def generate_reddit_card(story: dict) -> tuple:
    """
    Render the Reddit post as a styled white card image using Pillow.
    Returns (card_path, card_height) or (None, 0) on failure.
    """
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("⚠️  Pillow not installed. Run: pip3 install Pillow")
        return None, 0

    CARD_W      = SHORTS_WIDTH - CARD_MARGIN * 2   # 1000px
    PAD         = 40
    TEXT_W      = CARD_W - PAD * 2
    REDDIT_ORG  = (255, 69, 0)
    DARK        = (26, 26, 27)
    BG          = (255, 255, 255)
    DIVIDER     = (237, 239, 241)

    # Try system fonts; fall back to Pillow default
    def try_font(size, bold=False):
        candidates = [
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
            "/System/Library/Fonts/SFNSDisplay.ttf",
        ]
        for fp in candidates:
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
        return ImageFont.load_default()

    sub_font   = try_font(30)
    title_font = try_font(38)
    body_font  = try_font(30)

    def wrap(text, font, max_w, draw):
        """Word-wrap text to fit max_w pixels."""
        words = text.split()
        lines, cur = [], []
        for w in words:
            test = " ".join(cur + [w])
            if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
                cur.append(w)
            else:
                if cur:
                    lines.append(" ".join(cur))
                cur = [w]
        if cur:
            lines.append(" ".join(cur))
        return lines

    # --- measure heights ---
    probe = Image.new("RGB", (CARD_W, 100))
    d     = ImageDraw.Draw(probe)

    sub_lines   = [f"r/{story['subreddit']}"]
    title_lines = wrap(story["title"], title_font, TEXT_W, d)
    body_lines  = wrap(story["text"],  body_font,  TEXT_W, d)

    LINE_H_SUB   = 36
    LINE_H_TITLE = 48
    LINE_H_BODY  = 40

    total_h = (
        PAD
        + len(sub_lines)   * LINE_H_SUB   + 10
        + len(title_lines) * LINE_H_TITLE + 16
        + 2 + 16                             # divider
        + len(body_lines)  * LINE_H_BODY
        + PAD
    )
    card_h = max(total_h, 400)

    # --- draw card ---
    img  = Image.new("RGBA", (CARD_W, card_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([(0, 0), (CARD_W - 1, card_h - 1)],
                           radius=20, fill=BG)

    y = PAD

    # Subreddit name
    draw.text((PAD, y), f"r/{story['subreddit']}", fill=REDDIT_ORG, font=sub_font)
    y += LINE_H_SUB + 10

    # Title
    for line in title_lines:
        draw.text((PAD, y), line, fill=DARK, font=title_font)
        y += LINE_H_TITLE
    y += 16

    # Divider
    draw.line([(PAD, y), (CARD_W - PAD, y)], fill=DIVIDER, width=2)
    y += 2 + 16

    # Body
    for line in body_lines:
        draw.text((PAD, y), line, fill=DARK, font=body_font)
        y += LINE_H_BODY

    os.makedirs("tmp", exist_ok=True)
    card_path = f"tmp/{story['id']}_card.png"
    img.save(card_path)

    return card_path, card_h


def assemble_short(story: dict, bg_path: str, output_path: str) -> bool:
    """
    Build the final Short:
    - Blurred/darkened gameplay fills full 9:16 frame as background
    - Styled Reddit post card centered in the frame, scrolls if too tall
    - TTS voiceover audio
    """
    audio_path     = story.get("sfx_audio_path") or story["audio_path"]
    audio_duration = get_duration(audio_path)
    bg_start       = get_random_start(bg_path, audio_duration)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs("tmp", exist_ok=True)

    # Generate the Reddit card image
    print(f"🃏 Generating Reddit card...")
    card_path, card_h = generate_reddit_card(story)
    if not card_path:
        print("❌ Card generation failed — Pillow may not be installed.")
        return False

    print(f"🎬 Assembling Short: {Path(output_path).name}")

    # Pass 1: blurred bg + voiceover (+ optional music) → tmp file
    tmp_out = output_path + ".tmp.mp4"
    zoom_w = int(SHORTS_WIDTH * 1.25)
    zoom_h = int(SHORTS_HEIGHT * 1.25)
    filter1 = (
        f"[0:v]trim=start={bg_start},setpts=PTS-STARTPTS,"
        f"scale={zoom_w}:{zoom_h}:force_original_aspect_ratio=increase,"
        f"crop={SHORTS_WIDTH}:{SHORTS_HEIGHT},"
        f"boxblur=6:2,"
        f"eq=brightness=-0.15[bg]"
    )

    music_path = "music.mp3"
    has_music  = os.path.exists(music_path)

    if has_music:
        music_dur   = get_duration(music_path)
        music_start = random.uniform(0, max(0, music_dur - audio_duration - 2))
        audio_filter = (
            f"[1:a]volume=1.0[voice];"
            f"[2:a]atrim=start={music_start:.1f},asetpts=PTS-STARTPTS,"
            f"volume=0.12[music];"
            f"[voice][music]amix=inputs=2:duration=first[aout]"
        )
        cmd1 = [
            "ffmpeg", "-y",
            "-i", bg_path,
            "-i", audio_path,
            "-i", music_path,
            "-filter_complex", filter1 + ";" + audio_filter,
            "-map", "[bg]",
            "-map", "[aout]",
            "-t", str(audio_duration),
            "-c:v", "libx264", "-crf", "20", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            tmp_out,
        ]
        print(f"🎵 Mixing in background music...")
    else:
        cmd1 = [
            "ffmpeg", "-y",
            "-i", bg_path,
            "-i", audio_path,
            "-filter_complex", filter1,
            "-map", "[bg]",
            "-map", "1:a",
            "-t", str(audio_duration),
            "-c:v", "libx264", "-crf", "20", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            tmp_out,
        ]

    r1 = subprocess.run(cmd1, capture_output=True, text=True)
    if r1.returncode != 0:
        print(f"❌ Background render failed:\n{r1.stderr[-400:]}")
        return False

    # Pass 2: overlay the Reddit card onto the bg
    # If card fits in the visible area → center it
    # If card is taller → scroll it upward over the duration
    card_x = CARD_MARGIN

    if card_h <= CARD_AREA_H:
        # Center vertically in the card area
        card_y_expr = str(CARD_Y_START + (CARD_AREA_H - card_h) // 2)
    else:
        # Scroll: start at CARD_Y_START, scroll up to show the rest
        y_start  = CARD_Y_START
        y_end    = CARD_Y_END - card_h          # negative relative to y_start
        hold     = 1.0                          # hold 1s before scrolling
        scroll_t = max(1.0, audio_duration - hold - 1.0)
        # Clamp so we never go past y_end
        card_y_expr = (
            f"if(lt(t,{hold}),"
            f"{y_start},"
            f"max({y_end},{y_start}+({y_end}-{y_start})*(t-{hold})/{scroll_t:.2f}))"
        )

    card_w = SHORTS_WIDTH - CARD_MARGIN * 2
    filter2 = (
        f"[1:v]scale={card_w}:-1[card];"
        f"[0:v][card]overlay=x={card_x}:y='{card_y_expr}'"
    )
    cmd2 = [
        "ffmpeg", "-y",
        "-i", tmp_out,
        "-i", card_path,
        "-filter_complex", filter2,
        "-c:v", "libx264", "-crf", "20", "-preset", "fast",
        "-c:a", "copy",
        "-movflags", "+faststart",
        output_path,
    ]
    r2 = subprocess.run(cmd2, capture_output=True, text=True)
    os.remove(tmp_out)

    if r2.returncode != 0:
        print(f"❌ Card overlay failed:\n{r2.stderr[-400:]}")
        return False

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"✅ Short ready: {output_path} ({size_mb:.1f} MB)\n")
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", help="Path to stories JSON with audio (from step 2)")
    parser.add_argument("--background", required=True,
                        help="Path to gameplay video")
    parser.add_argument("--output-dir", default=OUTPUT_DIR)
    args = parser.parse_args()

    if not os.path.exists(args.manifest):
        print(f"❌ Manifest not found: {args.manifest}")
        sys.exit(1)

    if not os.path.exists(args.background):
        print(f"❌ Background video not found: {args.background}")
        sys.exit(1)

    with open(args.manifest) as f:
        stories = json.load(f)

    os.makedirs(args.output_dir, exist_ok=True)
    output_paths = []
    run_ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    for i, story in enumerate(stories, 1):
        print(f"\n── Short {i}/{len(stories)} ─────────────────────────────")
        print(f"   {story['title'][:70]}")

        out = os.path.join(args.output_dir, f"{run_ts}_{story['id']}_short.mp4")
        if assemble_short(story, args.background, out):
            output_paths.append(out)
            story["short_path"] = os.path.abspath(out)

    final_manifest = args.manifest.replace(".json", "_final.json")
    with open(final_manifest, "w") as f:
        json.dump(stories, f, indent=2)

    print(f"\n🎉 Done! {len(output_paths)} Shorts ready in '{args.output_dir}/'")
    print(f"\nNext — generate titles and descriptions:")
    for p in output_paths:
        print(f"   python3 4_metadata.py \"{p}\"")


if __name__ == "__main__":
    main()
