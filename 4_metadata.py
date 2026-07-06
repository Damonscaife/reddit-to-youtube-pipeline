#!/usr/bin/env python3
"""
REDDIT SHORTS — Step 4: Generate Titles, Descriptions & Tags

Usage: python3 4_metadata.py "shorts/abc123_short.mp4"
       python3 4_metadata.py --batch-dir shorts/
"""

import argparse
import json
import os
import random
import re
from pathlib import Path
from datetime import datetime


def extract_topic(title: str) -> str:
    """Strip AITA/TIFU prefixes and return the punchy core of the story title."""
    prefixes = [
        r'^AITAH?\s+for\s+',
        r'^AITAH?\s+if\s+',
        r'^AITAH?\s+that\s+',
        r'^AITAH?\s*[:\-]\s*',
        r'^AITAH?\s+',
        r'^WIBTA\s+if\s+',
        r'^WIBTA\s+for\s+',
        r'^Am\s+I\s+the\s+[Aa]sshole\s+for\s+',
        r'^tifu\s+by\s+',
        r'^tifu\s*[:\-]\s*',
        r'^tifu\s+',
    ]
    cleaned = title.strip()
    for pat in prefixes:
        cleaned = re.sub(pat, '', cleaned, flags=re.IGNORECASE).strip()
    # Capitalize first word
    return cleaned[:1].upper() + cleaned[1:] if cleaned else title


def detect_pronoun(text: str) -> str:
    """Detect poster's gender from text like 'I (M20)' or 'I (F23)'."""
    m = re.search(r'\bI\s*\(\s*([MF])\s*\d', text, re.IGNORECASE)
    if m:
        return "He" if m.group(1).upper() == "M" else "She"
    return "They"


VIRAL_WRAPPERS = [
    ("{topic}... NTA or YTA? 👇 #aita", "aita"),
    ("Reddit Can't Decide: {topic} 👀 #aita", "aita"),
    ("{pronoun} Was {topic_lower}... Was That Wrong? 😤 #reddit", "reddit"),
    ("The Internet Is DIVIDED: {topic} 👀 #reddit", "reddit"),
    ("Would YOU Have Done This? {topic} 🤔 #aita", "aita"),
    ("{topic}... Drop Your Verdict 👇 #aita", "aita"),
    ("Story Time: {topic} 😳 #reddit #shorts", "reddit"),
    ("{pronoun} Really Did This... {topic} 💀 #reddit", "reddit"),
    ("This Actually Happened: {topic} 😤 #reddit", "reddit"),
    ("The Audacity 😳 {topic} #aita #reddit", "aita"),
]

TIFU_WRAPPERS = [
    ("The Most Embarrassing Thing Happened 😭 {topic} #tifu", "tifu"),
    ("I Would Have Moved Countries 💀 {topic} #tifu", "tifu"),
    ("{topic}... How Do You Even Recover? 😭 #tifu", "tifu"),
    ("This Is So Embarrassing 😂 {topic} #reddit #tifu", "tifu"),
]

REVENGE_WRAPPERS = [
    ("Justice Was Served 😤 {topic} #reddit", "reddit"),
    ("The Most Satisfying Revenge 🔥 {topic}", "reddit"),
    ("They Had It Coming 👀 {topic} #reddit", "reddit"),
    ("Don't Mess With This Person 😤 {topic} #reddit", "reddit"),
]


def to_third_person(topic: str, pronoun: str) -> str:
    """Convert first-person 'my/I/me' to third-person possessives for viral title copy."""
    poss = {"He": "his", "She": "her", "They": "their"}
    obj  = {"He": "him", "She": "her", "They": "them"}
    p    = poss.get(pronoun, "their")
    o    = obj.get(pronoun, "them")
    t = re.sub(r'\bmy\b',  p,   topic, flags=re.IGNORECASE)
    t = re.sub(r'\bme\b',  o,   t,     flags=re.IGNORECASE)
    t = re.sub(r'\bI\b',   pronoun, t, flags=re.IGNORECASE)
    return t


def make_title(story: dict) -> str:
    """Generate a viral, story-specific title."""
    raw_title = story.get("title", "")
    text      = story.get("text", "")
    sub       = story.get("subreddit", "").lower()

    topic   = extract_topic(raw_title)
    pronoun = detect_pronoun(text)

    # Cap topic length so title doesn't get too long
    if len(topic) > 60:
        topic = topic[:57].rsplit(" ", 1)[0] + "..."

    # Third-person version for pronoun-based wrappers
    topic3  = to_third_person(topic, pronoun)
    topic3l = topic3[:1].lower() + topic3[1:] if topic3 else topic3

    # Plain lowercase version for non-pronoun wrappers
    topic_lower = topic[:1].lower() + topic[1:] if topic else topic

    if sub == "tifu":
        wrappers = TIFU_WRAPPERS
    elif sub in ("prorevenge", "pettyrevenge", "maliciouscompliance"):
        wrappers = REVENGE_WRAPPERS
    else:
        wrappers = VIRAL_WRAPPERS

    template, _ = random.choice(wrappers)
    # Pronoun wrappers use 3rd-person topic; others use plain topic
    return template.format(
        topic=topic3,
        topic_lower=topic3l,
        pronoun=pronoun,
    )

DESCRIPTION_TEMPLATE = """{hype_line}

📲 Follow for the best Reddit stories daily → @{channel}
👇 {cta}

#Shorts #Reddit #{subreddit} #RedditStories #Storytime #Viral"""

HYPE_LINES = [
    "The most viral Reddit story today.",
    "Reddit found something wild again.",
    "This story has the internet talking.",
    "You won't believe this actually happened.",
    "Real story from Reddit. Reactions in the comments.",
]

