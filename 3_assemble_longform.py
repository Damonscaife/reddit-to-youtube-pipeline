#!/usr/bin/env python3
"""
REDDIT SHORTS — Step 3b: Assemble Longform Video (16:9 landscape, ~3 min)
Stitches 3-5 Reddit stories into one landscape video with title cards between stories.

Usage:
  python3 3_assemble_longform.py "stories/stories_with_audio.json" --background gameplay.mp4
"""

import argparse
import json
import os
import random
import subprocess
import sys
from datetime import datetime
from pathlib import Path

OUTPUT_DIR     = "longform"
LANDSCAPE_W    = 1920
LANDSCAPE_H    = 1080

# Card occupies a centered column — gameplay visible on left/right edges
CARD_W         = 1100
CARD_X         = (LANDSCAPE_W - CARD_W) // 2   # 410px from left
CARD_Y_START   = 70
CARD_Y_END     = 1010
CARD_AREA_H    = CARD_Y_END - CARD_Y_START      # 940px visible area


def get_duration(path: str) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True
    )
    return float(result.stdout.strip() or "0")


def get_random_start(bg_path: str, needed: float) -> float:
    bg_dur = get_duration(bg_path)
    max_start = max(0, bg_dur - needed - 2)
    return random.uniform(0, max_start) if max_start > 0 else 0


