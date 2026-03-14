"""
Telegram Text-to-Image Bot
Supports full Khmer script (អក្សរខ្មែរ) and any Unicode text.
Uses aiogram 3.x (async) + headless Chromium for pixel-perfect rendering.
"""

import asyncio
import base64
import html as html_lib
import logging
import os
import subprocess
import sys
import tempfile
import urllib.request
from io import BytesIO
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message
from dotenv import load_dotenv
from PIL import Image

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    sys.exit("ERROR: BOT_TOKEN is not set. Please add it to your .env file.")

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("TextToImageBot")

# ---------------------------------------------------------------------------
# Font setup
# ---------------------------------------------------------------------------

FONTS_DIR = Path(__file__).parent / "fonts"
FONTS_DIR.mkdir(exist_ok=True)

FONT_FILENAME = "NotoSansKhmer-Regular.ttf"
FONT_PATH = FONTS_DIR / FONT_FILENAME
FONT_DOWNLOAD_URL = (
    "https://github.com/google/fonts/raw/main/ofl/notosanskhmer/"
    "NotoSansKhmer%5Bwdth%2Cwght%5D.ttf"
)

FALLBACK_FONT_FILENAME = "NotoSans-Regular.ttf"
FALLBACK_FONT_PATH = FONTS_DIR / FALLBACK_FONT_FILENAME
FALLBACK_FONT_URL = (
    "https://github.com/google/fonts/raw/main/ofl/notosans/"
    "NotoSans%5Bwdth%2Cwght%5D.ttf"
)


