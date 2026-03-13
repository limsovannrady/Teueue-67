"""
Telegram Text-to-Image Bot
Supports full Khmer script (អក្សរខ្មែរ) and any Unicode text.
Uses aiogram 3.x (async) + Pillow for image generation.
"""

import asyncio
import logging
import os
import sys
import textwrap
import urllib.request
from io import BytesIO
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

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

# Primary font: Noto Sans Khmer (supports Khmer + Latin)
FONT_FILENAME = "NotoSansKhmer-Regular.ttf"
FONT_PATH = FONTS_DIR / FONT_FILENAME

# GitHub raw URL for Noto Sans Khmer (Google Fonts)
FONT_DOWNLOAD_URL = (
    "https://github.com/google/fonts/raw/main/ofl/notosanskhmer/"
    "NotoSansKhmer%5Bwdth%2Cwght%5D.ttf"
)

# Fallback: Noto Sans (covers Latin + many scripts, no Khmer glyphs)
FALLBACK_FONT_FILENAME = "NotoSans-Regular.ttf"
FALLBACK_FONT_PATH = FONTS_DIR / FALLBACK_FONT_FILENAME
FALLBACK_FONT_URL = (
    "https://github.com/google/fonts/raw/main/ofl/notosans/"
    "NotoSans%5Bwdth%2Cwght%5D.ttf"
)


def download_font(url: str, dest: Path) -> bool:
    """Download a font file from a URL. Returns True on success."""
    try:
        logger.info(f"Downloading font from {url} → {dest}")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as response:
            data = response.read()
        dest.write_bytes(data)
        logger.info(f"Font saved: {dest} ({len(data):,} bytes)")
        return True
    except Exception as exc:
        logger.warning(f"Failed to download font from {url}: {exc}")
        return False


def ensure_fonts() -> None:
    """Make sure at least one usable font exists locally."""
    if not FONT_PATH.exists():
        ok = download_font(FONT_DOWNLOAD_URL, FONT_PATH)
        if not ok:
            logger.warning("Primary font download failed; trying fallback.")

    if not FALLBACK_FONT_PATH.exists():
        download_font(FALLBACK_FONT_URL, FALLBACK_FONT_PATH)


def get_font(size: int) -> ImageFont.FreeTypeFont:
    """Return the best available font at the requested size."""
    for path in [FONT_PATH, FALLBACK_FONT_PATH]:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=size)
            except Exception as exc:
                logger.warning(f"Could not load font {path}: {exc}")
    logger.warning("No custom font available; using Pillow default.")
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Image generation
# ---------------------------------------------------------------------------

# Canvas constraints
MIN_WIDTH = 800
MAX_WIDTH = 1200
MIN_HEIGHT = 600
MAX_HEIGHT = 2000

PADDING = 60           # pixels around text
FONT_SIZE_BASE = 42    # starting font size
FONT_SIZE_MIN = 20     # smallest acceptable font
LINE_SPACING = 1.35    # multiplier for line height

BG_COLOR = (250, 250, 252)          # very light gray-white
BORDER_COLOR = (220, 222, 228)      # subtle light gray border
TEXT_COLOR = (18, 18, 24)           # near-black
CAPTION_COLOR = (120, 120, 140)     # muted gray for caption


def measure_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont):
    """Return (width, height) of rendered text including descenders."""
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def wrap_lines(text: str, draw: ImageDraw.ImageDraw, font, max_width: int) -> list[str]:
    """
    Wrap lines so each one fits within max_width pixels.
    Preserves the user's own line breaks.
    """
    result = []
    for raw_line in text.splitlines():
        if not raw_line.strip():
            result.append("")
            continue
        w, _ = measure_text(draw, raw_line, font)
        if w <= max_width:
            result.append(raw_line)
            continue
        # Binary-search for the correct wrap width in characters
        # (works for both Latin and Khmer because PIL measures pixels)
        words = list(raw_line)  # character-by-character split for Khmer
        # Try word-level split first (Latin-friendly)
        word_split = raw_line.split()
        if len(word_split) > 1:
            # Standard word-wrap
            wrapped = textwrap.wrap(raw_line, width=80)
            for seg in wrapped:
                w2, _ = measure_text(draw, seg, font)
                if w2 <= max_width:
                    result.append(seg)
                else:
                    # Still too wide – force character wrap
                    result.extend(_char_wrap(draw, seg, font, max_width))
        else:
            result.extend(_char_wrap(draw, raw_line, font, max_width))
    return result


