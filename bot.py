import os
import time
import logging
from datetime import datetime
from io import BytesIO

import requests
from PIL import Image, ImageDraw, ImageFont
from telegram import Bot
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# ══════════════════════════════════════════════════════════════════════════════
#  CONFIGURATION  —  edit these or set via environment variables
# ══════════════════════════════════════════════════════════════════════════════
BOT_TOKEN        = os.getenv('BOT_TOKEN',  '8795496836:AAFzOOw3ZCJXYVCqeWhuouUjkyF-b7C9hVs')
CHAT_ID          = os.getenv('CHAT_ID',    '-1002417830755')
LANGUAGE         = os.getenv('LANGUAGE',   'en')   # 'it' | 'en'
CHANGE_THRESHOLD = float(os.getenv('CHANGE_THRESHOLD', '0.5'))  # % min to trigger

DOT_COINGECKO_ID = 'polkadot'
CURRENCIES       = ['eur', 'usd', 'btc', 'eth']
API_MAX_RETRIES  = 3
API_RETRY_DELAY  = 5   # seconds between retries

# Symbols safe for DejaVu (used in PIL image rendering)
CURRENCY_SYMBOLS = {
    'eur': '€', 'usd': '$',
    'btc': '',           # ₿ not in DejaVu; "BTC" label above is enough
    'eth': '\u039e',     # Ξ  Greek Xi — present in DejaVu
}

# Full Unicode symbols for Telegram HTML captions
CAPTION_SYMBOLS = {
    'eur': '€', 'usd': '$',
    'btc': '₿', 'eth': 'Ξ',
}

def _find_font(filename: str) -> str:
    """
    Locate a font file, checking in order:
      1. fonts/ subfolder alongside bot.py  (recommended: place DejaVu fonts here)
      2. Common Linux system paths
      3. macOS system paths
      4. Windows system paths
    Returns an empty string if not found (Pillow falls back to its built-in font).
    """
    _dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(_dir, 'fonts', filename),                           # bundled
        f"/usr/share/fonts/truetype/dejavu/{filename}",                  # Debian/Ubuntu
        f"/usr/local/share/fonts/{filename}",                            # custom Linux
        f"/Library/Fonts/{filename}",                                    # macOS
        os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', filename),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return ""

FONT_BOLD = _find_font("DejaVuSans-Bold.ttf")
FONT_REG  = _find_font("DejaVuSans.ttf")

# ── Brand colours (Polkadot official palette) ─────────────────────────────────
DOT_PINK   = (230,   0, 122, 255)
WHITE      = (255, 255, 255, 255)
LIGHT_GRAY = (195, 195, 205, 255)
DIM_GRAY   = (130, 130, 145, 255)
GREEN      = ( 80, 220, 110, 255)
RED        = (255,  75,  75, 255)

# ══════════════════════════════════════════════════════════════════════════════
#  TRANSLATIONS
# ══════════════════════════════════════════════════════════════════════════════
STRINGS: dict[str, dict[str, str]] = {
    'it': {
        'welcome_title':  '👋 <b>Benvenuto nel DOT Price Bot!</b>',
        'welcome_body':   (
            'Ricevo aggiornamenti automatici sul prezzo di <b>Polkadot (DOT)</b> '
            'ogni volta che il prezzo cambia in modo significativo.'
        ),
        'commands_hdr':   '📌 <b>Comandi disponibili:</b>',
        'cmd_price_desc': 'mostra il prezzo attuale',
        'cmd_help_desc':  'mostra questo messaggio',
        '24h_avg':        'media 24h',
        'caption_avg':    'media 24h',
        'updated_label':  'Aggiornato',
        'skip_log':       'Variazione sotto soglia (%.2f%% < %.2f%%), skip',
    },
    'en': {
        'welcome_title':  '👋 <b>Welcome to the DOT Price Bot!</b>',
        'welcome_body':   (
            'I send automatic updates on <b>Polkadot (DOT)</b> price '
            'whenever it moves significantly.'
        ),
        'commands_hdr':   '📌 <b>Available commands:</b>',
        'cmd_price_desc': 'show current price',
        'cmd_help_desc':  'show this message',
        '24h_avg':        '24h avg',
        'caption_avg':    '24h avg',
        'updated_label':  'Updated',
        'skip_log':       'Price change below threshold (%.2f%% < %.2f%%), skipping',
    },
}

