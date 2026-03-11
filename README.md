# DOT Price Bot 🤖

A Telegram bot that automatically posts **Polkadot (DOT)** price updates with a rich image overlay — featuring live EUR, USD, BTC and ETH pairs, 24h change indicators, and the official Polkadot branding.

> Created by [@thewhiterabbitM](https://x.com/thewhiterabbitM)

---

## Features

- 📊 **Live prices** — EUR, USD, BTC, ETH pairs via CoinGecko (free, no API key required)
- 🖼️ **Image overlay** — prices rendered directly on a themed background with the official Polkadot logo
- 📈 / 📉 **Smart updates** — only posts when the price moves beyond a configurable threshold (default 0.5 %)
- 🌐 **Multilingual** — English and Italian, switchable via env var
- 🔁 **Auto retry** — CoinGecko API calls retry up to 3 times on failure
- ⚡ **On-demand command** — `/price` or `/prezzo` for an instant update
- 🛡️ **No duplicate posts** — startup message and hourly job share the same price cache

---

## Preview

| Bullish 📈 | Bearish 📉 |
|---|---|
| Green thumbs-up background | Red thumbs-down background |

---

## Requirements

- Python 3.10+
- A Telegram bot token (free, from [@BotFather](https://t.me/BotFather))
- The target chat / channel ID where the bot will post
- DejaVu Sans fonts (see [Font Setup](#font-setup))

---

## Installation

```bash
# 1. Clone the repository
git clone https://github.com/YOUR_USERNAME/dotbot.git
cd dotbot

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
cp .env.example .env
# Edit .env with your BOT_TOKEN and CHAT_ID

# 4. Run
python bot.py
```

---

## Configuration

All settings can be changed via environment variables (or a `.env` file loaded by your shell / process manager).

| Variable | Default | Description |
|---|---|---|
| `BOT_TOKEN` | — | **Required.** Telegram bot token from @BotFather |
| `CHAT_ID` | — | **Required.** Target chat or channel ID (e.g. `-1001234567890`) |
| `LANGUAGE` | `en` | Display language: `en` or `it` |
| `CHANGE_THRESHOLD` | `0.5` | Minimum % price move to trigger an automatic update |

### Getting your Chat ID

Add the bot to your channel as an administrator, post any message, then visit:
```
https://api.telegram.org/bot<BOT_TOKEN>/getUpdates
```
Look for the `"chat": {"id": ...}` field in the response.

---

## Font Setup

The bot uses **DejaVu Sans** for image rendering. It looks for fonts in this order:

1. `fonts/` subfolder inside the project directory ← **recommended for portability**
2. System fonts (Linux `/usr/share/fonts/truetype/dejavu/`, macOS `/Library/Fonts/`, Windows `C:\Windows\Fonts\`)

**To bundle fonts with the project (works on any OS):**

```
dotbot/
└── fonts/
    ├── DejaVuSans.ttf
    └── DejaVuSans-Bold.ttf
```

Download DejaVu fonts for free at [dejavu-fonts.github.io](https://dejavu-fonts.github.io/) or install via your package manager:

```bash
# Debian / Ubuntu
sudo apt install fonts-dejavu-core

# macOS
brew install font-dejavu

# Windows — download the zip from dejavu-fonts.github.io and copy the two .ttf files into fonts/
```

If no DejaVu font is found, the bot falls back to Pillow's built-in bitmap font (much smaller text — fonts are strongly recommended).

---

## Project Structure

```
dotbot/
├── bot.py              # Main bot code
├── requirements.txt    # Python dependencies
├── .env.example        # Environment variable template
├── fonts/              # (optional) Place DejaVuSans.ttf and DejaVuSans-Bold.ttf here
└── images/
    ├── green.png       # Background image for positive price change
    ├── red.png         # Background image for negative price change
    └── og.jpg          # Polkadot official logo (used as overlay)
```

---

## Commands

| Command | Description |
|---|---|
| `/start` | Welcome message with command list |
| `/help` | Same as `/start` |
| `/price` | Fetch and post the current DOT price |
| `/prezzo` | Same as `/price` (Italian alias) |

---

## Running as a Background Service

### Windows — Task Scheduler / NSSM

Use [NSSM](https://nssm.cc/) to run `python bot.py` as a Windows service, or create a Task Scheduler entry with "Run whether user is logged on or not".

### Linux — systemd

```ini
# /etc/systemd/system/dotbot.service
[Unit]
Description=DOT Price Telegram Bot
After=network.target

[Service]
WorkingDirectory=/path/to/dotbot
ExecStart=/usr/bin/python3 bot.py
EnvironmentFile=/path/to/dotbot/.env
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable dotbot
sudo systemctl start dotbot
sudo systemctl status dotbot
```

---

## Dependencies

| Package | Version | Purpose |
|---|---|---|
| `python-telegram-bot` | ≥ 20.0 | Telegram Bot API wrapper |
| `requests` | ≥ 2.28 | HTTP calls to CoinGecko |
| `Pillow` | ≥ 10.0 | Image generation and text overlay |

---

## License

MIT — free to use, modify and distribute.

---

> Made with ❤️ by [@thewhiterabbitM](https://x.com/thewhiterabbitM)
