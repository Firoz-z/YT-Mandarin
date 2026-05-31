# YT-mandarin

Daily Mandarin word-of-the-day Shorts pipeline. Sister project to
[YT-JP](https://github.com/firoz-z/YT-JP) — same architecture, swapped
for Mandarin sources.

## Pipeline

For each scheduled slot (08 / 14 / 19 / 23 UTC):

1. **`word_fetcher.py`** picks a word from `words.txt`, looks it up in
   **CC-CEDICT** (auto-downloaded to `~/.cache/yt-mandarin/`), generates
   tone-mark and toneless pinyin via **`pypinyin`**.
2. **`llm.py`** asks **Groq** (`llama-3.3-70b-versatile`) for a
   beginner example sentence, pinyin transcription, English translation,
   and a memory tip. Falls back to CC-CEDICT data if no `GROQ_API_KEY`.
3. **`image_fetcher.py`** pulls 5 portrait background images from
   **Pexels** keyed on the English definition.
4. **`video_builder.py`** renders 7 scenes (hook → word → definition →
   example → synonyms → memory tip → recap) with **`edge-tts`** for
   Mandarin (`zh-CN-XiaoxiaoNeural`) and English (`en-US-AriaNeural`)
   narration, then mixes a background music track from `music/`.
5. **`uploader.py`** publishes the 9:16 MP4 to YouTube via the Data API.
6. **`pipeline.py`** appends a row to `uploads.md`; the workflow commits
   it back to the repo so duplicates are skipped on future runs.

## Local test

```bash
brew install ffmpeg
pip install -r requirements.txt
python test_local.py 学习    # builds output/TEST_xuexi_<date>.mp4
```

## Secrets

GitHub Actions needs:
- `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`
  (run `python setup_oauth.py` locally once to get these)
- `GROQ_API_KEY`
- `PEXELS_API_KEY`