def t(key: str, *args) -> str:
    """Return the translated string for the current LANGUAGE."""
    raw = STRINGS.get(LANGUAGE, STRINGS['it']).get(key, key)
    return raw % args if args else raw


def fmt_price(price: float, curr: str) -> str:
    """Format price with currency-appropriate decimal places."""
    sym = CURRENCY_SYMBOLS.get(curr, '')
    if curr == 'btc':
        return f"{sym}{price:.6f}"
    elif curr == 'eth':
        return f"{sym}{price:.4f}"
    else:
        return f"{sym}{price:.2f}"


# ══════════════════════════════════════════════════════════════════════════════
#  LOGGING
# ══════════════════════════════════════════════════════════════════════════════
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

last_prices: dict = {}


# ══════════════════════════════════════════════════════════════════════════════
#  API
# ══════════════════════════════════════════════════════════════════════════════
def get_dot_prices() -> dict | None:
    """Fetch DOT prices from CoinGecko with automatic retry."""
    url    = "https://api.coingecko.com/api/v3/simple/price"
    params = {
        'ids':               DOT_COINGECKO_ID,
        'vs_currencies':     ','.join(CURRENCIES),
        'include_24hr_change': 'true',
    }
    for attempt in range(1, API_MAX_RETRIES + 1):
        try:
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            result = {}
            for curr in CURRENCIES:
                price  = data[DOT_COINGECKO_ID].get(curr)
                change = data[DOT_COINGECKO_ID].get(f'{curr}_24h_change') or 0.0
                if price is not None:
                    result[curr] = {'price': price, 'change': change}
            return result or None
        except Exception as e:
            logger.warning(f"API attempt {attempt}/{API_MAX_RETRIES} failed: {e}")
            if attempt < API_MAX_RETRIES:
                time.sleep(API_RETRY_DELAY)
    logger.error("All API attempts failed")
    return None


# ══════════════════════════════════════════════════════════════════════════════
#  IMAGE GENERATION
# ══════════════════════════════════════════════════════════════════════════════
def _load_polkadot_logo(script_dir: str, target_w: int) -> Image.Image | None:
    """
    Load og.jpg, auto-crop to the logo area, make dark background transparent,
    scale to target_w and return an RGBA image.
    """
    try:
        og   = Image.open(os.path.join(script_dir, 'images', 'og.jpg')).convert('RGB')
        gray = og.convert('L')

        # Find bounding box of bright pixels (the white logo) — pure PIL
        thresh = gray.point(lambda x: 255 if x > 80 else 0)
        bbox   = thresh.getbbox()   # (left, upper, right, lower) of non-black area
        if bbox is None:
            return None
        pad  = max(20, int(min(og.width, og.height) * 0.015))
        logo = og.crop((
            max(0, bbox[0] - pad), max(0, bbox[1] - pad),
            min(og.width,  bbox[2] + pad), min(og.height, bbox[3] + pad)
        ))

        # Scale to target width
        target_h = int(target_w * logo.height / logo.width)
        logo     = logo.resize((target_w, target_h), Image.LANCZOS)

        # Make dark background transparent: luminance → alpha — pure PIL
        logo_gray = logo.convert('L').point(lambda x: min(int(x * 2.2), 255))
        logo_rgba = logo.convert('RGBA')
        logo_rgba.putalpha(logo_gray)
        return logo_rgba
    except Exception as e:
        logger.warning(f"Could not load Polkadot logo: {e}")
        return None


