#!/usr/bin/env python3
"""
REDDIT SHORTS — Step 1: Fetch Viral Stories
Pulls top posts from the best storytelling subreddits.
No API key required — uses Reddit's public JSON endpoints.

Usage: python3 1_fetch_stories.py
       python3 1_fetch_stories.py --subreddit AmItheAsshole --limit 10
"""

import argparse
import html
import json
import os
import random
import re
import sys
import time
import xml.etree.ElementTree as ET
import requests
from datetime import datetime

# Best subreddits for story content
SUBREDDITS = [
    "AmItheAsshole",       # AITA — biggest story format on YouTube
    "tifu",                # Today I F***ed Up — funny/relatable
    "ProRevenge",          # Satisfying revenge stories
    "MaliciousCompliance", # Following rules to spite someone
    "pettyrevenge",        # Smaller but satisfying revenge
    "relationship_advice", # Drama, relatable
    "entitledparents",     # Always viral
    "IDontWorkHereLady",   # Funny mistaken identity stories
    "JUSTNOMIL",           # Nightmare mother-in-law stories — extremely viral
    "ChoosingBeggars",     # Entitled people getting owned
    "NuclearRevenge",      # Most extreme revenge — massive engagement
    "weddingshaming",      # Wedding drama — huge audience
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
}

# Word count limits (150 words/min speaking rate)
# 80–200 words = ~30–80 seconds — short, punchy, easy to digest
MIN_WORDS = 80
MAX_WORDS = 200


def clean_text(text: str) -> str:
    """Clean Reddit post text for TTS."""
    text = re.sub(r'\*\*?(.*?)\*\*?', r'\1', text)       # bold/italic
    text = re.sub(r'~~(.*?)~~', r'\1', text)               # strikethrough
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)  # links
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)  # headers
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'&lt;', '<', text)
    text = re.sub(r'&gt;', '>', text)
    text = re.sub(r'\n{3,}', '\n\n', text)                 # excess newlines
    text = re.sub(r'http\S+', '', text)                    # URLs
    return text.strip()


def word_count(text: str) -> int:
    return len(text.split())


def _session() -> requests.Session:
    """Create a session that looks like a real browser."""
    s = requests.Session()
    s.headers.update(HEADERS)
    # Do a quick visit to reddit.com first so we get cookies
    try:
        s.get("https://www.reddit.com/", timeout=10)
    except Exception:
        pass
    return s


def _parse_posts_json(data: dict, subreddit_name: str, limit: int) -> list:
    """Parse posts from Reddit JSON response."""
    stories = []
    posts = data.get("data", {}).get("children", [])

    for post_wrapper in posts:
        post = post_wrapper.get("data", {})

        if not post.get("is_self"):
            continue

        body = post.get("selftext", "")
        if not body or body in ("[removed]", "[deleted]", ""):
            continue

        text = clean_text(body)
        wc = word_count(text)

        if MIN_WORDS <= wc <= MAX_WORDS:
            stories.append({
                "id": post["id"],
                "subreddit": subreddit_name,
                "title": post.get("title", "")[:120],
                "text": text,
                "word_count": wc,
                "upvotes": post.get("score", 0),
                "url": f"https://reddit.com{post.get('permalink', '')}",
                "fetched_at": datetime.now().isoformat()
            })

        if len(stories) >= limit:
            break

    return stories