CTAS = [
    "NTA or YTA? Drop it below 👇",
    "What would YOU have done? Comment below",
    "Tag someone who needs to hear this",
    "Drop a 🔥 if that was satisfying",
    "Comment your reaction 👇",
    "Was this the right move? Comment below",
]


# Keyword → hashtags mapping. Checks story title + body text.
KEYWORD_TAGS = {
    # Relationships
    "girlfriend":   ["relationship", "dating", "couple"],
    "boyfriend":    ["relationship", "dating", "couple"],
    "husband":      ["marriage", "married", "relationship"],
    "wife":         ["marriage", "married", "relationship"],
    "partner":      ["relationship", "couple"],
    "ex":           ["breakup", "relationship", "dating"],
    "divorce":      ["divorce", "marriage", "relationship"],
    "cheating":     ["cheating", "relationship", "betrayal"],
    # Family
    "mom":          ["family", "parents", "momlife"],
    "dad":          ["family", "parents", "fatherhood"],
    "sister":       ["family", "siblings"],
    "brother":      ["family", "siblings"],
    "in-law":       ["inlaws", "family", "marriage"],
    "inlaw":        ["inlaws", "family", "marriage"],
    "wedding":      ["wedding", "bride", "marriage"],
    "baby":         ["parenting", "baby", "family"],
    "pregnant":     ["pregnancy", "parenting", "family"],
    "nephew":       ["family", "kids"],
    "niece":        ["family", "kids"],
    # Money
    "money":        ["money", "finance", "personalfinance"],
    "savings":      ["money", "savings", "finance"],
    "rent":         ["rent", "housing", "money"],
    "job":          ["work", "career", "job"],
    "boss":         ["work", "workplace", "career"],
    "coworker":     ["work", "workplace", "coworkers"],
    "fired":        ["work", "career", "fired"],
    # Social
    "friend":       ["friendship", "friends", "social"],
    "neighbor":     ["neighbors", "community"],
    "roommate":     ["roommates", "living"],
    "concert":      ["music", "concert", "events"],
    "party":        ["party", "social", "events"],
    "school":       ["school", "education", "students"],
    # Emotional
    "revenge":      ["revenge", "pettyrevenge", "justice"],
    "apologize":    ["drama", "apology", "conflict"],
    "fight":        ["drama", "conflict", "argument"],
    "toxic":        ["toxicrelationship", "drama", "mentalhealth"],
}

BASE_TAGS = ["reddit", "shorts", "redditstories", "storytime", "viral",
             "reddit shorts", "reddit story", "aita"]


def story_hashtags(story: dict) -> list:
    """Generate relevant hashtags by scanning the story title + text."""
    combined = (story.get("title", "") + " " + story.get("text", "")).lower()
    sub = story.get("subreddit", "").lower()

    found = set(BASE_TAGS)
    if sub:
        found.add(sub)

    for keyword, tags in KEYWORD_TAGS.items():
        if keyword in combined:
            found.update(tags)

    # Keep it to 15 tags max (YouTube limit is 500 chars total)
    tag_list = list(found)
    random.shuffle(tag_list)
    return tag_list[:15]


def generate_metadata(story: dict, channel: str = "YourChannel") -> dict:
    sub = story.get("subreddit", "")
    title = make_title(story)
    hype = random.choice(HYPE_LINES)
    cta = random.choice(CTAS)

    # Build hashtag string from story-specific tags for description footer
    story_tags = story_hashtags(story)
    hashtag_str = " ".join(f"#{t.replace(' ', '')}" for t in story_tags[:8])

    description = f"""{hype}

📲 Follow for the best Reddit stories daily → @{channel}
👇 {cta}

{hashtag_str}"""

    return {
        "title": title,
        "description": description,
        "tags": story_tags,
        "story_title": story.get("title", ""),
        "subreddit": sub,
        "generated_at": datetime.now().isoformat()
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("clip", nargs="?", help="Path to a short .mp4")
    parser.add_argument("--batch-dir", default="", help="Process all shorts in a folder")
    parser.add_argument("--channel", default="YourChannel", help="Your channel name for description")
    parser.add_argument("--manifest", default="", help="Path to final manifest JSON for richer metadata")
    args = parser.parse_args()

    # Load manifest for story context if available
    story_map = {}
    if args.manifest and os.path.exists(args.manifest):
        with open(args.manifest) as f:
            stories = json.load(f)
        story_map = {s.get("id", ""): s for s in stories}

    if args.batch_dir:
        clips = [os.path.join(args.batch_dir, f)
                 for f in os.listdir(args.batch_dir) if f.endswith(".mp4")]
    elif args.clip:
        clips = [args.clip]
    else:
        print("Usage: python3 4_metadata.py <clip.mp4>  OR  --batch-dir shorts/")
        return

    for clip_path in clips:
        clip_id = Path(clip_path).stem.replace("_short", "")
        story = story_map.get(clip_id, {"subreddit": "default", "title": ""})
        meta = generate_metadata(story, args.channel)

        json_path = clip_path.replace(".mp4", "_metadata.json")
        with open(json_path, "w") as f:
            json.dump({**meta, "clip_path": os.path.abspath(clip_path)}, f, indent=2)

        print(f"\n✅ {Path(clip_path).name}")
        print(f"   Title: {meta['title']}")
        print(f"   Saved: {json_path}")

    print(f"\n🎉 Metadata ready. Upload shorts/ to YouTube with titles from the JSON files.")


if __name__ == "__main__":
    main()
