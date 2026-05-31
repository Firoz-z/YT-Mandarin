import glob
import os
import random
import subprocess
import textwrap
import time
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import pypinyin
from config import *
from tts import generate_speech

AUDIO_PADDING = 0.15

# Background music — drop .mp3/.m4a/.wav files into music/ to enable
MUSIC_DIR        = os.path.join(BASE_DIR, "music")
MUSIC_VOLUME_DB  = -18     # background level relative to speech (dB)
MUSIC_FADE_SEC   = 1.5     # fade in/out duration


def _pinyin_of(text: str) -> str:
    """Tone-mark pinyin of any hanzi text. Returns '' if the text is
    already plain ASCII (so we don't render a duplicate line)."""
    if not text:
        return ""
    if all(ord(c) < 128 for c in text):
        return ""
    parts = pypinyin.pinyin(text, style=pypinyin.Style.TONE, errors="ignore")
    out = " ".join(p[0] for p in parts if p and p[0]).strip()
    return "" if out == text else out


def _pinyin_plain_of(text: str) -> str:
    """Toneless pinyin for any hanzi text."""
    if not text:
        return ""
    if all(ord(c) < 128 for c in text):
        return ""
    parts = pypinyin.pinyin(text, style=pypinyin.Style.NORMAL, errors="ignore")
    return "".join(p[0] for p in parts if p and p[0]).strip()


# ---------- font loading ----------

def _load_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_PATHS.get(style, []):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------- background ----------

