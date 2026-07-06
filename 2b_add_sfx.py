#!/usr/bin/env python3
"""
BurnerPost — Step 2b: Mix SFX into TTS Audio
Scans each story's narration script for keywords and mixes matching
sound effects at the right moments using proportional timestamp estimation.

Usage: python3 2b_add_sfx.py "stories/stories_with_audio.json"
Output: updates manifest with sfx_audio_path for each story
"""

import argparse
import json
import os
import random
import re
import subprocess
import sys

SFX_DIR = os.path.join(os.path.dirname(__file__), "sfx")

# keyword → (sfx_file, volume 0.0-1.0)
# Ordered by priority — first match wins per time window
KEYWORD_SFX = {
    # Big drama moments — highest priority
    "cheating":      ("record_scratch.wav",  0.85),
    "cheated":       ("record_scratch.wav",  0.85),
    "affair":        ("dramatic_hit.wav",    0.85),
    "pregnant":      ("dramatic_hit.wav",    0.90),
    "divorce":       ("sad_trombone.wav",    0.80),
    "fired":         ("explosion.wav",       0.85),
    "lawsuit":       ("dramatic_hit.wav",    0.85),
    "sued":          ("dramatic_hit.wav",    0.85),
    "exposed":       ("dramatic_hit.wav",    0.80),
    "arrested":      ("siren.wav",           0.80),
    "police":        ("siren.wav",           0.75),

    # Reactions
    "unbelievable":  ("crowd_gasp.wav",      0.80),
    "shocked":       ("crowd_gasp.wav",      0.75),
    "screamed":      ("scream.wav",          0.75),
    "screaming":     ("scream.wav",          0.75),
    "shattered":     ("glass_shatter.wav",   0.80),
    "crashed":       ("explosion.wav",       0.80),
    "crash":         ("glass_shatter.wav",   0.75),
    "exploded":      ("explosion.wav",       0.85),

    # Win/lose
    "revenge":       ("evil_laugh.wav",      0.80),
    "won":           ("victory_fanfare.wav", 0.80),
    "winning":       ("victory_fanfare.wav", 0.75),
    "promoted":      ("level_up.wav",        0.80),
    "hired":         ("level_up.wav",        0.75),
    "lost":          ("fail_horn.wav",       0.75),
    "failed":        ("fail_horn.wav",       0.75),
    "blocked":       ("wrong_buzzer.wav",    0.70),
    "wrong":         ("wrong_buzzer.wav",    0.65),

    # Money
    "money":         ("cash_register.wav",   0.70),
    "paid":          ("cash_register.wav",   0.70),
    "inheritance":   ("coins.wav",           0.75),
    "salary":        ("coins.wav",           0.70),
    "refund":        ("cash_register.wav",   0.70),

    # Relationships
    "wedding":       ("victory_fanfare.wav", 0.75),
    "married":       ("bell.wav",            0.70),
    "dumped":        ("sad_trombone.wav",    0.80),
    "breakup":       ("sad_trombone.wav",    0.75),
    "crying":        ("sad_trombone.wav",    0.65),
    "devastated":    ("sad_trombone.wav",    0.70),
    "lied":          ("record_scratch.wav",  0.80),
    "lying":         ("record_scratch.wav",  0.75),

    # Tension/comedy
    "nervously":     ("heartbeat.wav",       0.65),
    "nervous":       ("heartbeat.wav",       0.60),
    "scared":        ("heartbeat.wav",       0.65),
    "awkward":       ("awkward_silence.wav", 0.70),
    "embarrassed":   ("slide_whistle.wav",   0.70),
    "embarrassing":  ("slide_whistle.wav",   0.70),
    "oops":          ("slide_whistle.wav",   0.75),
    "whoops":        ("slide_whistle.wav",   0.75),
    "hilarious":     ("clapping.wav",        0.65),
    "amazing":       ("success_chime.wav",   0.65),
    "perfect":       ("sparkle.wav",         0.65),
    "entitled":      ("wrong_buzzer.wav",    0.70),
    "karen":         ("record_scratch.wav",  0.80),
    "quit":          ("record_scratch.wav",  0.75),
}

# Don't fire SFX closer than this many seconds apart
MIN_GAP_SECONDS = 4.0
# Max SFX events per story
MAX_SFX_PER_STORY = 6