def generate_reddit_card(story: dict, tmp_dir: str) -> tuple:
    """Render a landscape-optimised Reddit card. Returns (path, height)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("Pillow not installed. Run: pip3 install Pillow")
        return None, 0

    PAD        = 50
    TEXT_W     = CARD_W - PAD * 2
    REDDIT_ORG = (255, 69, 0)
    DARK       = (26, 26, 27)
    BG         = (255, 255, 255)
    DIVIDER    = (237, 239, 241)

    def try_font(size):
        for fp in [
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
        ]:
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
        return ImageFont.load_default()

    sub_font   = try_font(34)
    title_font = try_font(44)
    body_font  = try_font(34)

    def wrap(text, font, max_w, draw):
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

    probe = Image.new("RGB", (CARD_W, 100))
    d     = ImageDraw.Draw(probe)

    title_lines = wrap(story["title"], title_font, TEXT_W, d)
    body_lines  = wrap(story["text"],  body_font,  TEXT_W, d)

    LINE_H_SUB   = 42
    LINE_H_TITLE = 54
    LINE_H_BODY  = 46

    total_h = (
        PAD
        + LINE_H_SUB + 12
        + len(title_lines) * LINE_H_TITLE + 20
        + 2 + 20
        + len(body_lines) * LINE_H_BODY
        + PAD
    )
    card_h = max(total_h, 400)

    img  = Image.new("RGBA", (CARD_W, card_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([(0, 0), (CARD_W - 1, card_h - 1)], radius=24, fill=BG)

    y = PAD
    draw.text((PAD, y), f"r/{story['subreddit']}", fill=REDDIT_ORG, font=sub_font)
    y += LINE_H_SUB + 12

    for line in title_lines:
        draw.text((PAD, y), line, fill=DARK, font=title_font)
        y += LINE_H_TITLE
    y += 20

    draw.line([(PAD, y), (CARD_W - PAD, y)], fill=DIVIDER, width=2)
    y += 2 + 20

    for line in body_lines:
        draw.text((PAD, y), line, fill=DARK, font=body_font)
        y += LINE_H_BODY

    os.makedirs(tmp_dir, exist_ok=True)
    card_path = os.path.join(tmp_dir, f"{story['id']}_card.png")
    img.save(card_path)
    return card_path, card_h


def generate_title_card(index: int, total: int, tmp_dir: str) -> str:
    """Render a 'Story X of Y' title card image."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    img  = Image.new("RGB", (LANDSCAPE_W, LANDSCAPE_H), (15, 15, 15))
    draw = ImageDraw.Draw(img)

    def try_font(size):
        for fp in [
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
        ]:
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
        return ImageFont.load_default()

    font_big   = try_font(90)
    font_small = try_font(50)

    text_big   = f"Story {index} of {total}"
    text_small = "Next Story"

    bb  = draw.textbbox((0, 0), text_big, font=font_big)
    tw  = bb[2] - bb[0]
    th  = bb[3] - bb[1]
    draw.text(((LANDSCAPE_W - tw) // 2, (LANDSCAPE_H - th) // 2 - 40),
              text_big, fill=(255, 255, 255), font=font_big)

    bb2 = draw.textbbox((0, 0), text_small, font=font_small)
    tw2 = bb2[2] - bb2[0]
    draw.text(((LANDSCAPE_W - tw2) // 2, (LANDSCAPE_H + th) // 2 + 10),
              text_small, fill=(160, 160, 160), font=font_small)

    path = os.path.join(tmp_dir, f"title_card_{index}.png")
    img.save(path)
    return path


def make_title_card_video(img_path: str, duration: float, out_path: str) -> bool:
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", img_path,
        "-t", str(duration),
        "-vf", f"scale={LANDSCAPE_W}:{LANDSCAPE_H}",
        "-c:v", "libx264", "-crf", "20", "-preset", "fast",
        "-pix_fmt", "yuv420p",
        "-an",
        out_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0


def assemble_segment(story: dict, bg_path: str, out_path: str, tmp_dir: str,
                     music_path: str = None) -> bool:
    """Render one story as a landscape video segment with optional per-story music."""
    audio_path     = story.get("sfx_audio_path") or story["audio_path"]
    audio_duration = get_duration(audio_path)
    bg_start       = get_random_start(bg_path, audio_duration)

    zoom_w = int(LANDSCAPE_W * 1.15)
    zoom_h = int(LANDSCAPE_H * 1.15)
    filter1 = (
        f"[0:v]trim=start={bg_start},setpts=PTS-STARTPTS,"
        f"scale={zoom_w}:{zoom_h}:force_original_aspect_ratio=increase,"
        f"crop={LANDSCAPE_W}:{LANDSCAPE_H},"
        f"boxblur=6:2,"
        f"eq=brightness=-0.15[bg]"
    )

    tmp_bg = os.path.join(tmp_dir, f"{story['id']}_bg.mp4")

    if music_path and os.path.exists(music_path):
        music_dur   = get_duration(music_path)
        music_start = random.uniform(0, max(0, music_dur - audio_duration - 2))
        audio_filter = (
            f"[1:a]volume=1.0[voice];"
            f"[2:a]atrim=start={music_start:.1f},asetpts=PTS-STARTPTS,"
            f"volume=0.10[music];"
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
            tmp_bg,
        ]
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
            tmp_bg,
        ]

    r1 = subprocess.run(cmd1, capture_output=True, text=True)
    if r1.returncode != 0:
        print(f"   BG render failed:\n{r1.stderr[-300:]}")
        return False

    card_path, card_h = generate_reddit_card(story, tmp_dir)
    if not card_path:
        return False

    if card_h <= CARD_AREA_H:
        card_y_expr = str(CARD_Y_START + (CARD_AREA_H - card_h) // 2)
    else:
        y_start  = CARD_Y_START
        y_end    = CARD_Y_END - card_h
        hold     = 1.0
        scroll_t = max(1.0, audio_duration - hold - 1.0)
        card_y_expr = (
            f"if(lt(t,{hold}),"
            f"{y_start},"
            f"max({y_end},{y_start}+({y_end}-{y_start})*(t-{hold})/{scroll_t:.2f}))"
        )

    filter2 = (
        f"[1:v]scale={CARD_W}:-1[card];"
        f"[0:v][card]overlay=x={CARD_X}:y='{card_y_expr}'"
    )
    cmd2 = [
        "ffmpeg", "-y",
        "-i", tmp_bg,
        "-i", card_path,
        "-filter_complex", filter2,
        "-c:v", "libx264", "-crf", "20", "-preset", "fast",
        "-c:a", "copy",
        out_path,
    ]
    r2 = subprocess.run(cmd2, capture_output=True, text=True)
    os.remove(tmp_bg)

    if r2.returncode != 0:
        print(f"   Card overlay failed:\n{r2.stderr[-300:]}")
        return False

    return True


def concat_segments(segment_paths: list, out_path: str, tmp_dir: str) -> bool:
    list_file = os.path.join(tmp_dir, "concat_list.txt")
    with open(list_file, "w") as f:
        for p in segment_paths:
            f.write(f"file '{os.path.abspath(p)}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", list_file,
        "-c", "copy",
        out_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"Concat failed:\n{r.stderr[-300:]}")
        return False
    return True


def add_music(video_path: str, music_path: str, out_path: str) -> bool:
    video_dur   = get_duration(video_path)
    music_dur   = get_duration(music_path)
    music_start = random.uniform(0, max(0, music_dur - video_dur - 2))

    audio_filter = (
        f"[0:a]volume=1.0[voice];"
        f"[1:a]atrim=start={music_start:.1f},asetpts=PTS-STARTPTS,"
        f"volume=0.10[music];"
        f"[voice][music]amix=inputs=2:duration=first[aout]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-i", music_path,
        "-filter_complex", audio_filter,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        out_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"Music mix failed:\n{r.stderr[-300:]}")
        return False
    return True


KEYWORD_TAGS = {
    "girlfriend":  ["relationship", "dating", "couple"],
    "boyfriend":   ["relationship", "dating", "couple"],
    "husband":     ["marriage", "married", "relationship"],
    "wife":        ["marriage", "married", "relationship"],
    "divorce":     ["divorce", "marriage", "relationship"],
    "cheating":    ["cheating", "relationship", "betrayal"],
    "mom":         ["family", "parents", "momlife"],
    "dad":         ["family", "parents", "fatherhood"],
    "sister":      ["family", "siblings"],
    "brother":     ["family", "siblings"],
    "in-law":      ["inlaws", "family", "marriage"],
    "mother-in-law": ["JUSTNOMIL", "inlaws", "family"],
    "wedding":     ["wedding", "bride", "marriage"],
    "baby":        ["parenting", "baby", "family"],
    "pregnant":    ["pregnancy", "parenting", "family"],
    "money":       ["money", "finance", "personalfinance"],
    "savings":     ["money", "savings", "finance"],
    "rent":        ["rent", "housing", "money"],
    "job":         ["work", "career", "job"],
    "boss":        ["work", "workplace", "career"],
    "fired":       ["work", "career", "fired"],
    "friend":      ["friendship", "friends", "social"],
    "neighbor":    ["neighbors", "community"],
    "roommate":    ["roommates", "living"],
    "revenge":     ["revenge", "pettyrevenge", "justice"],
    "toxic":       ["toxicrelationship", "drama", "mentalhealth"],
    "entitled":    ["entitledpeople", "karen", "drama"],
    "confession":  ["confession", "trueoffmychest", "story"],
    "secret":      ["secret", "confession", "drama"],
    "inheritance": ["inheritance", "family", "money"],
    "affair":      ["affair", "cheating", "relationship"],
    "custody":     ["custody", "divorce", "parenting"],
}

BASE_TAGS = ["reddit", "redditstories", "storytime", "viral",
             "reddit compilation", "reddit story"]


def story_hashtags_longform(stories: list) -> list:
    """Aggregate story-specific hashtags across all stories in the video."""
    combined = " ".join(
        s.get("title", "") + " " + s.get("text", "") for s in stories
    ).lower()
    subreddits = [s.get("subreddit", "").lower() for s in stories]

    found = set(BASE_TAGS)
    found.update(subreddits)

    for keyword, tags in KEYWORD_TAGS.items():
        if keyword in combined:
            found.update(tags)

    tag_list = list(found)
    random.shuffle(tag_list)
    return tag_list[:15]


def generate_metadata(stories: list, output_path: str, channel: str = "BurnerPost"):
    n = len(stories)

    title_options = [
        f"{n} Reddit Stories That Have The Internet DIVIDED 😤 #reddit",
        f"Reddit Storytime: {n} Wild Stories Back to Back 👀 #reddit",
        f"{n} AITA Stories That Split The Internet 🔥 #aita",
        f"Binge-Worthy Reddit Stories #{n} 😳 #reddit #storytime",
        f"{n} Unbelievable Reddit Stories You Need To Hear 👇 #reddit",
        f"The Most Insane Reddit Posts This Week ({n} Stories) 😤",
        f"{n} Reddit Stories That Will Make Your Jaw Drop 😳 #reddit",
    ]
    title = random.choice(title_options)

    story_titles = "\n".join(
        f"  {i+1}. {s['title'][:80]}" for i, s in enumerate(stories)
    )

    tags       = story_hashtags_longform(stories)
    hashtag_str = " ".join(f"#{t.replace(' ', '')}" for t in tags[:10])

    description = f"""📖 {n} back-to-back Reddit stories in one video.

{story_titles}

📲 Follow for daily Reddit content → @{channel}
👇 Drop your verdict in the comments

{hashtag_str}"""

    meta = {
        "title":       title,
        "description": description,
        "tags":        tags,
        "story_count": n,
        "clip_path":   os.path.abspath(output_path),
        "generated_at": datetime.now().isoformat(),
    }
    json_path = output_path.replace(".mp4", "_metadata.json")
    with open(json_path, "w") as f:
        json.dump(meta, f, indent=2)
    return meta, json_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest",      help="stories_with_audio.json from step 2")
    parser.add_argument("--background",  required=True, help="gameplay.mp4")
    parser.add_argument("--output-dir",  default=OUTPUT_DIR)
    parser.add_argument("--channel",     default="BurnerPost")
    parser.add_argument("--title-card-duration", type=float, default=2.0)
    args = parser.parse_args()

    if not os.path.exists(args.manifest):
        print(f"Manifest not found: {args.manifest}")
        sys.exit(1)
    if not os.path.exists(args.background):
        print(f"Background not found: {args.background}")
        sys.exit(1)

    with open(args.manifest) as f:
        stories = json.load(f)

    if not stories:
        print("No stories in manifest.")
        sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)
    tmp_dir = "tmp_longform"
    os.makedirs(tmp_dir, exist_ok=True)

    run_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    total  = len(stories)

    # Find all mp3 files — one will be randomly assigned per story
    music_files = sorted([f for f in os.listdir(".") if f.endswith(".mp3")])
    if music_files:
        print(f"🎵 Found {len(music_files)} music track(s): {', '.join(music_files)}")
    else:
        print("ℹ️  No .mp3 files found — videos will have voice only")

    print(f"\n🎬 Building longform video — {total} stories\n")

    segment_paths = []
    for i, story in enumerate(stories, 1):
        # Pick a random music track for this story (different from last if possible)
        if music_files:
            music_path = random.choice(music_files)
            print(f"── Story {i}/{total}: {story['title'][:55]}... 🎵 {music_path}")
        else:
            music_path = None
            print(f"── Story {i}/{total}: {story['title'][:65]}...")

        seg_path = os.path.join(tmp_dir, f"seg_{i:02d}.mp4")
        if not assemble_segment(story, args.background, seg_path, tmp_dir, music_path):
            print(f"   Skipping story {i}")
            continue
        segment_paths.append(seg_path)

        if i < total:
            print(f"   Adding title card → Story {i+1} of {total}")
            tc_img = generate_title_card(i + 1, total, tmp_dir)
            if tc_img:
                tc_vid = os.path.join(tmp_dir, f"title_{i+1:02d}.mp4")
                if make_title_card_video(tc_img, args.title_card_duration, tc_vid):
                    segment_paths.append(tc_vid)

        print(f"   ✅ Segment {i} done")

    if not segment_paths:
        print("No segments rendered.")
        sys.exit(1)

    print(f"\n🔗 Concatenating {len(segment_paths)} clips...")
    final_path = os.path.join(args.output_dir, f"{run_ts}_longform.mp4")
    if not concat_segments(segment_paths, final_path, tmp_dir):
        sys.exit(1)

    # Burn end card onto last 10 seconds of the final video
    endcard_path = os.path.join(os.path.dirname(__file__), "endcard_landscape.png")
    if not os.path.exists(endcard_path):
        endcard_path = "endcard_landscape.png"
    if os.path.exists(endcard_path):
        pre_dur = get_duration(final_path)
        ec_tmp  = final_path + ".ec.mp4"
        ec_start = max(0, pre_dur - 10)
        filter_ec = (
            f"[1:v]scale={LANDSCAPE_W}:{LANDSCAPE_H}[ec];"
            f"[0:v][ec]overlay=enable='gte(t,{ec_start:.2f})'"
        )
        cmd_ec = [
            "ffmpeg", "-y",
            "-i", final_path,
            "-i", endcard_path,
            "-filter_complex", filter_ec,
            "-c:v", "libx264", "-crf", "20", "-preset", "fast",
            "-c:a", "copy",
            "-movflags", "+faststart",
            ec_tmp,
        ]
        r_ec = subprocess.run(cmd_ec, capture_output=True, text=True)
        if r_ec.returncode == 0:
            os.replace(ec_tmp, final_path)
            print(f"🎬 End card burned in (last {min(10, pre_dur):.0f}s)")
        else:
            print(f"⚠️  End card overlay failed: {r_ec.stderr[-200:]}")
            if os.path.exists(ec_tmp):
                os.remove(ec_tmp)
    else:
        print("ℹ️  No endcard_landscape.png found — skipping end card")

    meta, json_path = generate_metadata(stories, final_path, args.channel)
    size_mb  = os.path.getsize(final_path) / (1024 * 1024)
    total_dur = get_duration(final_path)

    print(f"\n✅ Longform ready!")
    print(f"   File:     {final_path} ({size_mb:.1f} MB)")
    print(f"   Duration: {total_dur:.0f}s ({total_dur/60:.1f} min)")
    print(f"   Title:    {meta['title']}")
    print(f"   Metadata: {json_path}")
    print(f"\nUpload with:")
    print(f"   python3 5_upload.py --dir {args.output_dir}/")


if __name__ == "__main__":
    main()