def _gradient_overlay(W: int, H: int) -> Image.Image:
    """
    Vertical gradient: dark at the top (where text lives),
    semi-transparent at the bottom (person stays visible).
    """
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw    = ImageDraw.Draw(overlay)

    split1 = int(H * 0.62)   # fully dark until here
    split2 = int(H * 0.80)   # gradient ends here

    for y in range(H):
        if y <= split1:
            alpha = 182
        elif y <= split2:
            progress = (y - split1) / (split2 - split1)
            alpha    = int(182 - progress * 117)
        else:
            alpha = 65
        draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))

    return overlay


def _load_fonts(s: float) -> dict:
    try:
        return {
            'tiny':      ImageFont.truetype(FONT_REG,  int(22 * s)),
            'small':     ImageFont.truetype(FONT_REG,  int(28 * s)),
            'label':     ImageFont.truetype(FONT_REG,  int(26 * s)),
            'med':       ImageFont.truetype(FONT_BOLD, int(36 * s)),
            'large':     ImageFont.truetype(FONT_BOLD, int(54 * s)),
            'col_price': ImageFont.truetype(FONT_BOLD, int(36 * s)),
            'col_chng':  ImageFont.truetype(FONT_BOLD, int(26 * s)),
            'huge':      ImageFont.truetype(FONT_BOLD, int(104 * s)),
        }
    except Exception as e:
        logger.warning(f"Font load failed, using default: {e}")
        d = ImageFont.load_default()
        return {k: d for k in ['tiny', 'small', 'label', 'med', 'large', 'col_price', 'col_chng', 'huge']}


