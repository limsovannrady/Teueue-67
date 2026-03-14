# 🇰🇭 Text to Image Telegram Bot · បំប្លែងអត្ថបទ​ ជា​រូបភាព

A production-ready Telegram bot that converts any text — including **full Khmer script (ខ្មែរ)** — into a high-quality PNG image.

---

## Features · លក្ខណៈ

- ✅ Renders **Khmer script** perfectly using Noto Sans Khmer font
- ✅ Supports **mixed Khmer + English** in the same message
- ✅ Preserves **line breaks and spacing** exactly as typed
- ✅ Auto-adjusts font size for long text
- ✅ Dynamic canvas size (800×600 → 1200×2000)
- ✅ Clean white background, deep black text
- ✅ `/start` and `/help` commands with Khmer + English
- ✅ Built with **aiogram 3.x** (async) and **Pillow**
- ✅ Font auto-downloads on first run

---

## English Setup Guide

### Step 1 — Get a Telegram Bot Token

1. Open Telegram and search for **@BotFather**
2. Send `/newbot`
3. Choose a name (e.g. `My Text Bot`)
4. Choose a username ending in `bot` (e.g. `my_text_to_image_bot`)
5. BotFather will send you a token like `123456789:ABCdef...`
6. Copy that token — you'll need it in Step 3.

### Step 2 — Install Python dependencies

Make sure you have **Python 3.10+** installed, then:

```bash
cd telegram-bot
pip install -r requirements.txt
```

### Step 3 — Configure the bot

```bash
cp .env.example .env
```

Open `.env` in a text editor and paste your token:

```
BOT_TOKEN=123456789:ABCdef...
```

### Step 4 — Run the bot

```bash
python bot.py
```

The bot will:
1. Automatically download the Noto Sans Khmer font (first run only)
2. Start polling for messages
3. Log all activity to the console

Send any Telegram message to your bot — you'll receive a PNG image back!

---

### Deploy on Render (Docker — recommended)

This project includes a `Dockerfile` and a `render.yaml` blueprint for one-click Docker deployment.

1. Push your code to a **GitHub repository** (push only the `telegram-bot/` folder as the repo root, or the full monorepo)
2. Go to [render.com](https://render.com) and sign up for free
3. Click **New → Blueprint** and connect your GitHub repo
   - Render will automatically read `render.yaml` and create the Background Worker
4. In the Render dashboard, set the secret environment variable:
   - Key: `BOT_TOKEN`
   - Value: your token from BotFather
5. Click **Deploy**

**Why Docker?** The bot uses headless Chromium to render Khmer text correctly. The `Dockerfile` installs Chromium, Noto fonts, and pre-downloads the Khmer font — so everything is self-contained.

> Render's **Starter plan** (free) is sufficient for a polling bot.

---

## ការណែនាំជាភាសាខ្មែរ

### ជំហានទី ១ — ទទួលបាន Token Bot Telegram

1. បើក Telegram ហើយស្វែងរក **@BotFather**
2. ផ្ញើ `/newbot`
3. ជ្រើសឈ្មោះ (ឧទាហរណ៍: `My Text Bot`)
4. ជ្រើស username ដែលបញ្ចប់ដោយ `bot` (ឧ: `my_text_bot`)
5. BotFather នឹងផ្ញើ token មកអ្នក ដូចជា `123456789:ABCdef...`
6. ចម្លង token នោះ — អ្នកនឹងត្រូវការវានៅជំហានទី ៣

### ជំហានទី ២ — ដំឡើងបណ្ណាល័យ Python

ត្រូវប្រាកដថាអ្នកមាន **Python 3.10+** ហើយបន្ទាប់មក:

```bash
cd telegram-bot
pip install -r requirements.txt
```

### ជំហានទី ៣ — កំណត់ Bot

```bash
cp .env.example .env
```

បើក `.env` ហើយបញ្ចូល token របស់អ្នក:

```
BOT_TOKEN=123456789:ABCdef...
```

### ជំហានទី ៤ — ដំណើរការ Bot

```bash
python bot.py
```

Bot នឹង:
1. ទាញយក font Noto Sans Khmer ដោយស្វ័យប្រវត្តិ (តែលើកដំបូង)
2. ចាប់ផ្ដើមស្ទាបអង្អែលសារ
3. កត់ត្រាសកម្មភាពទៅ console

ផ្ញើសារ Telegram ណាមួយទៅ Bot របស់អ្នក — អ្នកនឹងទទួលបានរូបភាព PNG!

### ដាក់ deploy នៅ Render (ឥតគិតថ្លៃ)

1. Push code ទៅ **GitHub repository**
2. ចូល [render.com](https://render.com) ហើយចុះឈ្មោះឥតគិតថ្លៃ
3. ចុច **New → Background Worker**
4. ភ្ជាប់ GitHub repo របស់អ្នក
5. កំណត់:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python bot.py`
6. បន្ថែម environment variable:
   - Key: `BOT_TOKEN`
   - Value: token របស់អ្នក
7. ចុច **Deploy**

---

## Project Structure · រចនាសម្ព័ន្ធ

```
telegram-bot/
├── bot.py              # Main bot code
├── requirements.txt    # Python dependencies
├── .env.example        # Environment variable template
├── .env                # Your secrets (do NOT commit)
├── README.md           # This file
├── fonts/              # Auto-downloaded fonts
│   └── NotoSansKhmer-Regular.ttf
└── temp_images/        # Temporary image storage (auto-managed)
```

---

## Tech Stack

| Component | Library |
|-----------|---------|
| Telegram bot framework | aiogram 3.x (async) |
| Image generation | Pillow (PIL) |
| Font | Noto Sans Khmer (Google Fonts) |
| Config | python-dotenv |
| Python version | 3.10+ |

---

## License

MIT — free to use, modify, and distribute.