def _char_wrap(draw, text: str, font, max_width: int) -> list[str]:
    """Wrap a single run of text character-by-character."""
    lines = []
    current = ""
    for ch in text:
        candidate = current + ch
        w, _ = measure_text(draw, candidate, font)
        if w > max_width and current:
            lines.append(current)
            current = ch
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def generate_image(text: str) -> bytes:
    """
    Render *text* onto a PNG image and return the raw bytes.
    Font size auto-adjusts so everything fits within the canvas.
    """
    # --- Step 1: find a font size that fits ---
    font_size = FONT_SIZE_BASE
    font = get_font(font_size)

    # We need a temporary draw surface to measure text
    probe_img = Image.new("RGB", (MAX_WIDTH, MAX_HEIGHT), BG_COLOR)
    draw = ImageDraw.Draw(probe_img)

    usable_width = MAX_WIDTH - 2 * PADDING

    while font_size >= FONT_SIZE_MIN:
        font = get_font(font_size)
        lines = wrap_lines(text, draw, font, usable_width)
        line_h = int(font_size * LINE_SPACING)
        total_text_h = len(lines) * line_h
        total_h = total_text_h + 2 * PADDING + 40  # 40 for caption

        if total_h <= MAX_HEIGHT:
            break
        font_size -= 2  # shrink and retry

    # --- Step 2: compute final canvas size ---
    lines = wrap_lines(text, draw, font, usable_width)
    line_h = int(font_size * LINE_SPACING)

    # Actual width = widest line
    max_line_w = max(
        (measure_text(draw, ln, font)[0] for ln in lines if ln),
        default=0,
    )
    canvas_w = max(MIN_WIDTH, min(MAX_WIDTH, max_line_w + 2 * PADDING))
    total_text_h = len(lines) * line_h
    caption_h = 36  # space for caption text
    canvas_h = max(MIN_HEIGHT, min(MAX_HEIGHT, total_text_h + 2 * PADDING + caption_h))

    # --- Step 3: draw ---
    img = Image.new("RGB", (canvas_w, canvas_h), BG_COLOR)
    draw = ImageDraw.Draw(img)

    # Border
    draw.rectangle(
        [2, 2, canvas_w - 3, canvas_h - 3],
        outline=BORDER_COLOR,
        width=2,
    )

    # Center text block vertically (above caption area)
    text_area_h = canvas_h - caption_h - PADDING // 2
    text_block_h = total_text_h
    y_start = max(PADDING, (text_area_h - text_block_h) // 2)

    for line in lines:
        if line:
            lw, _ = measure_text(draw, line, font)
        else:
            lw = 0
        x = (canvas_w - lw) // 2  # center horizontally
        draw.text((x, y_start), line, font=font, fill=TEXT_COLOR)
        y_start += line_h

    # Caption
    caption_text = "Text to Image Bot 🇰🇭 · បំប្លែងអត្ថបទ​ ជា​រូបភាព"
    caption_font = get_font(max(14, font_size // 3))
    cap_w, cap_h = measure_text(draw, caption_text, caption_font)
    cap_x = (canvas_w - cap_w) // 2
    cap_y = canvas_h - cap_h - 10
    draw.text((cap_x, cap_y), caption_text, font=caption_font, fill=CAPTION_COLOR)

    # Serialize to bytes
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
    "Send any text (Khmer, English, or mixed) and the bot will reply with a PNG image "
    "containing your text rendered with a Khmer-compatible font.\n\n"
    "<b>Tips:</b>\n"
    "• Multi-line messages are preserved as-is.\n"
    "• Very long text is auto-wrapped and the font size is reduced if needed.\n"
    "• Maximum 2,000 characters per message.\n\n"
    "<b>ចំណារ:</b>\n"
    "ផ្ញើអត្ថបទខ្មែរ ឬ អង់គ្លេស ហើយ Bot នឹងបង្ហាញជារូបភាព PNG ដែលមានអត្ថបទច្បាស់លាស់។"
)

MAX_TEXT_LENGTH = 2000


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
            f"⚠️ Text is too long ({len(text):,} chars). "
            f"Maximum is {MAX_TEXT_LENGTH:,} characters.\n"
            f"អត្ថបទវែងពេក ({len(text):,} តួ)។ អតិបរមា {MAX_TEXT_LENGTH:,} តួ។"
        )
        return

    # Show typing indicator
    await message.bot.send_chat_action(message.chat.id, action="upload_photo")

    try:
        img_bytes = await asyncio.get_event_loop().run_in_executor(
            None, generate_image, text
        )
    except Exception as exc:
        logger.error(f"Image generation failed for user {user_id}: {exc}", exc_info=True)
        await message.reply(
            "❌ Sorry, something went wrong while generating your image. Please try again."
        )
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
    ensure_fonts()
    bot = Bot(token=BOT_TOKEN)
    logger.info("Bot is starting…")
    try:
        await dp.start_polling(bot, skip_updates=True)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