def download_font(url: str, dest: Path) -> bool:
    """Download a font file from a URL. Returns True on success."""
    try:
        logger.info(f"Downloading font from {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as response:
            data = response.read()
        dest.write_bytes(data)
        logger.info(f"Font saved: {dest.name} ({len(data):,} bytes)")
        return True
    except Exception as exc:
        logger.warning(f"Failed to download font: {exc}")
        return False


def ensure_fonts() -> None:
    """Make sure at least one usable font exists locally."""
    if not FONT_PATH.exists():
        download_font(FONT_DOWNLOAD_URL, FONT_PATH)
    if not FALLBACK_FONT_PATH.exists():
        download_font(FALLBACK_FONT_URL, FALLBACK_FONT_PATH)


def get_font_base64() -> str:
    """Read the best available font and return it as a base64 string."""
    for path in [FONT_PATH, FALLBACK_FONT_PATH]:
        if path.exists():
            return base64.b64encode(path.read_bytes()).decode()
    return ""


# ---------------------------------------------------------------------------
# Chromium headless renderer
# ---------------------------------------------------------------------------

def _find_chromium() -> str:
    """
    Return the first Chromium/Chrome binary found in PATH.
    - Nix / Replit  → chromium-browser
    - Debian/Ubuntu → chromium
    - CI / other    → google-chrome-stable, google-chrome
    Raises RuntimeError if none are found.
    """
    import shutil
    candidates = [
        os.environ.get("CHROMIUM_CMD", ""),   # honour override env var
        "chromium-browser",
        "chromium",
        "google-chrome-stable",
        "google-chrome",
    ]
    for cmd in candidates:
        if cmd and shutil.which(cmd):
            logger.info(f"Chromium binary: {cmd}")
            return cmd
    raise RuntimeError(
        "No Chromium/Chrome browser found. "
        "Install chromium (Debian) or chromium-browser (NixOS)."
    )


CHROMIUM_FLAGS = [
    "--headless=new",
    "--disable-gpu",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-software-rasterizer",
    "--disable-setuid-sandbox",
    "--no-zygote",
    "--hide-scrollbars",
]

# Canvas dimensions
CANVAS_WIDTH = 960    # viewport width in pixels
CANVAS_MAX_HEIGHT = 3000

# Background color (must match HTML CSS)
BG_RGB = (250, 250, 252)


def _pick_font_size(text_len: int) -> int:
    """Choose an appropriate base font size based on message length."""
    if text_len <= 80:
        return 44
    if text_len <= 200:
        return 38
    if text_len <= 500:
        return 32
    if text_len <= 1000:
        return 26
    return 22


def _build_html(text: str, font_b64: str) -> str:
    """Render the user's text into a self-contained HTML page."""
    font_face = ""
    if font_b64:
        font_face = f"""
        @font-face {{
            font-family: 'KhmerFont';
            src: url('data:font/truetype;base64,{font_b64}') format('truetype');
            font-weight: normal;
            font-style: normal;
        }}"""

    font_family = "'KhmerFont', 'Noto Sans Khmer', 'Khmer OS', sans-serif"
    font_size = _pick_font_size(len(text))

    # Escape HTML entities so raw text renders correctly
    safe_text = html_lib.escape(text)

    return f"""<!DOCTYPE html>
<html lang="km">
<head>
<meta charset="UTF-8">
<style>
  {font_face}

  * {{
    margin: 0;
    padding: 0;
    box-sizing: border-box;
  }}

  html, body {{
    width: {CANVAS_WIDTH}px;
    background: rgb({BG_RGB[0]}, {BG_RGB[1]}, {BG_RGB[2]});
  }}

  .card {{
    width: 100%;
    border: 2px solid #d0d2da;
    background: rgb({BG_RGB[0]}, {BG_RGB[1]}, {BG_RGB[2]});
    padding: 56px 64px 48px;
  }}

  .text-block {{
    font-family: {font_family};
    font-size: {font_size}px;
    line-height: 1.75;
    color: #121218;
    white-space: pre-wrap;
    word-break: break-word;
    text-align: center;
  }}

  .caption {{
    margin-top: 28px;
    font-family: {font_family};
    font-size: 15px;
    color: #888898;
    text-align: center;
  }}
</style>
</head>
<body>
  <div class="card">
    <div class="text-block">{safe_text}</div>
    <div class="caption">Text to Image Bot 🇰🇭 · បំប្លែងអត្ថបទ​ ជា​រូបភាព</div>
  </div>
</body>
</html>"""


def _crop_bottom_whitespace(img: Image.Image, padding: int = 0) -> Image.Image:
    """
    Trim trailing rows that are all background color.
    Adds `padding` extra pixels below the last content row.
    """
    width, height = img.size
    pixels = img.load()

    last_row = 0
    for y in range(height - 1, -1, -1):
        # Sample every 8 pixels for speed
        is_bg = all(
            abs(pixels[x, y][0] - BG_RGB[0]) <= 6
            and abs(pixels[x, y][1] - BG_RGB[1]) <= 6
            and abs(pixels[x, y][2] - BG_RGB[2]) <= 6
            for x in range(0, width, 8)
        )
        if not is_bg:
            last_row = y
            break

    crop_y = min(last_row + padding, height)
    return img.crop((0, 0, width, crop_y))


def generate_image(text: str, font_b64: str, chromium_cmd: str) -> bytes:
    """
    Render *text* to a PNG using headless Chromium.
    Returns raw PNG bytes.
    """
    html_content = _build_html(text, font_b64)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        html_file = tmp / "page.html"
        png_file = tmp / "screenshot.png"

        html_file.write_text(html_content, encoding="utf-8")

        cmd = [
            chromium_cmd,
            *CHROMIUM_FLAGS,
            f"--window-size={CANVAS_WIDTH},{CANVAS_MAX_HEIGHT}",
            f"--screenshot={png_file}",
            f"file://{html_file}",
        ]

        proc = subprocess.run(cmd, capture_output=True, timeout=30)

        if proc.returncode != 0 or not png_file.exists():
            err = proc.stderr.decode(errors="replace")[:500]
            raise RuntimeError(f"Chromium exited {proc.returncode}: {err}")

        # Load the screenshot and crop whitespace at the bottom
        img = Image.open(png_file).convert("RGB")
        img = _crop_bottom_whitespace(img, padding=2)

        buf = BytesIO()
        img.save(buf, format="PNG", optimize=True)
        buf.seek(0)
        return buf.read()


# ---------------------------------------------------------------------------
# Bot handlers
# ---------------------------------------------------------------------------

dp = Dispatcher()

WELCOME_MSG = (
    "👋 សួស្ដី! Welcome to the <b>Text to Image Bot</b> 🇰🇭\n\n"
    "📌 <b>របៀបប្រើ / How to use:</b>\n"
    "• ផ្ញើសារណាមួយ → ទទួលបានរូបភាព PNG\n"
    "• Send any text message → get a PNG image\n\n"
    "✅ Supports:\n"
    "  – Khmer script (ខ្មែរ)\n"
    "  – Latin, numbers, emoji\n"
    "  – Multi-line text\n\n"
    "📏 Text limit: 2,000 characters\n\n"
    "Try it — just type anything! 🎨"
)

HELP_MSG = (
    "ℹ️ <b>Help / ជំនួយ</b>\n\n"
    "<b>Commands:</b>\n"
    "  /start – Welcome message\n"
    "  /help  – This help message\n\n"
    "<b>Usage:</b>\n"
    "Send any text (Khmer, English, or mixed) and the bot replies with "
    "a crisp PNG image rendered using a real browser engine.\n\n"
    "<b>Tips:</b>\n"
    "• Multi-line messages are preserved exactly.\n"
    "• Maximum 2,000 characters per message.\n\n"
    "<b>ចំណារ:</b>\n"
    "ផ្ញើអត្ថបទខ្មែរ ឬ អង់គ្លេស Bot នឹងបង្ហាញជារូបភាព PNG ច្បាស់លាស់!"
)

MAX_TEXT_LENGTH = 2000

# Pre-loaded at startup
_FONT_B64: str = ""
_CHROMIUM_CMD: str = ""


@dp.message(Command("start"))
async def cmd_start(message: Message) -> None:
    logger.info(f"User {message.from_user.id} issued /start")
    await message.answer(WELCOME_MSG, parse_mode=ParseMode.HTML)


@dp.message(Command("help"))
async def cmd_help(message: Message) -> None:
    logger.info(f"User {message.from_user.id} issued /help")
    await message.answer(HELP_MSG, parse_mode=ParseMode.HTML)


@dp.message(F.text)
async def handle_text(message: Message) -> None:
    text = message.text.strip()
    user_id = message.from_user.id
    logger.info(f"User {user_id} sent text ({len(text)} chars)")

    if not text:
        await message.reply("⚠️ Please send some text. / សូម​ផ្ញើ​អត្ថបទ​មួយ​ចំនួន។")
        return

    if len(text) > MAX_TEXT_LENGTH:
        await message.reply(
            f"⚠️ Text too long ({len(text):,} chars). "
            f"Maximum is {MAX_TEXT_LENGTH:,} characters.\n"
            f"អត្ថបទវែងពេក ({len(text):,} តួ)។ អតិបរមា {MAX_TEXT_LENGTH:,} តួ។"
        )
        return

    await message.bot.send_chat_action(message.chat.id, action="upload_photo")

    try:
        img_bytes = await asyncio.get_event_loop().run_in_executor(
            None, generate_image, text, _FONT_B64, _CHROMIUM_CMD
        )
    except Exception as exc:
        logger.error(f"Image generation failed for user {user_id}: {exc}", exc_info=True)
        await message.reply("❌ Sorry, something went wrong. Please try again.")
        return

    photo = BufferedInputFile(img_bytes, filename="text_image.png")
    caption = "🖼️ Text to Image Bot 🇰🇭 · បំប្លែងអត្ថបទ​ ជា​រូបភាព"

    try:
        await message.reply_photo(photo=photo, caption=caption)
        logger.info(f"Image sent to user {user_id} ({len(img_bytes):,} bytes)")
    except Exception as exc:
        logger.error(f"Failed to send photo to user {user_id}: {exc}", exc_info=True)
        await message.reply("❌ Failed to send image. Please try again later.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def main() -> None:
    global _FONT_B64, _CHROMIUM_CMD

    # --- Startup checks ---
    ensure_fonts()

    logger.info("Pre-loading font into memory…")
    _FONT_B64 = get_font_base64()
    if _FONT_B64:
        logger.info(f"Font loaded ({len(_FONT_B64):,} base64 chars)")
    else:
        logger.warning("No font file found — Khmer text may not render correctly!")

    _CHROMIUM_CMD = _find_chromium()
    # Quick smoke-test: verify chromium can print its version
    result = subprocess.run(
        [_CHROMIUM_CMD, "--version"],
        capture_output=True, timeout=10,
    )
    logger.info(f"Chromium check: {result.stdout.decode().strip()}")

    bot = Bot(token=BOT_TOKEN)
    logger.info("Bot is starting…")
    try:
        await dp.start_polling(bot, skip_updates=True)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
