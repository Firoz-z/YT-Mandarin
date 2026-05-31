"""Main pipeline — fetches today's Mandarin word, builds video, uploads it."""
import os
import sys
import random
from datetime import date, datetime, timezone

from word_fetcher import fetch_word_data
from video_builder import create_short
from image_fetcher import fetch_word_images
from llm import enrich_word_data
from uploader import upload_short_only
from config import TEMP_DIR, OUTPUT_DIR

VIDEOS_PER_DAY = 4

# Channel launch — the day-counter for the HSK schedule starts here.
# Bump this if you re-launch or want to reset the curriculum.
LAUNCH_DATE = date(2026, 5, 12)

# Difficulty curriculum: (days_since_launch_threshold, allowed_HSK_levels).
# The first entry whose threshold the current day has reached defines the
# active pool. Levels are cumulative on purpose — easier words keep
# circulating so the audience gets review alongside new vocabulary.
HSK_SCHEDULE = [
    (0,   {"1"}),
    (50,  {"1", "2"}),
    (100, {"1", "2", "3"}),
    (150, {"1", "2", "3", "4"}),
    (200, {"1", "2", "3", "4", "5"}),
    (250, {"1", "2", "3", "4", "5", "6"}),
]

UPLOAD_LOG = "uploads.md"
UPLOAD_LOG_HEADER = (
    "# Upload History\n\n"
    "Every published Short, in chronological order. Appended automatically\n"
    "by the pipeline after each successful upload.\n\n"
    "| Date | Slot | Hanzi | Pinyin | Plain | HSK | Meaning | Video |\n"
    "|------|------|-------|--------|-------|-----|---------|-------|\n"
)


def _log_upload(word_data: dict, video_id: str, slot: int) -> None:
    """Append a row to uploads.md so we have a permanent history of what
    was published when. The GitHub Actions workflow commits this file
    back to the repo after the pipeline succeeds."""
    path = os.path.join(os.path.dirname(__file__), UPLOAD_LOG)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(UPLOAD_LOG_HEADER)
    today  = date.today().isoformat()
    hanzi  = word_data.get("hanzi", "")
    pinyin = word_data.get("pinyin", "") or "—"
    plain  = word_data.get("pinyin_plain", "") or "—"
    hsk    = word_data.get("hsk_level", "") or "—"
    defn   = (word_data.get("definition", "") or "")
    defn   = defn.replace("|", "\\|")
    url    = f"https://youtube.com/shorts/{video_id}"
    row = (f"| {today} | {slot} | {hanzi} | {pinyin} | {plain} | "
           f"{hsk} | {defn} | [link]({url}) |\n")
    with open(path, "a", encoding="utf-8") as f:
        f.write(row)
    print(f"  history → {UPLOAD_LOG}")


def _already_uploaded() -> set:
    """Return the set of hanzi headwords already published, parsed from
    uploads.md. Used to skip duplicates when two runs happen in the same
    slot window (manual workflow_dispatch + the scheduled cron, or a
    retried run, etc.)."""
    path = os.path.join(os.path.dirname(__file__), UPLOAD_LOG)
    if not os.path.exists(path):
        return set()
    used = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 5:
                continue
            date_cell  = parts[1]
            hanzi_cell = parts[3]
            if not (len(date_cell) >= 4 and date_cell[:4].isdigit()):
                continue   # skip header / separator rows
            if hanzi_cell:
                used.add(hanzi_cell)
    return used