def _html_to_text(raw: str) -> str:
    """Strip HTML tags and decode all entities from RSS content fields."""
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', ' ', raw)
    # Decode ALL HTML entities (&#32; &#8217; &amp; etc.) in one pass
    text = html.unescape(text)
    # Collapse whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def _parse_rss_feed(url: str, subreddit_name: str, session: requests.Session) -> list:
    """Parse all matching stories from a single RSS feed URL. Retries once on 429."""
    for attempt in range(2):
        try:
            resp = session.get(url, timeout=15)
            if resp.status_code == 429:
                wait = 20 if attempt == 0 else 0
                if wait:
                    print(f"   Rate limited — waiting {wait}s before retry...")
                    time.sleep(wait)
                    continue
            resp.raise_for_status()
            break
        except Exception as e:
            print(f"   RSS failed ({url}): {e}")
            return []
    else:
        print(f"   RSS failed after retry: {url}")
        return []

    ET.register_namespace('content', 'http://purl.org/rss/1.0/modules/content/')
    try:
        root = ET.fromstring(resp.content)
    except ET.ParseError:
        return []

    ATOM  = "http://www.w3.org/2005/Atom"
    items = root.findall(f"{{{ATOM}}}entry")
    if not items:
        return []

    skip_keywords = ["survey", "notice:", "announcement", "mod post",
                     "moderator", "cornell", "research study", "partnership",
                     "blackout", "discussion thread", "story of the year",
                     "voting", "vote for", "winner!", "nominations",
                     "have you ever", "which forms", "weekly thread",
                     "monthly thread", "meta post", "ama"]

    # YouTube-unfriendly content — skip anything with these in the title
    dark_keywords = [
        # Violence
        "murder", "murdered", "kills", "killed", "rapist", "rape", "raping",
        "molest", "sex offender", "pedophile", "child abuse", "assault",
        "stabbed", "stabbing", "shooting", "shot dead", "suicide",
        "overdose", "trafficking", "terrorist", "bomb", "execution",
        # Sexual content
        "nude", "nudes", "naked", "porn", "pornography",
        "giving head", "sucking", "self-fuck", "fucked", "fucking",
        "hooking up", "one night stand", "sex tape", "masturbat",
        "dick", "cock", "pussy", "boobs", "breasts", "horny",
        "miss d", "miss the d",
    ]

    stories = []
    for item in items:
        title_el = item.find(f"{{{ATOM}}}title")
        link_el  = item.find(f"{{{ATOM}}}link[@rel='alternate']") or item.find(f"{{{ATOM}}}link")
        body_el  = item.find(f"{{{ATOM}}}content")
        if body_el is None:
            body_el = item.find(f"{{{ATOM}}}summary")

        if title_el is None or body_el is None:
            continue

        title = (title_el.text or "").strip()
        link  = (link_el.get("href", "") if link_el is not None else "")

        if any(kw in title.lower() for kw in skip_keywords):
            continue

        if any(kw in title.lower() for kw in dark_keywords):
            continue

        m       = re.search(r'/comments/([a-z0-9]+)/', link)
        post_id = m.group(1) if m else re.sub(r'\W', '', title)[:12]

        raw_body  = body_el.text or ""
        body_text = _html_to_text(raw_body)
        body_text = re.sub(r'submitted by.*', '', body_text, flags=re.IGNORECASE).strip()
        body_text = re.sub(r'\[link\].*',     '', body_text, flags=re.IGNORECASE).strip()
        body_text = re.sub(r'\[comments\].*', '', body_text, flags=re.IGNORECASE).strip()

        text = clean_text(body_text)
        wc   = word_count(text)

        if MIN_WORDS <= wc <= MAX_WORDS:
            stories.append({
                "id":         post_id,
                "subreddit":  subreddit_name,
                "title":      title[:120],
                "text":       text,
                "word_count": wc,
                "upvotes":    0,
                "url":        link,
                "fetched_at": datetime.now().isoformat()
            })

    return stories


def _fetch_via_rss(subreddit_name: str, limit: int, session: requests.Session) -> list:
    """
    Collect ALL matching stories from hot + top/week feeds, then return up to limit.
    Fetching more candidates means deduplication won't exhaust the pool.
    """
    # Only hit the hot feed — 100 posts is plenty, and one request per subreddit
    # avoids rate limiting that comes from doubling up with top/week.
    feed_url = f"https://www.reddit.com/r/{subreddit_name}/hot.rss?limit=100"
    all_stories = _parse_rss_feed(feed_url, subreddit_name, session)

    print(f"   Atom candidates: {len(all_stories)}")
    return all_stories   # caller applies deduplication + limit


