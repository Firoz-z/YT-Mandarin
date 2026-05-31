import os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from config import YT_TAGS, YT_CATEGORY_ID, YT_PLAYLISTS

# youtube.force-ssl covers both video upload AND playlist edits. If you
# only granted youtube.upload before, re-run setup_oauth.py and update
# the YOUTUBE_REFRESH_TOKEN secret.
_SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]


def _get_client():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=_SCOPES,
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def _add_to_playlist(yt, video_id: str, playlist_id: str) -> None:
    yt.playlistItems().insert(
        part="snippet",
        body={
            "snippet": {
                "playlistId": playlist_id,
                "resourceId": {
                    "kind":    "youtube#video",
                    "videoId": video_id,
                },
            },
        },
    ).execute()


def _build_description(word_data: dict) -> str:
    hanzi        = word_data["hanzi"]
    pinyin       = word_data.get("pinyin", "")
    pinyin_plain = word_data.get("pinyin_plain", "")
    traditional  = word_data.get("traditional", "")
    pos          = word_data.get("part_of_speech", "")
    defn         = word_data["definition"]
    ex_zh        = word_data.get("example_zh", "")
    ex_pin       = word_data.get("example_pinyin", "")
    ex_en        = word_data.get("example_en", "")
    hsk          = word_data.get("hsk_level", "")

    lines = [f"Learn the Mandarin Chinese word '{hanzi}'!\n",
             f"Word: {hanzi}"]
    if traditional and traditional != hanzi:
        lines.append(f"Traditional: {traditional}")
    if pinyin:
        lines.append(f"Pinyin: {pinyin}")
    if pinyin_plain and pinyin_plain != pinyin:
        lines.append(f"Pinyin (plain): {pinyin_plain}")
    if pos:
        lines.append(f"Part of Speech: {pos}")
    if hsk:
        lines.append(f"HSK Level: {hsk}")
    lines.append(f"Meaning: {defn}")
    if ex_zh:
        lines.append(f"\nExample: {ex_zh}")
    if ex_pin:
        lines.append(f"Pinyin: {ex_pin}")
    if ex_en:
        lines.append(f"Translation: {ex_en}")
    return "\n".join(lines)


def _insert(yt, video_path: str, title: str, description: str, tags: list) -> str:
    request = yt.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title":           title,
                "description":     description,
                "tags":            tags,
                "categoryId":      YT_CATEGORY_ID,
                "defaultLanguage": "en",
            },
            "status": {
                "privacyStatus":           "public",
                "selfDeclaredMadeForKids": False,
            },
        },
        media_body=MediaFileUpload(video_path, mimetype="video/mp4", resumable=True),
    )
    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]


def upload_short_only(short_path: str, word_data: dict) -> str:
    """Upload only the Short. Returns video ID."""
    hanzi        = word_data["hanzi"]
    pinyin_plain = word_data.get("pinyin_plain", "")
    pinyin       = word_data.get("pinyin", "")
    base_tags    = YT_TAGS + [
        hanzi, pinyin_plain,
        f"learn {pinyin_plain}", f"{pinyin_plain} chinese",
    ]
    description = _build_description(word_data)
    yt          = _get_client()

    title_parts = [f"{hanzi}"]
    if pinyin:
        title_parts.append(f"({pinyin})")
    title_parts.append("| Mandarin Word of the Day #shorts")
    title = " ".join(title_parts)

    video_id = _insert(
        yt, short_path,
        title       = title,
        description = description + "\n\n#mandarin #chinese #learnchinese #learnmandarin #hsk #pinyin #shorts",
        tags        = base_tags + ["shorts"],
    )

    # Add to the HSK playlist for this word's level. Empty/missing IDs
    # silently skip; playlist API errors don't fail the upload.
    lvl = word_data.get("hsk_level", "")
    pid = YT_PLAYLISTS.get(lvl, "")
    if pid:
        try:
            _add_to_playlist(yt, video_id, pid)
            print(f"  → added to HSK {lvl} playlist")
        except Exception as e:
            print(f"  playlist add failed ({e}) — video still published")

    return video_id
