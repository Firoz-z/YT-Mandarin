"""
llm.py — Groq LLM calls for Mandarin example sentence, memory tip, synonyms.
Falls back to CC-CEDICT data if Groq is unavailable or key is missing.
"""
import os
import json
from groq import Groq

_MODEL = "llama-3.3-70b-versatile"

_PROMPT = """You are a Mandarin Chinese vocabulary assistant for a YouTube channel teaching Mandarin to English speakers.

Given the Chinese word "{hanzi}" (pinyin: "{pinyin}", meaning: "{meaning}"),
return a JSON object with EXACTLY these fields:

{{
  "definition": "Clean, one-line English definition. Pick the most common modern usage. Max 12 words.",
  "example_zh": "ONE natural Chinese example sentence using the word. Use simple grammar suitable for beginners. Include the word naturally. Use simplified characters.",
  "example_pinyin": "The example sentence written in tone-mark pinyin (e.g. 'wǒ xǐ huān xué xí zhōng wén'). Space-separated syllables.",
  "example_en": "Natural English translation of the example sentence.",
  "memory_tip": "ONE creative tip in English to help remember this word — use sound associations, mnemonics, or imagery. Start with 'Think of' or 'Remember'. Max 22 words.",
  "synonyms": ["zh_synonym1", "zh_synonym2", "zh_synonym3"]
}}

Rules:
- Return ONLY the JSON object. No explanation, no markdown.
- Example must be beginner-friendly Mandarin (HSK 1-3 vocabulary where possible).
- example_pinyin must include tone marks (ā á ǎ à), not tone numbers.
- Memory tip must be in English (the audience is English speakers learning Mandarin).
- Synonyms must be Chinese words in simplified characters.

Word: {hanzi} ({pinyin})"""


def enrich_word_data(word: str, fallback: dict) -> dict:
    """
    Call Groq to get example sentence (ZH+pinyin+EN), memory tip, refined definition.
    If Groq fails or key is missing, returns fallback unchanged.
    """
    api_key = os.environ.get("GROQ_API_KEY", "")
    if not api_key:
        print("  [llm] GROQ_API_KEY not set — using CC-CEDICT data only")
        return fallback

    try:
        client   = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model    = _MODEL,
            messages = [{"role": "user", "content": _PROMPT.format(
                hanzi   = fallback["hanzi"],
                pinyin  = fallback["pinyin"],
                meaning = fallback["definition"],
            )}],
            temperature      = 0.7,
            max_tokens       = 500,
            response_format  = {"type": "json_object"},
        )
        raw  = response.choices[0].message.content.strip()
        data = json.loads(raw)

        for field in ("definition", "example_zh", "example_en", "memory_tip"):
            if not data.get(field):
                raise ValueError(f"missing field: {field}")

        print(f"  [llm] definition     : {data['definition']}")
        print(f"  [llm] example_zh     : {data['example_zh']}")
        print(f"  [llm] example_pinyin : {data.get('example_pinyin', '')}")
        print(f"  [llm] example_en     : {data['example_en']}")
        print(f"  [llm] memory_tip     : {data['memory_tip']}")

        return {
            **fallback,
            "definition":     data["definition"],
            "example_zh":     data["example_zh"],
            "example_pinyin": data.get("example_pinyin", ""),
            "example_en":     data["example_en"],
            "memory_tip":     data["memory_tip"],
            "synonyms":       data.get("synonyms", fallback.get("synonyms", []))[:5],
        }

    except Exception as e:
        print(f"  [llm] error ({e}) — falling back to CC-CEDICT data")
        return fallback