def _make_bg(w: int, h: int, bg_image: Image.Image | None = None) -> Image.Image:
    if bg_image is not None:
        img = bg_image.resize((w, h), Image.LANCZOS)
        img = img.filter(ImageFilter.GaussianBlur(radius=22))
        overlay = Image.new("RGB", (w, h), (5, 5, 18))
        img = Image.blend(img, overlay, alpha=0.62)
        return img
    img  = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        r = int(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * t)
        g = int(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * t)
        b = int(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    return img


def _make_bg_clear(w: int, h: int, bg_image: Image.Image | None = None) -> Image.Image:
    if bg_image is not None:
        img = bg_image.resize((w, h), Image.LANCZOS)
        overlay = Image.new("RGB", (w, h), (0, 0, 0))
        return Image.blend(img, overlay, alpha=0.30)
    return _make_bg(w, h)


# ---------- text helpers ----------

def _draw_centered(draw, text, font, color, y, w):
    bbox = font.getbbox(text)
    tw   = bbox[2] - bbox[0]
    th   = bbox[3] - bbox[1]
    draw.text(((w - tw) // 2, y), text, font=font, fill=color)
    return y + th


def _draw_wrapped(draw, text, font, color, y, w, padding=80):
    max_w = w - padding * 2
    avg_w = max(1, font.getlength("x"))
    cpl   = max(1, int(max_w / avg_w))
    lines = textwrap.wrap(text, width=cpl)
    for line in lines:
        bbox = font.getbbox(line)
        tw   = bbox[2] - bbox[0]
        th   = bbox[3] - bbox[1]
        draw.text(((w - tw) // 2, y), line, font=font, fill=color)
        y += th + 12
    return y


def _draw_wrapped_zh(draw, text, font, color, y, w, padding=80):
    """Wrap Chinese text by character count (no spaces)."""
    max_w = w - padding * 2
    char_w = font.getlength("中") or 40
    cpl = max(1, int(max_w / char_w))
    chunks = [text[i:i+cpl] for i in range(0, len(text), cpl)]
    for line in chunks:
        bbox = font.getbbox(line)
        tw   = bbox[2] - bbox[0]
        th   = bbox[3] - bbox[1]
        draw.text(((w - tw) // 2, y), line, font=font, fill=color)
        y += th + 12
    return y


def _draw_brand(draw, w, h):
    scale   = w / 1080
    f_brand = _load_font("regular", int(34 * scale))
    brand_y = h - int(110 * (h / 1920))
    bbox    = f_brand.getbbox(YT_CHANNEL_NAME)
    draw.text(((w - (bbox[2] - bbox[0])) // 2, brand_y),
              YT_CHANNEL_NAME, font=f_brand, fill=BRAND_COLOR)


def _draw_badge(draw, w, h, text: str) -> None:
    """Top-center pill showing e.g. 'HSK 1 · Day 3'. No-op if text is
    empty so scenes without a badge render unchanged."""
    if not text:
        return
    scale  = w / 1080
    f      = _load_font("bold", int(34 * scale))
    pad_x  = int(26 * scale)
    pad_y  = int(13 * scale)
    bbox   = f.getbbox(text)
    tw     = bbox[2] - bbox[0]
    th     = bbox[3] - bbox[1]
    box_w  = tw + 2 * pad_x
    box_h  = th + 2 * pad_y
    bx     = (w - box_w) // 2
    by     = int(60 * (h / 1920))
    draw.rounded_rectangle(
        [bx, by, bx + box_w, by + box_h],
        radius=int(box_h / 2), fill=(0, 0, 0), outline=BADGE_COLOR,
        width=max(2, int(2 * scale)),
    )
    # getbbox[1] is the top-side bearing; subtract it so glyphs sit centered.
    draw.text((bx + pad_x, by + pad_y - bbox[1]), text, font=f, fill=BADGE_COLOR)


# ---------- tone contours ----------

def _tone_numbers(hanzi: str) -> list[int]:
    """Tone number (1-5; 5 = neutral) for each syllable of a hanzi word."""
    parts = pypinyin.pinyin(
        hanzi, style=pypinyin.Style.TONE3,
        neutral_tone_with_five=True, errors="ignore",
    )
    nums = []
    for p in parts:
        s = p[0] if p else ""
        nums.append(int(s[-1]) if s and s[-1].isdigit() else 5)
    return nums


def _draw_tone_contour(draw, tone: int, x: int, y: int, bw: int, bh: int,
                       color, lw: int) -> None:
    """Draw a pitch-shape line for one syllable inside box (x, y, bw, bh).
    1 = high flat, 2 = rising, 3 = fall-rise dip, 4 = falling, 5 = neutral dot."""
    top, bot = y, y + bh
    mid      = y + bh // 2
    left, right = x, x + bw
    if tone == 1:
        draw.line([(left, top), (right, top)], fill=color, width=lw)
    elif tone == 2:
        draw.line([(left, bot), (right, top)], fill=color, width=lw)
    elif tone == 3:
        draw.line([(left, mid), (left + bw // 2, bot), (right, top)],
                  fill=color, width=lw, joint="curve")
    elif tone == 4:
        draw.line([(left, top), (right, bot)], fill=color, width=lw)
    else:  # neutral
        r = max(2, lw)
        cx = (left + right) // 2
        draw.ellipse([cx - r, mid - r, cx + r, mid + r], fill=color)


def _draw_pinyin_with_tones(draw, hanzi: str, pinyin: str, font, color,
                            y: int, w: int, scale: float) -> int:
    """Draw the pinyin line with a tone-contour graphic above each
    syllable, centered. Falls back to a plain centered line if the
    syllable/tone counts don't line up (rare). Returns y below the text."""
    syllables = pinyin.split()
    tones     = _tone_numbers(hanzi)
    if not syllables or len(syllables) != len(tones):
        return _draw_centered(draw, pinyin, font, color, y, w)

    space_w  = max(1, int(font.getlength(" ")))
    widths   = [font.getbbox(s)[2] - font.getbbox(s)[0] for s in syllables]
    total_w  = sum(widths) + space_w * (len(syllables) - 1)
    x        = (w - total_w) // 2

    contour_h   = int(24 * scale)
    contour_gap = int(12 * scale)
    text_y      = y + contour_h + contour_gap
    text_h      = max(font.getbbox(s)[3] for s in syllables)
    lw          = max(3, int(5 * scale))

    for i, s in enumerate(syllables):
        cw    = widths[i]
        inset = int(cw * 0.12)
        _draw_tone_contour(draw, tones[i], x + inset, y,
                           max(1, cw - 2 * inset), contour_h, TONE_COLOR, lw)
        draw.text((x, text_y), s, font=font, fill=color)
        x += cw + space_w

    return text_y + text_h


# ---------- frame builders ----------

def _make_hook_frame(word_data: dict, w: int, h: int) -> Image.Image:
    scale  = w / 1080
    img    = _make_bg(w, h)
    draw   = ImageDraw.Draw(img)
    _draw_brand(draw, w, h)
    _draw_badge(draw, w, h, word_data.get("badge", ""))

    f_hook    = _load_font("regular", int(52 * scale))
    f_word    = _load_font("bold",    int(150 * scale))
    f_pinyin  = _load_font("regular", int(54 * scale))
    f_plain   = _load_font("italic",  int(44 * scale))

    hanzi        = word_data["hanzi"]
    pinyin       = word_data.get("pinyin", "")
    pinyin_plain = word_data.get("pinyin_plain", "")

    show_pinyin = bool(pinyin) and pinyin != hanzi
    show_plain  = bool(pinyin_plain) and pinyin_plain != pinyin

    # CJK glyphs render slightly below the bbox bottom, so we pad ~10%.
    h_top         = f_hook.getbbox("Do you know what")[3]
    raw_hanzi_h   = f_word.getbbox(hanzi)[3]
    h_hanzi       = int(raw_hanzi_h * 1.10)
    h_pinyin      = f_pinyin.getbbox(pinyin)[3] if show_pinyin else 0
    h_plain       = f_plain.getbbox(pinyin_plain)[3] if show_plain else 0
    h_bot         = f_hook.getbbox("means?")[3]

    gap_outer        = int(44 * scale)
    gap_below_hanzi  = int(12 * scale)
    gap_inner        = int(18 * scale)
    total = (h_top + gap_outer + h_hanzi
             + (gap_below_hanzi + h_pinyin if show_pinyin else 0)
             + (gap_inner       + h_plain  if show_plain  else 0)
             + gap_outer + h_bot)
    y = (h - total) // 2

    y = _draw_centered(draw, "Do you know what", f_hook,
                       DEFINITION_COLOR, y, w) + gap_outer
    _draw_centered(draw, hanzi, f_word, WORD_COLOR, y, w)
    y += h_hanzi + gap_below_hanzi
    if show_pinyin:
        y = _draw_centered(draw, pinyin, f_pinyin, PINYIN_COLOR, y, w) + gap_inner
    if show_plain:
        y = _draw_centered(draw, pinyin_plain, f_plain, PINYIN_PLAIN_COLOR, y, w)
    y += gap_outer
    _draw_centered(draw, "means?", f_hook, DEFINITION_COLOR, y, w)
    return img


def _make_word_frame(word_data: dict, w: int, h: int,
                      bg_image: Image.Image | None = None) -> Image.Image:
    """Show hanzi + pinyin + pinyin_plain prominently."""
    scale  = w / 1080
    img    = _make_bg(w, h, bg_image)
    draw   = ImageDraw.Draw(img)
    _draw_brand(draw, w, h)
    _draw_badge(draw, w, h, word_data.get("badge", ""))

    f_hanzi  = _load_font("bold",    int(180 * scale))
    f_pinyin = _load_font("regular", int(72 * scale))
    f_plain  = _load_font("italic",  int(52 * scale))

    hanzi        = word_data["hanzi"]
    pinyin       = word_data.get("pinyin", "")
    pinyin_plain = word_data.get("pinyin_plain", "")

    # The pinyin line carries tone-contour graphics above it, so reserve
    # extra vertical space (contour_h + gap ≈ 36px) when centering.
    contour_extra = int(36 * scale)
    h_hanzi  = f_hanzi.getbbox(hanzi)[3]
    h_pinyin = f_pinyin.getbbox(pinyin)[3] if pinyin else 0
    h_plain  = f_plain.getbbox(pinyin_plain)[3] if pinyin_plain else 0
    gap      = int(36 * scale)
    total    = (h_hanzi
                + (gap + contour_extra + h_pinyin if pinyin else 0)
                + (gap + h_plain if pinyin_plain else 0))
    y        = (h - total) // 2

    y = _draw_centered(draw, hanzi, f_hanzi, WORD_COLOR, y, w) + gap
    if pinyin and pinyin != hanzi:
        y = _draw_pinyin_with_tones(draw, hanzi, pinyin, f_pinyin,
                                    PINYIN_COLOR, y, w, scale) + gap
    if pinyin_plain and pinyin_plain != pinyin:
        _draw_centered(draw, pinyin_plain, f_plain, PINYIN_PLAIN_COLOR, y, w)
    return img


def _make_definition_frame(word_data: dict, w: int, h: int,
                            bg_image: Image.Image | None = None) -> Image.Image:
    """Definition scene — vertically anchored in the YouTube safe zone
    (top 6% to bottom 82%; bottom 18% is reserved for YouTube overlay UI)."""
    scale  = w / 1080
    img    = _make_bg(w, h, bg_image)
    draw   = ImageDraw.Draw(img)
    _draw_brand(draw, w, h)
    _draw_badge(draw, w, h, word_data.get("badge", ""))

    f_hanzi  = _load_font("bold",    int(130 * scale))
    f_pinyin = _load_font("regular", int(64 * scale))
    f_plain  = _load_font("italic",  int(48 * scale))
    f_label  = _load_font("regular", int(50 * scale))
    f_def    = _load_font("regular", int(68 * scale))

    hanzi        = word_data["hanzi"]
    pinyin       = word_data.get("pinyin", "")
    pinyin_plain = word_data.get("pinyin_plain", "")
    pos          = word_data.get("part_of_speech", "")
    defn         = word_data.get("definition", "")

    safe_top    = int(h * 0.06)
    y = safe_top + int(40 * scale)

    y = _draw_centered(draw, hanzi, f_hanzi, WORD_COLOR, y, w) + int(14 * scale)
    if pinyin and pinyin != hanzi:
        y = _draw_centered(draw, pinyin, f_pinyin, PINYIN_COLOR, y, w) + int(10 * scale)
    if pinyin_plain and pinyin_plain != pinyin:
        y = _draw_centered(draw, pinyin_plain, f_plain, PINYIN_PLAIN_COLOR, y, w) + int(28 * scale)
    if pos:
        y = _draw_centered(draw, pos, f_label, PINYIN_PLAIN_COLOR, y, w) + int(24 * scale)
    lx1, lx2 = w // 5, 4 * w // 5
    draw.line([(lx1, y + 8), (lx2, y + 8)], fill=(55, 55, 75), width=2)
    y += int(48 * scale)
    if defn:
        _draw_wrapped(draw, defn, f_def, DEFINITION_COLOR, y, w)
    return img


def _make_example_frame(word_data: dict, w: int, h: int,
                         bg_image: Image.Image | None = None) -> Image.Image:
    """Example scene — header sized for impact; body fills the safe zone
    so the short doesn't feel top-heavy on a phone screen."""
    scale  = w / 1080
    img    = _make_bg(w, h, bg_image)
    draw   = ImageDraw.Draw(img)
    _draw_brand(draw, w, h)
    _draw_badge(draw, w, h, word_data.get("badge", ""))

    f_hanzi    = _load_font("bold",    int(96 * scale))
    f_pinyin   = _load_font("regular", int(50 * scale))
    f_plain    = _load_font("italic",  int(40 * scale))
    f_label    = _load_font("regular", int(46 * scale))
    f_zh       = _load_font("regular", int(64 * scale))
    f_zh_pin   = _load_font("regular", int(46 * scale))
    f_en       = _load_font("italic",  int(52 * scale))

    hanzi        = word_data["hanzi"]
    pinyin       = word_data.get("pinyin", "")
    pinyin_plain = word_data.get("pinyin_plain", "")

    safe_top = int(h * 0.06)
    y = safe_top + int(40 * scale)

    y = _draw_centered(draw, hanzi, f_hanzi, WORD_COLOR, y, w) + int(10 * scale)
    if pinyin and pinyin != hanzi:
        y = _draw_centered(draw, pinyin, f_pinyin, PINYIN_COLOR, y, w) + int(8 * scale)
    if pinyin_plain and pinyin_plain != pinyin:
        y = _draw_centered(draw, pinyin_plain, f_plain, PINYIN_PLAIN_COLOR, y, w) + int(28 * scale)
    y = _draw_centered(draw, "Example", f_label, PINYIN_PLAIN_COLOR, y, w) + int(12 * scale)
    draw.line([(w // 5, y + 8), (4 * w // 5, y + 8)], fill=(55, 55, 75), width=2)
    y += int(36 * scale)

    example_zh     = word_data.get("example_zh", "")
    example_pinyin = word_data.get("example_pinyin", "")
    example_en     = word_data.get("example_en", "")

    if example_zh:
        y = _draw_wrapped_zh(draw, example_zh, f_zh, DEFINITION_COLOR, y, w) + int(12 * scale)
        if not example_pinyin:
            example_pinyin = _pinyin_of(example_zh)
        if example_pinyin and example_pinyin != example_zh:
            y = _draw_wrapped(draw, example_pinyin, f_zh_pin, PINYIN_COLOR, y, w) + int(28 * scale)
    if example_en:
        _draw_wrapped(draw, f'"{example_en}"', f_en, EXAMPLE_COLOR, y, w)
    return img


def _make_synonyms_frame(word_data: dict, w: int, h: int,
                          bg_image: Image.Image | None = None) -> Image.Image:
    """Synonyms scene — vertically centered in the YouTube safe zone with
    larger type so the layout fills the visual frame instead of clustering
    at the top."""
    scale  = w / 1080
    img    = _make_bg(w, h, bg_image)
    draw   = ImageDraw.Draw(img)
    _draw_brand(draw, w, h)
    _draw_badge(draw, w, h, word_data.get("badge", ""))

    f_hanzi       = _load_font("bold",    int(110 * scale))
    f_pinyin_top  = _load_font("regular", int(56 * scale))
    f_plain_top   = _load_font("italic",  int(44 * scale))
    f_label       = _load_font("regular", int(48 * scale))
    f_syn         = _load_font("bold",    int(78 * scale))
    f_syn_pinyin  = _load_font("regular", int(44 * scale))
    f_syn_plain   = _load_font("italic",  int(38 * scale))

    hanzi        = word_data["hanzi"]
    pinyin       = word_data.get("pinyin", "")
    pinyin_plain = word_data.get("pinyin_plain", "")
    syns         = word_data.get("synonyms", [])[:3]

    show_pinyin = bool(pinyin) and pinyin != hanzi
    show_plain  = bool(pinyin_plain) and pinyin_plain != pinyin

    h_hanzi   = f_hanzi.getbbox(hanzi)[3]
    h_pinyin  = f_pinyin_top.getbbox(pinyin)[3] if show_pinyin else 0
    h_plain   = f_plain_top.getbbox(pinyin_plain)[3] if show_plain else 0
    h_label   = f_label.getbbox("Related")[3]

    gap_after_hanzi  = int(10 * scale)
    gap_after_pinyin = int(8 * scale)
    gap_after_plain  = int(28 * scale)
    gap_after_label  = int(20 * scale)
    gap_after_line   = int(40 * scale)
    gap_between_syns = int(36 * scale)

    syn_block_heights = []
    for syn in syns:
        sh = f_syn.getbbox(syn)[3]
        sp = _pinyin_of(syn)
        if sp:
            sh += int(8 * scale) + f_syn_pinyin.getbbox(sp)[3]
        spp = _pinyin_plain_of(syn)
        if spp:
            sh += int(6 * scale) + f_syn_plain.getbbox(spp)[3]
        syn_block_heights.append(sh)

    total_syn_h = (sum(syn_block_heights)
                   + gap_between_syns * max(0, len(syns) - 1))

    total_h = (h_hanzi + gap_after_hanzi
               + (h_pinyin + gap_after_pinyin if show_pinyin else 0)
               + (h_plain  + gap_after_plain  if show_plain  else 0)
               + h_label + gap_after_label
               + gap_after_line
               + total_syn_h)

    safe_top    = int(h * 0.06)
    safe_bottom = int(h * 0.82)
    y = max(safe_top, safe_top + (safe_bottom - safe_top - total_h) // 2)

    y = _draw_centered(draw, hanzi, f_hanzi, WORD_COLOR, y, w) + gap_after_hanzi
    if show_pinyin:
        y = _draw_centered(draw, pinyin, f_pinyin_top, PINYIN_COLOR, y, w) + gap_after_pinyin
    if show_plain:
        y = _draw_centered(draw, pinyin_plain, f_plain_top, PINYIN_PLAIN_COLOR, y, w) + gap_after_plain
    y = _draw_centered(draw, "Related", f_label, PINYIN_PLAIN_COLOR, y, w) + gap_after_label
    draw.line([(w // 5, y + 8), (4 * w // 5, y + 8)], fill=(55, 55, 75), width=2)
    y += gap_after_line

    for j, syn in enumerate(syns):
        y = _draw_centered(draw, syn, f_syn, WORD_COLOR, y, w) + int(8 * scale)
        sp = _pinyin_of(syn)
        if sp:
            y = _draw_centered(draw, sp, f_syn_pinyin, PINYIN_COLOR, y, w) + int(6 * scale)
        spp = _pinyin_plain_of(syn)
        if spp:
            y = _draw_centered(draw, spp, f_syn_plain, PINYIN_PLAIN_COLOR, y, w)
        if j < len(syns) - 1:
            y += gap_between_syns
    return img


def _make_tip_frame(word_data: dict, tip: str, w: int, h: int,
                     bg_image: Image.Image | None = None) -> Image.Image:
    """Memory-tip scene — header sized for impact, tip body at a comfortable
    reading size, all anchored within the YouTube safe zone."""
    scale  = w / 1080
    img    = _make_bg_clear(w, h, bg_image)
    draw   = ImageDraw.Draw(img)
    _draw_brand(draw, w, h)
    _draw_badge(draw, w, h, word_data.get("badge", ""))

    f_hanzi  = _load_font("bold",    int(110 * scale))
    f_pinyin = _load_font("regular", int(56 * scale))
    f_plain  = _load_font("italic",  int(44 * scale))
    f_label  = _load_font("regular", int(48 * scale))
    f_tip    = _load_font("italic",  int(58 * scale))

    hanzi        = word_data["hanzi"]
    pinyin       = word_data.get("pinyin", "")
    pinyin_plain = word_data.get("pinyin_plain", "")

    safe_top = int(h * 0.06)
    y = safe_top + int(40 * scale)

    y = _draw_centered(draw, hanzi, f_hanzi, WORD_COLOR, y, w) + int(10 * scale)
    if pinyin and pinyin != hanzi:
        y = _draw_centered(draw, pinyin, f_pinyin, PINYIN_COLOR, y, w) + int(8 * scale)
    if pinyin_plain and pinyin_plain != pinyin:
        y = _draw_centered(draw, pinyin_plain, f_plain, PINYIN_PLAIN_COLOR, y, w) + int(28 * scale)
    y = _draw_centered(draw, "Memory Tip", f_label, PINYIN_PLAIN_COLOR, y, w) + int(12 * scale)
    draw.line([(w // 5, y + 8), (4 * w // 5, y + 8)], fill=(55, 55, 75), width=2)
    y += int(40 * scale)
    _draw_wrapped(draw, tip, f_tip, DEFINITION_COLOR, y, w)
    return img


# ---------- audio ----------

def get_audio_duration(path: str) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def _tts_with_retry(text: str, path: str, lang: str = "zh",
                    rate: str = "+0%", retries: int = 4) -> None:
    for attempt in range(retries):
        try:
            generate_speech(text, path, rate=rate, lang=lang)
            return
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(3 * (attempt + 1))


def _multi_tts(segments: list, out: str, default_gap: float = 0.05,
               trim_silence: bool = False) -> None:
    """Generate TTS for each segment and concatenate them.

    segments = [{"text": str, "lang": "en"|"zh", "rate": "+0%",
                 "pause_after": 0.0 (optional)}, ...]
    """
    audio_paths = []
    for i, seg in enumerate(segments):
        raw  = out + f".raw{i}.mp3"
        path = out + f".seg{i}.mp3"
        if trim_silence:
            raw = out + f".raw{i}.mp3"
            _tts_with_retry(seg["text"], raw,
                            lang=seg.get("lang", "en"),
                            rate=seg.get("rate", "+0%"))
            subprocess.run([
                "ffmpeg", "-y", "-i", raw,
                "-af",
                "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-40dB:"
                "stop_periods=-1:stop_duration=0.05:stop_threshold=-40dB",
                "-q:a", "4", "-acodec", "libmp3lame",
                path,
            ], check=True, capture_output=True)
            os.remove(raw)
        else:
            _tts_with_retry(seg["text"], path,
                            lang=seg.get("lang", "en"),
                            rate=seg.get("rate", "+0%"))
        audio_paths.append(path)

    if len(audio_paths) == 1:
        os.replace(audio_paths[0], out)
        return

    silences = []
    for i in range(len(segments) - 1):
        gap = segments[i].get("pause_after", default_gap)
        if gap <= 0.001:
            silences.append(None)
            continue
        sil = out + f".sil{i}.mp3"
        subprocess.run([
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", f"{gap:.3f}", "-q:a", "9", "-acodec", "libmp3lame",
            sil,
        ], check=True, capture_output=True)
        silences.append(sil)

    interleaved = []
    for i, audio in enumerate(audio_paths):
        interleaved.append(audio)
        if i < len(silences) and silences[i] is not None:
            interleaved.append(silences[i])

    cmd = ["ffmpeg", "-y"]
    for inp in interleaved:
        cmd += ["-i", inp]

    n = len(interleaved)
    aformat = "".join(
        f"[{i}:a]aformat=sample_rates=44100:channel_layouts=mono[a{i}];"
        for i in range(n)
    )
    concat_in = "".join(f"[a{i}]" for i in range(n))
    fc = aformat + concat_in + f"concat=n={n}:v=0:a=1[out]"

    cmd += ["-filter_complex", fc, "-map", "[out]", out]
    subprocess.run(cmd, check=True, capture_output=True)

    for p in audio_paths + [s for s in silences if s]:
        if os.path.exists(p):
            os.remove(p)


def _render_one_scene(img: Image.Image, audio: str, duration: float,
                      out: str, w: int, h: int) -> None:
    png = out + ".png"
    img.save(png)
    subprocess.run([
        "ffmpeg", "-y",
        "-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.3f}", "-i", png,
        "-i", audio,
        "-af", f"apad,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "1",
        "-vf", f"scale={w}:{h},fps={FPS},setpts=PTS-STARTPTS",
        "-vsync", "cfr",
        "-t", f"{duration:.3f}",
        out,
    ], check=True, capture_output=True)
    os.remove(png)


def _concat_clips(clips: list, output: str) -> None:
    lst = output + ".list.txt"
    with open(lst, "w") as f:
        for p in clips:
            f.write(f"file '{os.path.abspath(p)}'\n")
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", lst,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "1",
        "-vsync", "cfr", "-r", str(FPS),
        "-movflags", "+faststart",
        output,
    ], check=True, capture_output=True)
    os.remove(lst)


# ---------- background music ----------

def _select_music_track() -> str | None:
    if not os.path.isdir(MUSIC_DIR):
        return None
    tracks = []
    for ext in ("*.mp3", "*.m4a", "*.wav", "*.ogg", "*.aac"):
        tracks.extend(glob.glob(os.path.join(MUSIC_DIR, ext)))
    if not tracks:
        return None
    return random.choice(tracks)


def _mix_background_music(video_in: str, music_path: str, video_out: str) -> None:
    dur = get_audio_duration(video_in)
    fade_out_start = max(0.0, dur - MUSIC_FADE_SEC)
    music_filter = (
        f"[1:a]volume={MUSIC_VOLUME_DB}dB,"
        f"afade=t=in:st=0:d={MUSIC_FADE_SEC},"
        f"afade=t=out:st={fade_out_start:.3f}:d={MUSIC_FADE_SEC}[m];"
        f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]"
    )
    subprocess.run([
        "ffmpeg", "-y",
        "-i", video_in,
        "-stream_loop", "-1", "-i", music_path,
        "-filter_complex", music_filter,
        "-map", "0:v", "-map", "[a]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart",
        video_out,
    ], check=True, capture_output=True)


# ---------- public API ----------

def create_short(word_data: dict, output_path: str,
                 word_images: list = None) -> None:
    os.makedirs(TEMP_DIR, exist_ok=True)

    hanzi        = word_data["hanzi"]
    pinyin       = word_data.get("pinyin", "")
    pinyin_plain = word_data.get("pinyin_plain", "")
    pos          = word_data.get("part_of_speech", "")
    defn         = word_data["definition"]
    syns         = word_data.get("synonyms", [])
    tip          = word_data.get("memory_tip", "")
    images       = word_images or []

    def img(i):
        return images[i] if i < len(images) else (images[-1] if images else None)

    img_slot = 0

    # Scene 1: hook — single English voice reading the romanized word
    # inline so the sentence flows from one speaker. The viewer hears
    # the authentic Mandarin pronunciation in scene 2 immediately after.
    hook_word = pinyin_plain or pinyin or hanzi
    specs = [{
        "frame": _make_hook_frame(word_data, WIDTH, HEIGHT),
        "segments": [
            {"text": f"Do you know what {hook_word} means?",
             "lang": "en", "rate": "+15%"},
        ],
    }]

    # Scene 2: pronunciation — say the word in Mandarin twice
    specs.append({
        "frame": _make_word_frame(word_data, WIDTH, HEIGHT),
        "segments": [
            {"text": hanzi, "lang": "zh", "rate": "+0%",
             "pause_after": 0.30},
            {"text": hanzi, "lang": "zh", "rate": "+0%"},
        ],
    })

    # Scene 3: definition
    specs.append({
        "frame": _make_definition_frame(word_data, WIDTH, HEIGHT, bg_image=img(img_slot)),
        "segments": [
            {"text": (f"{pos}. " if pos else "") + defn + ".",
             "lang": "en", "rate": "+10%"},
        ],
    })
    img_slot += 1

    # Scene 4: example sentence
    example_zh = word_data.get("example_zh", "")
    example_en = word_data.get("example_en", "")
    if example_zh:
        ex_segments = [{"text": example_zh, "lang": "zh", "rate": "+0%"}]
        if example_en:
            ex_segments.append({"text": f"In English: {example_en}",
                                 "lang": "en", "rate": "+10%"})
        specs.append({
            "frame":    _make_example_frame(word_data, WIDTH, HEIGHT, img(img_slot)),
            "segments": ex_segments,
        })
        img_slot += 1

    # Scene 5: synonyms — EN intro then each related word in Mandarin
    if syns:
        syn_segments = [
            {"text": "Related words.", "lang": "en", "rate": "+10%",
             "pause_after": 0.25},
        ]
        top = syns[:3]
        for j, s in enumerate(top):
            syn_segments.append({
                "text": s, "lang": "zh", "rate": "+0%",
                "pause_after": 0.25 if j < len(top) - 1 else 0.0,
            })
        specs.append({
            "frame":    _make_synonyms_frame(word_data, WIDTH, HEIGHT, img(img_slot)),
            "segments": syn_segments,
        })
        img_slot += 1

    # Scene 6: memory tip
    if tip:
        specs.append({
            "frame": _make_tip_frame(word_data, tip, WIDTH, HEIGHT, img(img_slot)),
            "segments": [
                {"text": f"Memory tip. {tip}", "lang": "en", "rate": "+10%"},
            ],
        })

    # Scene 7: recap — final pronunciation
    specs.append({
        "frame": _make_word_frame(word_data, WIDTH, HEIGHT),
        "segments": [
            {"text": hanzi, "lang": "zh", "rate": "+0%"},
        ],
    })

    clip_paths = []
    for i, spec in enumerate(specs):
        apath = os.path.join(TEMP_DIR, f"short_a_{i}.mp3")
        _multi_tts(spec["segments"], apath,
                   trim_silence=spec.get("trim_silence", False))

        dur  = get_audio_duration(apath) + AUDIO_PADDING
        clip = os.path.join(TEMP_DIR, f"short_clip_{i}.mp4")
        _render_one_scene(spec["frame"], apath, dur, clip, WIDTH, HEIGHT)
        clip_paths.append(clip)

        if os.path.exists(apath):
            os.remove(apath)

    music = _select_music_track()
    if music:
        pre_music = output_path + ".no_music.mp4"
        _concat_clips(clip_paths, pre_music)
        print(f"  [music] mixing {os.path.basename(music)}")
        _mix_background_music(pre_music, music, output_path)
        os.remove(pre_music)
    else:
        _concat_clips(clip_paths, output_path)

    for p in clip_paths:
        if os.path.exists(p):
            os.remove(p)