def find_sfx_events(script_text: str, audio_duration: float) -> list:
    """
    Scan script for keywords, estimate timestamps proportionally,
    return list of (timestamp, sfx_path, volume).
    """
    words = script_text.lower().split()
    total_words = len(words)
    if total_words == 0 or audio_duration == 0:
        return []

    events = []
    last_event_time = -MIN_GAP_SECONDS  # allow first event immediately

    for i, word in enumerate(words):
        clean = re.sub(r"[^a-z']", "", word)
        if clean not in KEYWORD_SFX:
            continue

        sfx_file, volume = KEYWORD_SFX[clean]
        sfx_path = os.path.join(SFX_DIR, sfx_file)

        if not os.path.exists(sfx_path):
            continue

        # Proportional timestamp — slightly early feels better than late
        ts = (i / total_words) * audio_duration
        ts = max(0.5, ts - 0.3)  # tiny lead so SFX lands on the word

        if ts - last_event_time < MIN_GAP_SECONDS:
            continue

        events.append((ts, sfx_path, volume))
        last_event_time = ts

        if len(events) >= MAX_SFX_PER_STORY:
            break

    return events


def mix_sfx(voice_path: str, events: list, out_path: str) -> bool:
    """Mix SFX into voice audio at specified timestamps using FFmpeg."""
    if not events:
        # Nothing to mix — just copy
        import shutil
        shutil.copy(voice_path, out_path)
        return True

    # Build FFmpeg inputs
    cmd = ["ffmpeg", "-y", "-i", voice_path]
    for _, sfx_path, _ in events:
        cmd += ["-i", sfx_path]

    # Build filter_complex
    filters = ["[0:a]volume=1.0[voice]"]
    mix_labels = ["[voice]"]

    for idx, (ts, _, vol) in enumerate(events):
        delay_ms = int(ts * 1000)
        label = f"[sfx{idx}]"
        filters.append(
            f"[{idx+1}:a]adelay={delay_ms}|{delay_ms},"
            f"volume={vol:.2f}{label}"
        )
        mix_labels.append(label)

    n = len(mix_labels)
    filters.append(
        f"{''.join(mix_labels)}amix=inputs={n}:duration=first:normalize=0[out]"
    )

    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[out]",
        "-c:a", "pcm_s16le",
        "-ar", "44100",
        out_path,
    ]

    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"   ❌ FFmpeg mix failed: {r.stderr[-300:]}")
        return False
    return True


def process_manifest(manifest_path: str) -> str:
    with open(manifest_path) as f:
        stories = json.load(f)

    updated = []
    for i, story in enumerate(stories, 1):
        title = story.get("title", "")[:60]
        print(f"\n── Story {i}/{len(stories)}: {title}...")

        voice_path   = story.get("audio_path", "")
        script_path  = story.get("script_path", "")
        audio_dur    = story.get("audio_duration", 0)

        if not os.path.exists(voice_path):
            print(f"   ⚠️  Audio not found: {voice_path}")
            updated.append(story)
            continue

        # Load the TTS script
        script_text = ""
        if os.path.exists(script_path):
            with open(script_path) as f:
                script_text = f.read()
        else:
            script_text = story.get("title", "") + " " + story.get("text", "")

        # Find keyword hits
        events = find_sfx_events(script_text, audio_dur)

        if not events:
            print(f"   ℹ️  No keyword matches — audio unchanged")
            updated.append({**story, "sfx_audio_path": voice_path})
            continue

        print(f"   🔊 {len(events)} SFX event(s):")
        for ts, sfx_path, vol in events:
            print(f"      {ts:.1f}s → {os.path.basename(sfx_path)} (vol {vol:.0%})")

        # Mix SFX into audio
        sfx_out = voice_path.replace(".wav", "_sfx.wav")
        if mix_sfx(voice_path, events, sfx_out):
            print(f"   ✅ Mixed: {os.path.basename(sfx_out)}")
            updated.append({**story, "sfx_audio_path": sfx_out})
        else:
            print(f"   ⚠️  Mix failed — using original audio")
            updated.append({**story, "sfx_audio_path": voice_path})

    # Save updated manifest
    out_manifest = manifest_path.replace("_with_audio.json", "_with_sfx.json")
    with open(out_manifest, "w") as f:
        json.dump(updated, f, indent=2)

    print(f"\n✅ SFX manifest: {out_manifest}")
    return out_manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", help="stories_with_audio.json from step 2")
    args = parser.parse_args()

    if not os.path.exists(args.manifest):
        print(f"❌ Not found: {args.manifest}")
        sys.exit(1)

    out = process_manifest(args.manifest)
    print(f"\nNext step:")
    print(f'   python3 3_assemble_longform.py "{out}" --background gameplay.mp4')


if __name__ == "__main__":
    main()
