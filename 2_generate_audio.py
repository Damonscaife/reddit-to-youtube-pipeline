#!/usr/bin/env python3
"""
REDDIT SHORTS — Step 2: Generate AI Voiceover
Converts Reddit story text to natural-sounding speech using edge-tts (free).

Usage: python3 2_generate_audio.py "stories/stories_20240101.json"
"""

import argparse
import asyncio
import json
import os
import random
import subprocess
import sys


# Best voices for storytelling content
VOICES = {
    "male_us":    "en-US-GuyNeural",        # Natural US male
    "female_us":  "en-US-JennyNeural",      # Natural US female
    "male_uk":    "en-GB-RyanNeural",       # British male — popular on YouTube
    "female_uk":  "en-GB-SoniaNeural",      # British female
    "male_au":    "en-AU-WilliamNeural",    # Australian male
}

DEFAULT_VOICE = "en-US-GuyNeural"
DEFAULT_RATE  = "+15%"   # slightly faster = more engaging for Shorts
DEFAULT_PITCH = "+0Hz"


AITA_HOOKS = [
    "This just went viral on Reddit. {title}",
    "Reddit is losing it over this one. {title}",
    "The comments on this post went crazy. {title}",
    "Everyone has an opinion on this. {title}",
    "This story has people divided. {title}",
    "You need to hear this one. {title}",
    "Someone actually posted this on Reddit. {title}",
    "The internet can't agree on this. {title}",
]

TIFU_HOOKS = [
    "This guy just posted this on Reddit. {title}",
    "Someone actually did this. {title}",
    "This is the most embarrassing thing on Reddit today. {title}",
    "I can't believe this actually happened. {title}",
    "This person is having a rough day. {title}",
]

REVENGE_HOOKS = [
    "The most satisfying story on Reddit right now. {title}",
    "This revenge is absolutely legendary. {title}",
    "They had it coming. {title}",
    "Justice was served, and it was beautiful. {title}",
    "This is the most satisfying thing you'll hear today. {title}",
]

ENTITLED_HOOKS = [
    "You won't believe this parent. {title}",
    "The entitlement in this story is unreal. {title}",
    "Some people have no shame. {title}",
    "This actually happened to someone. {title}",
]

DEFAULT_HOOKS = [
    "You need to hear this Reddit story. {title}",
    "This went viral for a reason. {title}",
    "Reddit found something wild. {title}",
    "Someone posted this and the internet exploded. {title}",
    "This story has people talking. {title}",
    "I found this on Reddit and had to share it. {title}",
]

CTAS = {
    "AmItheAsshole": [
        "Comment your verdict below. Follow for more.",
        "NTA or YTA? Drop it below. Follow for more.",
        "What would you have done? Comment below. Follow for more.",
    ],
    "tifu": [
        "Drop a laugh if this happened to you. Follow for more.",
        "Comment if you've ever done something this bad. Follow for more.",
    ],
    "revenge": [
        "Drop a fire if that was satisfying. Follow for more.",
        "Was that the right move? Comment below. Follow for more.",
    ],
    "default": [
        "Follow for the best Reddit stories daily.",
        "Comment your reaction below. Follow for more.",
        "Tag someone who needs to hear this. Follow for more.",
    ],
}

# Track used hooks per session to avoid repeats within a batch
_used_hooks: set = set()


def build_script(story: dict) -> str:
    """Build the full TTS script: hook + story + CTA."""
    title = story["title"]
    text  = story["text"]
    sub   = story["subreddit"]

    # Pick hook pool based on subreddit
    if sub == "AmItheAsshole":
        hook_pool = AITA_HOOKS
        cta_pool  = CTAS["AmItheAsshole"]
    elif sub == "tifu":
        hook_pool = TIFU_HOOKS
        cta_pool  = CTAS["tifu"]
    elif sub in ("ProRevenge", "pettyrevenge", "MaliciousCompliance", "NuclearRevenge"):
        hook_pool = REVENGE_HOOKS
        cta_pool  = CTAS["revenge"]
    elif sub == "entitledparents":
        hook_pool = ENTITLED_HOOKS
        cta_pool  = CTAS["default"]
    else:
        hook_pool = DEFAULT_HOOKS
        cta_pool  = CTAS["default"]

    # Pick a hook that hasn't been used yet this batch
    unused = [h for h in hook_pool if h not in _used_hooks]
    if not unused:
        unused = hook_pool  # reset if all used
    hook_template = random.choice(unused)
    _used_hooks.add(hook_template)

    hook = hook_template.format(title=title)
    cta  = random.choice(cta_pool)

    return f"{hook}\n\n{text}\n\n{cta}"