def fetch_stories(subreddit_name: str, limit: int = 5) -> list:
    """
    Fetch stories from a subreddit. Returns ALL matching candidates —
    deduplication and limiting happen in main() so used-story filtering
    doesn't silently exhaust a small per-subreddit pool.
    """
    print(f"📡 Fetching from r/{subreddit_name}...")

    session = _session()
    stories = []

    # Try #1: standard JSON endpoint
    for url in [
        f"https://www.reddit.com/r/{subreddit_name}/hot.json?limit=100&raw_json=1",
        f"https://old.reddit.com/r/{subreddit_name}/hot.json?limit=100&raw_json=1",
    ]:
        try:
            resp = session.get(url, timeout=15)
            if resp.status_code == 200:
                stories = _parse_posts_json(resp.json(), subreddit_name, limit * 4)
                if stories:
                    break
        except Exception:
            pass

    # Try #2: RSS (hot + top/week)
    if not stories:
        print(f"   JSON blocked, trying RSS fallback...")
        stories = _fetch_via_rss(subreddit_name, limit, session)

    print(f"✅ {len(stories)} candidates from r/{subreddit_name}\n")
    time.sleep(8)   # pause between subreddits to avoid rate limiting
    return stories


USED_IDS_FILE = "used_story_ids.json"

def load_used_ids() -> set:
    if os.path.exists(USED_IDS_FILE):
        with open(USED_IDS_FILE) as f:
            return set(json.load(f))
    return set()

def save_used_ids(ids: set):
    with open(USED_IDS_FILE, "w") as f:
        json.dump(list(ids), f)

def save_stories(stories: list, output_dir: str = "stories") -> str:
    """Save fetched stories to a JSON file and mark IDs as used."""
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(output_dir, f"stories_{timestamp}.json")
    with open(path, "w") as f:
        json.dump(stories, f, indent=2)
    # Track used IDs so we never repeat a story
    used = load_used_ids()
    used.update(s["id"] for s in stories)
    save_used_ids(used)
    return path


def display_stories(stories: list):
    """Show stories for selection."""
    print("\n" + "═" * 60)
    for i, s in enumerate(stories, 1):
        print(f"\n[{i}] r/{s['subreddit']} | {s['upvotes']:,} upvotes | {s['word_count']} words")
        print(f"    {s['title'][:80]}")
        print(f"    {s['text'][:100]}...")
    print("\n" + "═" * 60)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--subreddit", default="", help="Specific subreddit to fetch from")
    parser.add_argument("--limit", type=int, default=5, help="Stories per subreddit")
    args = parser.parse_args()

    used_ids = load_used_ids()
    all_stories = []

    if args.subreddit:
        targets = [args.subreddit]
    else:
        # Pick 5 random subreddits per run to avoid rate limiting.
        # Rotating across runs keeps content varied.
        targets = random.sample(SUBREDDITS, min(5, len(SUBREDDITS)))
        print(f"🎲 Selected subreddits: {', '.join(targets)}\n")

    for sub in targets:
        stories = fetch_stories(sub, args.limit)
        needed = args.limit - len(all_stories)
        fresh = [s for s in stories if s["id"] not in used_ids][:needed]
        skipped = len([s for s in stories if s["id"] in used_ids])
        if skipped:
            print(f"   ⏭️  Skipped {skipped} already-used story/stories from r/{sub}")
        all_stories.extend(fresh)

        if len(all_stories) >= args.limit:
            print(f"✅ Found {args.limit} stories — stopping early\n")
            break

    if not all_stories:
        print("No stories found.")
        sys.exit(1)

    # Sort by upvotes
    all_stories.sort(key=lambda x: x["upvotes"], reverse=True)

    display_stories(all_stories)

    print(f"\n📋 {len(all_stories)} total stories fetched")
    choice = input("Save all? (y) or enter numbers to keep e.g. 1,3,5: ").strip()

    if choice.lower() == "y":
        selected = all_stories
    else:
        idxs = [int(x.strip()) - 1 for x in choice.split(",") if x.strip().isdigit()]
        selected = [all_stories[i] for i in idxs if 0 <= i < len(all_stories)]

    if not selected:
        print("Nothing saved.")
        return

    path = save_stories(selected)
    print(f"\n✅ Saved {len(selected)} stories to: {path}")
    print(f"\nNext step:")
    print(f"   python3 2_generate_audio.py \"{path}\"")


if __name__ == "__main__":
    main()
