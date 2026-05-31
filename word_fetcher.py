"""Fetch Mandarin word data from CC-CEDICT + pinyin via pypinyin.

Output schema is symmetric with the Japanese pipeline:
  hanzi          — simplified Chinese characters (the headword)
  traditional    — traditional form (may equal hanzi)
  pinyin         — tone-mark pinyin (e.g. "xué xí")
  pinyin_plain   — toneless pinyin, used in titles/filenames (e.g. "xuexi")
  part_of_speech — first POS guess from the English gloss
  definition     — joined English glosses
  example_zh / example_pinyin / example_en — filled by llm.py later
  synonyms       — alternative simplified Hanzi words
  hsk_level      — filled from HSK_LEVELS if present, else ""
"""
import pypinyin
from cedict import lookup

# Optional HSK levels — filled in from words.txt blocks at import time.
# Format: {"你好": "1", "学习": "3", ...}
HSK_LEVELS: dict[str, str] = {}


def _to_toned(text: str) -> str:
    """Tone-mark pinyin for hanzi text. Joined with spaces."""
    if not text:
        return ""
    parts = pypinyin.pinyin(text, style=pypinyin.Style.TONE, errors="ignore")
    return " ".join(p[0] for p in parts if p and p[0]).strip()


def _to_plain(text: str) -> str:
    """Toneless pinyin (no marks, no digits) — joined without spaces so
    it's URL/filename-safe and reads like a romanization."""
    if not text:
        return ""
    parts = pypinyin.pinyin(text, style=pypinyin.Style.NORMAL, errors="ignore")
    return "".join(p[0] for p in parts if p and p[0]).strip()


_POS_HINTS = [
    ("(adj.)",   "adjective"),
    ("(v.)",     "verb"),
    ("(n.)",     "noun"),
    ("(adv.)",   "adverb"),
    ("(prep.)",  "preposition"),
    ("(conj.)",  "conjunction"),
    ("(pron.)",  "pronoun"),
    ("(num.)",   "numeral"),
    ("(cl.)",    "classifier"),
    ("(mw.)",    "measure word"),
    ("(interj.)", "interjection"),
]


def _guess_pos(definitions: list[str]) -> str:
    """Heuristic POS from CC-CEDICT gloss. Most entries have no marker,
    so this is best-effort and the LLM step can override."""
    joined = " ".join(definitions).lower()
    for marker, name in _POS_HINTS:
        if marker in joined:
            return name
    # Verbs in CEDICT often start with "to "
    if definitions and definitions[0].strip().lower().startswith("to "):
        return "verb"
    return ""


def _clean_definitions(defs: list[str]) -> list[str]:
    """Drop CC-CEDICT metadata noise so the fallback definition reads
    cleanly when Groq is unavailable: classifier refs (CL:...), 'see X'
    cross-references, and 'variant of X' notes."""
    out = []
    bad_prefixes = (
        "see ", "variant of", "old variant of", "erhua variant of",
        "used in ", "surname ",
    )
    for d in defs:
        s = d.strip()
        low = s.lower()
        if s.startswith("CL:"):
            continue
        if any(low.startswith(p) for p in bad_prefixes):
            continue
        out.append(s)
    return out


def fetch_word_data(word: str) -> dict | None:
    """Return structured word data from CC-CEDICT, or None if not found."""
    entry = lookup(word)
    if not entry:
        print(f"  [word_fetcher] '{word}' not in CC-CEDICT")
        return None

    hanzi       = entry["hanzi"]
    traditional = entry["traditional"]
    definitions = _clean_definitions(entry["definitions"])
    if not definitions:
        # All senses were metadata-only — skip rather than emit junk.
        print(f"  [word_fetcher] '{word}' has no usable definitions")
        return None

    pinyin       = _to_toned(hanzi)
    pinyin_plain = _to_plain(hanzi)

    # Show up to 3 senses joined — keeps the description card readable.
    definition = "; ".join(definitions[:3])

    return {
        "word":           hanzi,
        "hanzi":          hanzi,
        "traditional":    traditional if traditional != hanzi else "",
        "pinyin":         pinyin,
        "pinyin_plain":   pinyin_plain,
        "part_of_speech": _guess_pos(definitions),
        "definition":     definition,
        "example_zh":     "",
        "example_pinyin": "",
        "example_en":     "",
        "synonyms":       [],
        "hsk_level":      HSK_LEVELS.get(hanzi, ""),
        "audio_url":      None,    # TTS handles pronunciation
    }


def download_audio(url: str, dest: str) -> bool:
    """Stub — CC-CEDICT has no audio. Pronunciation comes from TTS."""
    return False