def _load_words() -> list[str]:
    """Read words.txt, skip blanks and comments, and parse optional
    HSK level markers of the form `[HSK 1]` on their own line. The
    most recent marker applies to every word below it until the next
    marker."""
    from word_fetcher import HSK_LEVELS
    words: list[str] = []
    current_level = ""
    with open("words.txt", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            # HSK marker lines look like:  [HSK 1]  or  [HSK 2]
            if line.startswith("[HSK") and line.endswith("]"):
                current_level = line[4:-1].strip()
                continue
            words.append(line)
            if current_level:
                HSK_LEVELS[line] = current_level
    return words


def _active_levels(today: date) -> set[str]:
    """HSK levels allowed in the pool today, per HSK_SCHEDULE."""
    days = (today - LAUNCH_DATE).days
    active = HSK_SCHEDULE[0][1]
    for threshold, levels in HSK_SCHEDULE:
        if days >= threshold:
            active = levels
    return active


def _get_word(slot: int) -> str:
    """Pick a Mandarin word for this slot.

    The base position is deterministic from date + slot, but we then
    walk forward in the shuffled list past any word that's already
    appeared in uploads.md. That guarantees no repeat even when a
    manual run collides with the cron, or when VIDEOS_PER_DAY shifts
    the position formula mid-cycle.
    """
    from word_fetcher import HSK_LEVELS

    all_words = _load_words()
    levels    = _active_levels(date.today())
    words     = [w for w in all_words if HSK_LEVELS.get(w, "") in levels]
    if not words:
        # Safety net: schedule misconfigured or no tagged words match.
        # Fall back to the full list so the pipeline never starves.
        words = all_words
    print(f"  [pool] active HSK levels: {sorted(levels)} "
          f"({len(words)} of {len(all_words)} words)")

    used  = _already_uploaded()

    days        = (date.today() - date(2024, 1, 1)).days
    global_slot = days * VIDEOS_PER_DAY + slot
    cycle       = global_slot // len(words)
    position    = global_slot % len(words)

    for offset in range(len(words) * 4):
        c = cycle + (position + offset) // len(words)
        i = (position + offset) % len(words)
        rng = random.Random(c)
        shuffled = words[:]
        rng.shuffle(shuffled)
        candidate = shuffled[i]
        if candidate not in used:
            return candidate

    rng = random.Random(cycle)
    shuffled = words[:]
    rng.shuffle(shuffled)
    return shuffled[position]


def run(slot: int = 0) -> None:
    os.makedirs(TEMP_DIR,   exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    word = _get_word(slot)
    print(f"\n[slot {slot}] word: {word}")

    # 1 — fetch from CC-CEDICT (hanzi, pinyin, definition)
    word_data = fetch_word_data(word)
    if not word_data:
        print(f"  skipping — no CC-CEDICT data for '{word}'")
        return

    # 2 — enrich with Groq (example sentence in ZH+pinyin+EN, memory tip)
    word_data = enrich_word_data(word, word_data)

    print(f"  hanzi      : {word_data['hanzi']}")
    print(f"  pinyin     : {word_data['pinyin']}")
    print(f"  plain      : {word_data['pinyin_plain']}")
    print(f"  definition : {word_data['definition']}")

    # 3 — background images via Pexels (English keywords from definition)
    word_images = fetch_word_images(word_data, count=5)
    print(f"  images     : {len(word_images)} fetched")

    today = date.today().isoformat()

    # 3.5 — on-screen badge (HSK level + day-of-journey)
    day_num = (date.today() - LAUNCH_DATE).days + 1
    lvl     = word_data.get("hsk_level", "")
    word_data["badge"] = (f"HSK {lvl} · Day {day_num}" if lvl
                          else f"Day {day_num}")

    # 4 — build Short
    safe_name = word_data["pinyin_plain"].replace(" ", "_") or "word"
    short_path = os.path.join(OUTPUT_DIR, f"{safe_name}_{today}_s{slot}_short.mp4")
    create_short(word_data, short_path, word_images=word_images)

    # 5 — upload
    short_id = upload_short_only(short_path, word_data)
    print(f"  short  → https://youtube.com/shorts/{short_id}")

    # 6 — append to upload history (committed back by the workflow)
    _log_upload(word_data, short_id, slot)


def _slot_from_hour() -> int:
    """Map current UTC hour to a slot (0-3) matching the cron schedule.

    Cron fires at 08:00, 14:00, 19:00, 23:00 UTC.
    """
    hour = datetime.now(timezone.utc).hour
    if hour < 12:   return 0   # 8 AM UTC run
    elif hour < 17: return 1   # 2 PM UTC run
    elif hour < 22: return 2   # 7 PM UTC run
    else:           return 3   # 11 PM UTC run


if __name__ == "__main__":
    slot = int(sys.argv[1]) if len(sys.argv) > 1 else _slot_from_hour()
    run(slot)
