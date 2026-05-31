"""
Create one YouTube playlist per HSK level (1-6) on the Mandarin channel.

Run ONCE after you've set the three YOUTUBE_* env vars (or run setup_oauth.py
first to generate them). It will:
  1. List playlists already on the channel and skip levels whose playlist
     title already exists — safe to re-run if interrupted.
  2. Create any missing HSK-level playlists as PUBLIC.
  3. Print a YT_PLAYLISTS dict to paste into config.py.

Requires the youtube.force-ssl scope. If your refresh token was issued
with only youtube.upload, re-run setup_oauth.py first.
"""
import os
import sys

from uploader import _get_client
from config import YT_PLAYLISTS

LEVELS = ("1", "2", "3", "4", "5", "6")

TITLE_TMPL = "HSK {lvl} — Mandarin Word of the Day"
DESC_TMPL  = (
    "Daily one-minute Shorts teaching HSK {lvl} Mandarin vocabulary — "
    "hanzi, pinyin with tone contours, definition, example sentence, "
    "and a memory tip. New word every day."
)


def _existing_playlists(yt) -> dict:
    """Return {title: playlist_id} for all playlists on the channel."""
    out  = {}
    page = None
    while True:
        resp = yt.playlists().list(
            part="snippet", mine=True, maxResults=50, pageToken=page,
        ).execute()
        for item in resp.get("items", []):
            out[item["snippet"]["title"]] = item["id"]
        page = resp.get("nextPageToken")
        if not page:
            break
    return out


def main():
    yt = _get_client()
    existing = _existing_playlists(yt)
    print(f"Found {len(existing)} existing playlist(s) on the channel.\n")

    result = {}
    for lvl in LEVELS:
        title = TITLE_TMPL.format(lvl=lvl)
        if YT_PLAYLISTS.get(lvl):
            print(f"HSK {lvl}: already in config ({YT_PLAYLISTS[lvl]})")
            result[lvl] = YT_PLAYLISTS[lvl]
            continue
        if title in existing:
            pid = existing[title]
            print(f"HSK {lvl}: found existing playlist {pid}")
            result[lvl] = pid
            continue
        resp = yt.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title":       title,
                    "description": DESC_TMPL.format(lvl=lvl),
                    "tags":        ["mandarin", "chinese", "hsk", f"hsk{lvl}"],
                    "defaultLanguage": "en",
                },
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        pid = resp["id"]
        print(f"HSK {lvl}: created {pid}")
        result[lvl] = pid

    print("\nPaste into config.py:\n")
    print("YT_PLAYLISTS = {")
    for lvl in LEVELS:
        print(f'    "{lvl}": "{result[lvl]}",')
    print("}")


if __name__ == "__main__":
    main()
