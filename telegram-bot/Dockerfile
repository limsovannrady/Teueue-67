# ── Stage 1: Python dependencies ─────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# ── Stage 2: Runtime image ────────────────────────────────────────────────────
FROM python:3.11-slim

# ── System packages ───────────────────────────────────────────────────────────
# chromium          – headless browser for Khmer text rendering
# fonts-noto        – Noto Sans family (broad Unicode coverage)
# fonts-noto-cjk    – Noto CJK (includes Khmer glyphs as fallback)
# ca-certificates   – HTTPS for Telegram API calls
# wget              – font download fallback (if GitHub changes URL)
RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    fonts-noto \
    fonts-noto-cjk \
    ca-certificates \
    wget \
    && rm -rf /var/lib/apt/lists/*

# ── Python packages from builder ──────────────────────────────────────────────
COPY --from=builder /root/.local /root/.local
ENV PATH=/root/.local/bin:$PATH

WORKDIR /app

# ── Application source ────────────────────────────────────────────────────────
COPY . .

# ── Font pre-download (embedded in image → no runtime network dependency) ─────
RUN mkdir -p fonts && python - <<'PY'
import urllib.request, pathlib, sys

FONTS = {
    "fonts/NotoSansKhmer-Regular.ttf": (
        "https://github.com/google/fonts/raw/main/ofl/notosanskhmer/"
        "NotoSansKhmer%5Bwdth%2Cwght%5D.ttf"
    ),
    "fonts/NotoSans-Regular.ttf": (
        "https://github.com/google/fonts/raw/main/ofl/notosans/"
        "NotoSans%5Bwdth%2Cwght%5D.ttf"
    ),
}
for dest, url in FONTS.items():
    p = pathlib.Path(dest)
    if p.exists():
        print(f"  skip (exists): {dest}")
        continue
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        p.write_bytes(data)
        print(f"  downloaded {dest} ({len(data):,} bytes)")
    except Exception as e:
        print(f"  WARNING: could not download {dest}: {e}", file=sys.stderr)
PY

# ── Smoke-test: verify chromium runs ─────────────────────────────────────────
RUN chromium --version

# ── Runtime configuration ─────────────────────────────────────────────────────
# CHROMIUM_CMD is auto-detected by bot.py (chromium-browser → chromium → …)
# BOT_TOKEN must be injected at runtime via Render environment variable.
ENV PYTHONUNBUFFERED=1

CMD ["python", "bot.py"]
