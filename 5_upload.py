#!/usr/bin/env python3
"""
REDDIT SHORTS — Step 5: Upload to YouTube
Uploads all Shorts in the shorts/ folder using metadata from the JSON files.

Usage:
  python3 5_upload.py                      # upload all new shorts
  python3 5_upload.py --dir shorts/        # specify folder
  python3 5_upload.py --dry-run            # preview without uploading
"""

import argparse
import glob
import json
import os
import sys
import time

SECRETS_FILE  = "client_secrets.json"
UPLOADED_FILE = "uploaded.json"
SCOPES        = ["https://www.googleapis.com/auth/youtube.upload"]


def get_youtube_client():
    """Authenticate and return a YouTube API client."""
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
    except ImportError:
        print("❌ Missing packages. Run:")
        print("   pip3 install google-auth-oauthlib google-api-python-client")
        sys.exit(1)

    if not os.path.exists(SECRETS_FILE):
        print(f"❌ {SECRETS_FILE} not found.")
        print("   Download it from Google Cloud Console → APIs & Services → Credentials")
        sys.exit(1)

    token_file = "token.json"
    creds = None

    # Load saved token if it exists
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)

    # If no valid token, do the OAuth flow (opens browser once)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(SECRETS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_file, "w") as f:
            f.write(creds.to_json())
        print("✅ Authenticated — token saved for future runs\n")

    return build("youtube", "v3", credentials=creds)


def load_uploaded() -> set:
    if os.path.exists(UPLOADED_FILE):
        with open(UPLOADED_FILE) as f:
            return set(json.load(f))
    return set()


def save_uploaded(uploaded: set):
    with open(UPLOADED_FILE, "w") as f:
        json.dump(list(uploaded), f, indent=2)


def upload_video(youtube, video_path: str, metadata: dict) -> str | None:
    """Upload a single video. Returns YouTube video ID on success."""
    from googleapiclient.http import MediaFileUpload

    title       = metadata.get("title", "Reddit Story #shorts")
    description = metadata.get("description", "")
    tags        = metadata.get("tags", ["reddit", "shorts"])

    print(f"📤 Uploading: {os.path.basename(video_path)}")
    print(f"   Title: {title}")

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": "22",   # People & Blogs
        },
        "status": {
            "privacyStatus": "private",  # uploads as draft — publish manually in YouTube Studio
            "selfDeclaredMadeForKids": False,
        }
    }

    media = MediaFileUpload(
        video_path,
        mimetype="video/mp4",
        resumable=True,
        chunksize=1024 * 1024 * 5  # 5MB chunks
    )

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            pct = int(status.progress() * 100)
            print(f"   Progress: {pct}%", end="\r")

    video_id = response.get("id", "")
    print(f"   ✅ Live: https://youtube.com/shorts/{video_id}        ")
    return video_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default="shorts", help="Folder containing .mp4 files")
    parser.add_argument("--dry-run", action="store_true", help="Preview without uploading")
    args = parser.parse_args()

    # Find all mp4s that have matching metadata json
    mp4s = sorted(
        glob.glob(os.path.join(args.dir, "*_short.mp4")) +
        glob.glob(os.path.join(args.dir, "*_longform.mp4"))
    )
    if not mp4s:
        print(f"No uploadable .mp4 files found in {args.dir}/")
        sys.exit(1)

    uploaded = load_uploaded()
    to_upload = []

    for mp4 in mp4s:
        json_path = mp4.replace(".mp4", "_metadata.json")
        if mp4 in uploaded:
            print(f"⏭️  Already uploaded: {os.path.basename(mp4)}")
            continue
        if not os.path.exists(json_path):
            print(f"⚠️  No metadata found for {os.path.basename(mp4)} — run 4_metadata.py first")
            continue
        to_upload.append((mp4, json_path))

    if not to_upload:
        print("\nNothing new to upload.")
        return

    print(f"\n{len(to_upload)} video(s) ready to upload\n")

    if args.dry_run:
        for mp4, jp in to_upload:
            with open(jp) as f:
                meta = json.load(f)
            print(f"[DRY RUN] {os.path.basename(mp4)}")
            print(f"  Title: {meta['title']}\n")
        return

    youtube = get_youtube_client()

    for mp4, json_path in to_upload:
        with open(json_path) as f:
            metadata = json.load(f)

        try:
            video_id = upload_video(youtube, mp4, metadata)
            if video_id:
                uploaded.add(mp4)
                save_uploaded(uploaded)
                time.sleep(2)  # brief pause between uploads
        except Exception as e:
            print(f"❌ Upload failed: {e}")
            continue

    print(f"\n🎉 Done! {len(uploaded)} total videos on your channel.")


if __name__ == "__main__":
    main()
