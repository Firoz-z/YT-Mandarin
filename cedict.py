"""
CC-CEDICT loader — downloads the dictionary once on first use, caches in
~/.cache, then keeps a simplified-Hanzi → entry dict in memory.

Entry format:
  trad simp [pinyin_numbered] /def1/def2/.../

Returns:
  {"hanzi": simp, "traditional": trad,
   "pinyin_numbered": "xue2 xi2",
   "definitions": ["to learn", "to study"]}
"""
import io
import os
import zipfile
from pathlib import Path
from typing import Optional

import requests

CEDICT_URL = "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.zip"
CACHE_DIR  = Path.home() / ".cache" / "yt-mandarin"
CACHE_FILE = CACHE_DIR / "cedict_ts.u8"

_index: dict | None = None


def _download() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"  [cedict] downloading CC-CEDICT to {CACHE_FILE}")
    resp = requests.get(CEDICT_URL, timeout=60)
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as z:
        for name in z.namelist():
            if name.endswith(".u8"):
                with z.open(name) as src, open(CACHE_FILE, "wb") as dst:
                    dst.write(src.read())
                return
    raise RuntimeError("cedict_ts.u8 not found in CC-CEDICT zip")


def _parse_line(line: str) -> tuple[str, dict] | None:
    if not line or line.startswith("#"):
        return None
    try:
        head, rest = line.split("[", 1)
        pinyin, defs = rest.split("]", 1)
    except ValueError:
        return None
    parts = head.strip().split()
    if len(parts) < 2:
        return None
    trad, simp = parts[0], parts[1]
    definitions = [d for d in defs.strip().strip("/").split("/") if d]
    if not definitions:
        return None
    return simp, {
        "hanzi":           simp,
        "traditional":     trad,
        "pinyin_numbered": pinyin.strip(),
        "definitions":     definitions,
    }


def _load() -> dict:
    global _index
    if _index is not None:
        return _index
    if not CACHE_FILE.exists():
        _download()
    idx: dict[str, list[dict]] = {}
    with open(CACHE_FILE, encoding="utf-8") as f:
        for line in f:
            parsed = _parse_line(line)
            if parsed is None:
                continue
            simp, entry = parsed
            idx.setdefault(simp, []).append(entry)
    _index = idx
    print(f"  [cedict] loaded {len(idx):,} simplified headwords")
    return idx


_BAD_PREFIXES = (
    "see ", "variant of", "old variant of", "erhua variant of",
    "used in ", "surname ", "(archaic)", "(classical)", "(literary)",
)


def _usability(entry: dict) -> int:
    """Score CC-CEDICT entries so the most useful (most common, most
    learner-friendly) wins. Higher = better."""
    score = 0
    for d in entry["definitions"]:
        low = d.strip().lower()
        if low.startswith("CL:"):
            continue
        if any(low.startswith(p) for p in _BAD_PREFIXES):
            continue
        score += 1
    # Mild tiebreaker: longer pinyin (more syllables) tends to be a more
    # specific, modern, learner-relevant entry.
    score = score * 10 + min(len(entry.get("pinyin_numbered", "")), 50)
    return score


def lookup(word: str) -> Optional[dict]:
    """Return the best CC-CEDICT entry for a simplified-Hanzi word, or
    None. Multi-entry headwords (e.g. 几 = jī "small table" vs jǐ "how
    many") are scored by usability so common modern senses win."""
    idx = _load()
    entries = idx.get(word)
    if not entries:
        return None
    return max(entries, key=_usability)