def build_image(prices: dict, avg_change: float) -> BytesIO:
    """Render price data on top of the themed background image."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    bg_name    = "green.png" if avg_change >= 0 else "red.png"
    bg_path    = os.path.join(script_dir, 'images', bg_name)

    img = Image.open(bg_path).convert("RGBA")
    W, H = img.size
    s    = H / 1024

    # Apply gradient overlay
    img = Image.alpha_composite(img, _gradient_overlay(W, H))
    draw = ImageDraw.Draw(img)
    f    = _load_fonts(s)

    cx          = W // 2
    lm          = int(W * 0.10)   # left/right margin for separators
    trend_col   = GREEN if avg_change >= 0 else RED
    trend_arrow = "\u25b2" if avg_change >= 0 else "\u25bc"   # ▲ / ▼
    sign        = "+" if avg_change >= 0 else ""

    # ── Pink accent bar at very top ───────────────────────────────────────────
    draw.rectangle([(0, 0), (W, int(7 * s))], fill=DOT_PINK)

    # ── Polkadot logo (og.jpg, white transparent) ─────────────────────────────
    logo_target_w = int(W * 0.28)
    logo          = _load_polkadot_logo(script_dir, logo_target_w)
    logo_h        = 0
    if logo:
        logo_x = (W - logo.width) // 2
        logo_y = int(18 * s)
        img.paste(logo, (logo_x, logo_y), logo)
        logo_h = logo.height + int(14 * s)
        draw = ImageDraw.Draw(img)   # refresh draw after paste

    # ── DOT ticker badge ──────────────────────────────────────────────────────
    y = int(18 * s) + logo_h
    if not logo:
        draw.text((cx, y), "POLKADOT  (DOT)", font=f['med'], fill=DOT_PINK, anchor="mt")
        y += int(f['med'].size * 1.3)

    # ── Main price — USD (large centrepiece) ──────────────────────────────────
    usd_price = prices.get('usd', {}).get('price', 0.0)
    draw.text((cx, y), f"${usd_price:.2f}", font=f['huge'], fill=WHITE, anchor="mt")
    y += int(f['huge'].size * 1.05)

    # ── 24h change ────────────────────────────────────────────────────────────
    draw.text((cx, y),
              f"{trend_arrow}  {sign}{avg_change:.2f}%",
              font=f['large'], fill=trend_col, anchor="mt")
    y += int(f['large'].size * 1.10)
    draw.text((cx, y), t('24h_avg'), font=f['small'], fill=DIM_GRAY, anchor="mt")
    y += int(f['small'].size * 1.6)

    # ── Pink separator ────────────────────────────────────────────────────────
    draw.line([(lm, y), (W - lm, y)], fill=(230, 0, 122, 200), width=max(1, int(2 * s)))
    y += int(28 * s)

    # ── Single 4-column row (all pairs) ──────────────────────────────────────
    col6_xs   = [int(W * p) for p in (0.125, 0.375, 0.625, 0.875)]
    y_curr    = y
    y_price_g = y + int(30 * s)
    y_chng_g  = y + int(76 * s)

    for i, curr in enumerate(CURRENCIES):
        if curr not in prices:
            continue
        p      = prices[curr]
        ch     = p['change']
        ch_str = f"+{ch:.2f}%" if ch >= 0 else f"{ch:.2f}%"
        ch_col = GREEN if ch >= 0 else RED
        cx_col = col6_xs[i]

        draw.text((cx_col, y_curr),    curr.upper(),                font=f['label'],     fill=LIGHT_GRAY, anchor="mt")
        draw.text((cx_col, y_price_g), fmt_price(p['price'], curr), font=f['col_price'], fill=WHITE,      anchor="mt")
        draw.text((cx_col, y_chng_g),  ch_str,                      font=f['col_chng'],  fill=ch_col,     anchor="mt")

    y = y_chng_g + int(f['col_chng'].size * 1.5)

    # ── Gray separator ────────────────────────────────────────────────────────
    draw.line([(lm, y), (W - lm, y)], fill=(150, 150, 165, 180), width=1)
    y += int(20 * s)

    # ── Timestamp ─────────────────────────────────────────────────────────────
    now_str = datetime.now().strftime("%d/%m/%Y   %H:%M")
    draw.text((cx, y), now_str, font=f['small'], fill=DIM_GRAY, anchor="mt")

    # ── Creator credit (bottom) ───────────────────────────────────────────────
    draw.text(
        (cx, H - int(22 * s)),
        "by @thewhiterabbitM  \u00b7  x.com/thewhiterabbitM",
        font=f['tiny'], fill=(115, 115, 130, 210), anchor="mb"
    )

    buf = BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=92)
    buf.seek(0)
    return buf


# ══════════════════════════════════════════════════════════════════════════════
#  TEXT CAPTION  (shown below the photo in Telegram)
# ══════════════════════════════════════════════════════════════════════════════
def format_caption(prices: dict, avg_change: float) -> str:
    sign  = "+" if avg_change >= 0 else ""
    emoji = "\U0001f4c8" if avg_change >= 0 else "\U0001f4c9"   # 📈 📉
    lines = ["\u2b21 <b>Polkadot (DOT)</b>", ""]

    for curr in CURRENCIES:
        if curr not in prices:
            continue
        p      = prices[curr]
        sym    = CAPTION_SYMBOLS.get(curr, '')
        ch     = p['change']
        ch_str = f"+{ch:.2f}%" if ch >= 0 else f"{ch:.2f}%"
        # Use full-unicode symbols only in caption (Telegram renders them fine)
        price_str = (
            f"₿{p['price']:.6f}" if curr == 'btc' else
            f"Ξ{p['price']:.4f}" if curr == 'eth' else
            f"{sym}{p['price']:.2f}"
        )
        lines.append(
            f"{sym} <b>DOT/{curr.upper()}</b>  "
            f"{price_str}  "
            f"<i>({ch_str})</i>"
        )

    lines += [
        "",
        f"{emoji} <b>{sign}{avg_change:.2f}%</b> ({t('caption_avg')})",
        f"\U0001f550 {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        "",
        f"<i>by <a href='https://x.com/thewhiterabbitM'>@thewhiterabbitM</a></i>",
    ]
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════════
#  CORE SENDER
# ══════════════════════════════════════════════════════════════════════════════
async def send_update(chat_id: str, prices: dict | None = None) -> bool:
    """Fetch prices (if needed), build image and caption, send to Telegram."""
    if prices is None:
        prices = get_dot_prices()
    if not prices:
        logger.error("No price data — update skipped")
        return False

    avg_change = sum(p['change'] for p in prices.values()) / len(prices)
    caption    = format_caption(prices, avg_change)

    try:
        img_buf = build_image(prices, avg_change)
    except Exception as e:
        logger.error(f"Image generation failed: {e}")
        img_buf = None

    bot = Bot(token=BOT_TOKEN)
    try:
        if img_buf:
            await bot.send_photo(
                chat_id=chat_id,
                photo=img_buf,
                caption=caption,
                parse_mode='HTML'
            )
        else:
            await bot.send_message(
                chat_id=chat_id,
                text=caption,
                parse_mode='HTML'
            )
        logger.info(f"Update sent → {chat_id}")
        return True
    except Exception as e:
        logger.error(f"Telegram error: {e}")
        return False


# ══════════════════════════════════════════════════════════════════════════════
#  COMMANDS
# ══════════════════════════════════════════════════════════════════════════════
async def cmd_start(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        f"{t('welcome_title')}\n\n"
        f"{t('welcome_body')}\n\n"
        f"{t('commands_hdr')}\n"
        f"  /price \u2014 {t('cmd_price_desc')}\n"
        f"  /prezzo \u2014 {t('cmd_price_desc')}\n"
        f"  /help \u2014 {t('cmd_help_desc')}\n\n"
        f"<i>by <a href='https://x.com/thewhiterabbitM'>@thewhiterabbitM</a></i>"
    )
    await update.message.reply_text(text, parse_mode='HTML')


async def cmd_help(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await cmd_start(update, context)


async def cmd_price(update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_update(update.effective_chat.id)


# ══════════════════════════════════════════════════════════════════════════════
#  SCHEDULED JOBS
# ══════════════════════════════════════════════════════════════════════════════
async def post_initial_price(application) -> None:
    """
    Send the first update on startup and populate last_prices so the
    hourly job (running 10 s later) won't send a duplicate.
    """
    global last_prices
    prices = get_dot_prices()
    if prices:
        # Populate cache BEFORE sending so hourly_job sees it immediately
        last_prices = {curr: p['price'] for curr, p in prices.items()}
        await send_update(CHAT_ID, prices)


async def hourly_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send an update only when price moved beyond CHANGE_THRESHOLD."""
    global last_prices

    prices = get_dot_prices()
    if not prices:
        logger.error("Hourly job: failed to fetch prices")
        return

    eur_price = prices.get('eur', {}).get('price')
    last_eur  = last_prices.get('eur')

    if last_eur and eur_price is not None:
        pct = abs(eur_price - last_eur) / last_eur * 100
        if pct < CHANGE_THRESHOLD:
            logger.info(t('skip_log', pct, CHANGE_THRESHOLD))
            return

    last_prices = {curr: p['price'] for curr, p in prices.items()}
    await send_update(CHAT_ID, prices)


# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════
def main() -> None:
    logger.info(f"DOT Price Bot starting  [lang={LANGUAGE}, threshold={CHANGE_THRESHOLD}%]")

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start",  cmd_start))
    app.add_handler(CommandHandler("help",   cmd_help))
    app.add_handler(CommandHandler("price",  cmd_price))
    app.add_handler(CommandHandler("prezzo", cmd_price))

    jq = app.job_queue
    jq.run_once(post_initial_price, 0)
    jq.run_repeating(hourly_job, interval=3600, first=10)

    app.run_polling(drop_pending_updates=True)


if __name__ == '__main__':
    main()
