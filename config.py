import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Short (9:16 vertical)
WIDTH  = 1080
HEIGHT = 1920
FPS    = 30

# Long video (16:9 horizontal)
LONG_WIDTH  = 1920
LONG_HEIGHT = 1080

# Color palette (dark theme — warm red/gold inspired by classical Chinese aesthetic)
BG_TOP     = (22, 8, 16)
BG_BOTTOM  = (52, 18, 28)
WORD_COLOR        = (255, 255, 255)
PINYIN_COLOR      = (255, 170, 90)    # warm orange — pinyin reading
PINYIN_PLAIN_COLOR = (255, 205, 110)  # gold — pinyin without tones
DEFINITION_COLOR  = (220, 220, 220)
EXAMPLE_COLOR     = (210, 185, 165)
BRAND_COLOR       = (200, 100, 60)
TONE_COLOR        = (120, 210, 255)   # cool blue — tone-contour pitch lines
BADGE_COLOR       = (255, 190, 110)   # warm gold — HSK·Day badge

# Short scene durations (seconds)
SCENE1_DUR = 2.0
SCENE2_DUR = 2.5
SCENE3_DUR = 6.5
SCENE4_DUR = 3.0

# Long video scene durations (seconds)
LONG_SCENE1_DUR =  3.0
LONG_SCENE2_DUR =  4.0
LONG_SCENE3_DUR = 10.0
LONG_SCENE4_DUR = 10.0

# Paths
TEMP_DIR   = os.path.join(BASE_DIR, "temp")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# Font search order — CJK-capable fonts first (Noto CJK on Linux,
# PingFang on macOS), then fallbacks
FONT_PATHS = {
    "bold": [
        # Linux (GitHub Actions)
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansSC-Bold.otf",
        # macOS (local testing)
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        # Fallback
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "regular": [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansSC-Regular.otf",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    # macOS lacks a "true italic" CJK face, so we fall back to the
    # same regular CJK font — better than PIL's 10-pixel bitmap default
    # (which is what happens if every path here is missing).
    "italic": [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
    ],
}

# YouTube metadata
YT_TAGS = [
    "chinese", "mandarin", "learn chinese", "learn mandarin",
    "chinese vocabulary", "mandarin vocabulary", "hsk",
    "chinese lesson", "mandarin lesson", "chinese word of the day",
    "chinese pronunciation", "pinyin", "chinese language", "shorts",
]
YT_CATEGORY_ID = "27"   # Education
YT_CHANNEL_NAME = "@EverydayMandarin"

# HSK-level playlists. Run `python create_playlists.py` once on this
# channel, then paste the printed IDs in here. Empty values are simply
# skipped at upload time (the video is still published, just not added
# to any playlist).
YT_PLAYLISTS = {
    "1": "",
    "2": "",
    "3": "",
    "4": "",
    "5": "",
    "6": "",
}