async def generate_audio_async(script: str, output_path: str, voice: str, rate: str, pitch: str):
    """Generate audio using edge-tts."""
    import edge_tts
    communicate = edge_tts.Communicate(script, voice, rate=rate, pitch=pitch)
    await communicate.save(output_path)


def generate_audio(script: str, output_path: str, voice: str = DEFAULT_VOICE,
                   rate: str = DEFAULT_RATE, pitch: str = DEFAULT_PITCH) -> bool:
    """Generate TTS audio for a script."""
    try:
        import edge_tts
    except ImportError:
        print("❌ edge-tts not installed. Run: pip3 install edge-tts")
        return False

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    # edge-tts outputs .mp3, convert to .wav for easier processing
    mp3_path = output_path.replace(".wav", ".mp3")

    print(f"🎙️  Generating voice: {voice}...")
    asyncio.run(generate_audio_async(script, mp3_path, voice, rate, pitch))

    # Convert to wav using ffmpeg
    result = subprocess.run(
        ["ffmpeg", "-y", "-i", mp3_path, output_path],
        capture_output=True
    )
    if os.path.exists(mp3_path):
        os.remove(mp3_path)

    if result.returncode != 0 or not os.path.exists(output_path):
        print("❌ Audio conversion failed")
        return False

    # Get duration
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", output_path],
        capture_output=True, text=True
    )
    duration = float(probe.stdout.strip() or "0")
    print(f"✅ Audio: {output_path} ({duration:.1f}s)")
    return True


def get_audio_duration(path: str) -> float:
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True
    )
    return float(probe.stdout.strip() or "0")


def process_stories(stories_path: str, voice: str = DEFAULT_VOICE,
                    rate: str = DEFAULT_RATE) -> list[dict]:
    """Generate audio for all stories in a JSON file."""
    with open(stories_path) as f:
        stories = json.load(f)

    output_dir = "audio"
    os.makedirs(output_dir, exist_ok=True)
    results = []

    for i, story in enumerate(stories, 1):
        print(f"\n── Story {i}/{len(stories)}: {story['title'][:60]}...")

        script = build_script(story)
        audio_path = os.path.join(output_dir, f"{story['id']}.wav")
        script_path = os.path.join(output_dir, f"{story['id']}_script.txt")

        # Save script for reference
        with open(script_path, "w") as f:
            f.write(script)

        if generate_audio(script, audio_path, voice, rate):
            duration = get_audio_duration(audio_path)
            results.append({
                **story,
                "audio_path": os.path.abspath(audio_path),
                "script_path": os.path.abspath(script_path),
                "audio_duration": duration,
            })

    # Save updated manifest
    manifest_path = stories_path.replace(".json", "_with_audio.json")
    with open(manifest_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n✅ Generated {len(results)} audio files")
    print(f"📄 Manifest: {manifest_path}")
    print(f"\nNext step:")
    print(f"   python3 3_assemble.py \"{manifest_path}\" --background your_gameplay.mp4")
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stories", help="Path to stories JSON file from step 1")
    parser.add_argument("--voice", default=DEFAULT_VOICE,
                        help=f"Voice to use. Options: {', '.join(VOICES.keys())}")
    parser.add_argument("--rate", default=DEFAULT_RATE,
                        help="Speaking rate e.g. +15%% or -10%%")
    parser.add_argument("--list-voices", action="store_true",
                        help="Show available voices")
    args = parser.parse_args()

    if args.list_voices:
        print("\nAvailable voices:")
        for name, voice_id in VOICES.items():
            print(f"  {name:15} → {voice_id}")
        return

    # Resolve voice alias
    voice = VOICES.get(args.voice, args.voice)

    if not os.path.exists(args.stories):
        print(f"❌ File not found: {args.stories}")
        sys.exit(1)

    process_stories(args.stories, voice, args.rate)


if __name__ == "__main__":
    main()
