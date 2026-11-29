"""MARKETPULSE — Instagram Content Studio (4:5 Feed + 9:16 Story + One-Tap Copy Caption).

Telegram bot (@MarketpulseZK_bot) orqali to'g'ridan-to'g'ri admin shaxsiy chatiga (ADMIN_CHAT_ID)
Instagram uchun tayyor:
  1. 4:5 Feed Post (1080x1350) — brend ramka, sarlavha, @marketpulse_world
  2. 9:16 Story (1080x1920) — xavfsiz chegaralar, asosiy fikrlar kartasi, Telegram CTA
  3. 1 marta bosib nusxalanadigan tayyor Instagram izohi + trend hashtaglar
yuboradi. Hech qanday Meta API yoki ban xavfisiz, 100% sifat nazorati bilan!
"""
import html
import io
import json
import logging
import os
import re
from datetime import datetime

import requests
from PIL import Image, ImageDraw, ImageFilter

from config import TASHKENT, TELEGRAM_BOT_TOKEN
from images import _font, _wrap
from uz_alphabet import to_new_uzbek

log = logging.getLogger("instagram_studio")

API = "https://api.telegram.org/bot{token}/{method}"
DEFAULT_ADMIN_CHAT_ID = "624921034"
IG_HANDLE = "@marketpulse_world"

DEFAULT_HASHTAGS = (
    "#MarketPulse #moliya #investitsiya #treyding #aksiyalar "
    "#fondbozori #kripto #oltin #uzbekistan #toshkent #biznes"
)

# Pillow TTF shriftlari rangli emojilarni chiza olmaydi — rasm matnidan emojilarni tozalaymiz
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0000FE00-\U0000FE0F"
    "\U0000200D"
    "]+",
    flags=re.UNICODE,
)


def get_admin_chat_id() -> str:
    return os.getenv("ADMIN_CHAT_ID", DEFAULT_ADMIN_CHAT_ID).strip()


def is_enabled() -> bool:
    val = os.getenv("IG_STUDIO_ENABLED", "true").strip().lower()
    return val not in ("0", "false", "no", "off") and bool(TELEGRAM_BOT_TOKEN and get_admin_chat_id())


def _strip_html(raw: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", raw or "", flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text).strip()


def _clean_for_canvas(text: str) -> str:
    s = _EMOJI_RE.sub("", text or "")
    s = re.sub(r"\s+", " ", s).strip(" |•—:-")
    return to_new_uzbek(s)


def _detect_category(upper_text: str) -> tuple[str, tuple[int, int, int]]:
    """Post turiga qarab kategoriya nishoni va aksent rangini tanlaydi."""
    rules = [
        (("STOCKS HEATMAP", "HEATMAP"), "HAFTALIK HEATMAP", (0, 212, 255)),
        (("TEXNIK TAHLIL", "CANDLESTICK"), "TEXNIK GRAFIK", (0, 212, 255)),
        (("FEAR & GREED", "FEAR &AMP; GREED", "QÖRQUV"), "BOZOR KAYFIYATI", (255, 195, 0)),
        (("GIGANTLAR DUELLI", " VS "), "GIGANTLAR DUELLI", (255, 145, 0)),
        (("IQTISODIY TAQVIM",), "IQTISODIY TAQVIM", (0, 200, 150)),
        (("ÇORAKLIK HISOBOT", "CHORAKLIK HISOBOT", "HISOBOT NATIJASI"), "EARNINGS RADAR", (255, 195, 0)),
        (("FED STAVKA", "YIELD CURVE"), "FED RADARI", (0, 212, 255)),
        (("ÖZBEKISTON MOLIYA", "MARKAZIY BANK"), "ÖZBEKISTON PULSI", (0, 200, 150)),
        (("AKADEMIYA", "OLTIN DARSLAR", "MOLIYA AKADEMIYASI"), "MOLIYA AKADEMIYASI", (255, 195, 0)),
        (("OYLIK KATTA",), "OYLIK SARHISOB", (255, 195, 0)),
        (("52-WEEK", "UNUSUAL VOLUME", "ANOMALIYA"), "BOZOR SIGNALI", (0, 212, 255)),
    ]
    for keys, label, color in rules:
        if any(k in upper_text for k in keys):
            return label, color
    return "BOZOR TAHLILI", (0, 212, 255)


def _extract_parts(html_text: str) -> tuple[str, str, list[str], tuple[int, int, int]]:
    """Telegram HTML postidan (category, headline, bullets, accent_color) ajratib oladi."""
    plain = _strip_html(html_text)
    category, accent = _detect_category(plain.upper())

    raw_lines = [ln.strip() for ln in plain.splitlines() if ln.strip()]
    filtered = []
    for ln in raw_lines:
        low = ln.lower()
        if low.startswith("manba:") or "marketpulse | @" in low or low == "@marketpulsezk":
            continue
        if ln.startswith("#") and len(ln.split()) <= 6:
            continue
        filtered.append(ln)

    headline = _clean_for_canvas(filtered[0]) if filtered else "MARKETPULSE BOZOR TAHLILI"
    if len(headline) > 88:
        headline = headline[:85].rsplit(" ", 1)[0] + "..."

    bullets = []
    for ln in filtered[1:]:
        cleaned = _clean_for_canvas(ln)
        if len(cleaned) < 12:
            continue
        if len(cleaned) > 105:
            cleaned = cleaned[:102].rsplit(" ", 1)[0] + "..."
        bullets.append(cleaned)
        if len(bullets) >= 3:
            break

    return category, headline, bullets, accent


def format_instagram_caption(html_text: str, kind: str = "FEED") -> str:
    """Instagram uchun kuchli viral hook, jalb qiluvchi savol va trend hashtaglar bilan tayyor izoh."""
    plain = _strip_html(html_text)
    plain = re.sub(r"📊\s*MARKETPULSE\s*\|\s*@MarketPulseZK", "", plain, flags=re.I).strip()
    plain = re.sub(r"Manba:.*", "", plain, flags=re.I).strip()
    plain = re.sub(r"\n{3,}", "\n\n", plain)

    question = "\n\n💬 Siz bu haqda qanday fikrdasiz? Izohda yozib qoldiring 👇"
    cta = (
        "\n\n📌 Postni SAQLAB QÖYIÑ va döstlariñizga yuboriñ!"
        "\n📲 Kunlik real-time signallar va bepul 100 darslik Akademiya — Telegram: @MarketPulseZK"
    )
    tags = f"\n\n{DEFAULT_HASHTAGS}"
    if kind == "REELS":
        tags += " #reels #reelsuz #moliya60soniya #moliyaviysavodxonlik"

    max_body = 2080 - len(question) - len(cta) - len(tags)
    if len(plain) > max_body:
        plain = plain[:max_body].rsplit(" ", 1)[0] + "..."

    return to_new_uzbek(plain + question + cta + tags)


def _draw_bg(w: int, h: int, accent: tuple[int, int, int]) -> Image.Image:
    """Chuqur to'q-ko'k premium gradient fon + nozik dekorativ panjara."""
    canvas = Image.new("RGB", (w, h), (6, 13, 30))
    d = ImageDraw.Draw(canvas)
    for y in range(h):
        t = y / float(h)
        r = int(6 + 8 * t)
        g = int(13 + 16 * t)
        b = int(30 + 28 * t)
        d.line([(0, y), (w, y)], fill=(r, g, b))

    # Nozik fon chiziqlari (Bloomberg / terminal muhiti)
    grid_col = (18, 34, 62)
    for x in range(60, w, 90):
        d.line([(x, 0), (x, h)], fill=grid_col, width=1)
    for y in range(60, h, 90):
        d.line([(0, y), (w, y)], fill=grid_col, width=1)

    # Yuqori va pastki premium aksent chiziqlar
    d.rectangle([0, 0, w, 10], fill=(255, 195, 0))
    d.rectangle([0, h - 10, w, h], fill=accent)
    return canvas


def _paste_framed_image(
    canvas: Image.Image,
    src_bytes: bytes,
    box_x: int,
    box_y: int,
    max_w: int,
    max_h: int,
    accent: tuple[int, int, int],
) -> tuple[int, int]:
    """Asosiy infografikani kesmasdan, yumaloq burchakli nurli ramkada markazga joylaydi."""
    src = Image.open(io.BytesIO(src_bytes)).convert("RGB")
    scale = min(max_w / float(src.width), max_h / float(src.height))
    nw = max(1, int(src.width * scale))
    nh = max(1, int(src.height * scale))
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)

    px = box_x + (max_w - nw) // 2
    py = box_y + (max_h - nh) // 2

    # Yumaloq maska
    radius = 22
    mask = Image.new("L", (nw, nh), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0, 0, nw, nh], radius=radius, fill=255)

    # Soya + aksent ramka
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle(
        [px - 6, py - 6, px + nw + 6, py + nh + 6],
        radius=radius + 4,
        fill=(10, 22, 44),
        outline=accent,
        width=3,
    )
    canvas.paste(resized, (px, py), mask)
    return py, py + nh


def render_instagram_feed(image_bytes: bytes, html_text: str) -> bytes:
    """Instagram 4:5 Feed Post (1080x1350) premium kartasi."""
    w, h = 1080, 1350
    category, headline, _bullets, accent = _extract_parts(html_text)
    canvas = _draw_bg(w, h, accent)
    d = ImageDraw.Draw(canvas)

    # 1. Yuqori brend paneli
    f_brand = _font(32, bold=True)
    f_handle = _font(26, bold=True)
    f_cat = _font(22, bold=True)
    f_head = _font(42, bold=True)
    f_foot = _font(24, bold=True)

    d.text((54, 42), "MARKETPULSE", font=f_brand, fill=(255, 195, 0))
    # Öñ tomonda @marketpulse_world pill
    hw = int(d.textlength(IG_HANDLE, font=f_handle))
    d.rounded_rectangle(
        [w - hw - 94, 36, w - 50, 84],
        radius=24,
        fill=(16, 33, 62),
        outline=accent,
        width=2,
    )
    d.text((w - hw - 72, 45), IG_HANDLE, font=f_handle, fill=(240, 246, 255))

    # 2. Kategoriya nishoni
    cw = int(d.textlength(category, font=f_cat))
    d.rounded_rectangle(
        [54, 110, 54 + cw + 36, 152],
        radius=12,
        fill=(accent[0] // 5, accent[1] // 5, accent[2] // 5),
        outline=accent,
        width=2,
    )
    d.text((72, 118), category, font=f_cat, fill=accent)

    # Sana (öñ tomonda)
    date_str = datetime.now(TASHKENT).strftime("%d.%m.%Y")
    dw = int(d.textlength(date_str, font=f_cat))
    d.text((w - dw - 54, 118), date_str, font=f_cat, fill=(150, 170, 200))

    # 3. Sarlavha (maksimum 2 qator)
    lines = _wrap(d, headline, f_head, w - 108)[:2]
    hy = 172
    for ln in lines:
        d.text((54, hy), ln, font=f_head, fill=(248, 251, 255))
        hy += 54

    # 4. Asosiy infografika (markazda)
    img_top = hy + 20
    img_max_h = (h - 135) - img_top
    _paste_framed_image(canvas, image_bytes, 44, img_top, w - 88, img_max_h, accent)

    # 5. Pastki panel
    d.line([(54, h - 102), (w - 54, h - 102)], fill=(30, 52, 88), width=2)
    d.text((54, h - 78), "TELEGRAM: @MarketPulseZK", font=f_foot, fill=(165, 188, 220))
    cta_txt = "SAQLAB QÖYIÑ  •  ULAŞIÑ"
    ctw = int(d.textlength(cta_txt, font=f_foot))
    d.text((w - ctw - 54, h - 78), cta_txt, font=f_foot, fill=(255, 195, 0))

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=94)
    return buf.getvalue()


def render_instagram_story(image_bytes: bytes, html_text: str) -> bytes:
    """Instagram 9:16 Story (1080x1920) — xavfsiz chegaralar + asosiy fikrlar kartasi."""
    w, h = 1080, 1920
    category, headline, bullets, accent = _extract_parts(html_text)
    canvas = _draw_bg(w, h, accent)
    d = ImageDraw.Draw(canvas)

    f_brand = _font(32, bold=True)
    f_cat = _font(24, bold=True)
    f_head = _font(48, bold=True)
    f_bul = _font(30, bold=False)
    f_cta = _font(30, bold=True)
    f_small = _font(24, bold=True)

    # Xavfsiz yuqori chegara: y = 210 dan boshlaymiz (Instagram profil qatori ostida)
    d.text((60, 210), "MARKETPULSE", font=f_brand, fill=(255, 195, 0))
    cw = int(d.textlength(category, font=f_cat))
    d.rounded_rectangle(
        [w - cw - 100, 206, w - 60, 252],
        radius=14,
        fill=(accent[0] // 5, accent[1] // 5, accent[2] // 5),
        outline=accent,
        width=2,
    )
    d.text((w - cw - 80, 215), category, font=f_cat, fill=accent)

    # Katta o'qishli sarlavha (3 qatorgacha)
    hlines = _wrap(d, headline, f_head, w - 120)[:3]
    hy = 285
    for ln in hlines:
        d.text((60, hy), ln, font=f_head, fill=(250, 252, 255))
        hy += 62

    # Markaziy infografika
    img_top = hy + 28
    img_max_h = 650 if bullets else 940
    _, img_bottom = _paste_framed_image(canvas, image_bytes, 54, img_top, w - 108, img_max_h, accent)

    # Asosiy fikrlar (glassmorphism karta)
    if bullets:
        card_top = img_bottom + 40
        card_bottom = min(card_top + 430, h - 340)
        d.rounded_rectangle(
            [60, card_top, w - 60, card_bottom],
            radius=24,
            fill=(14, 27, 52),
            outline=(42, 74, 122),
            width=2,
        )
        by = card_top + 28
        for b in bullets:
            blines = _wrap(d, b, f_bul, w - 190)[:2]
            if by + len(blines) * 40 > card_bottom - 20:
                break
            d.ellipse([90, by + 11, 104, by + 25], fill=(255, 195, 0))
            for bl in blines:
                d.text((124, by), bl, font=f_bul, fill=(232, 240, 252))
                by += 40
            by += 18

    # Xavfsiz pastki CTA (y = 1620..1720 — Instagram reply qatori ustida!)
    cta_text = "BATAFSIL: TELEGRAM @MarketPulseZK"
    ctw = int(d.textlength(cta_text, font=f_cta))
    box_w = min(w - 120, ctw + 84)
    bx = (w - box_w) // 2
    d.rounded_rectangle(
        [bx, 1615, bx + box_w, 1690],
        radius=36,
        fill=(255, 195, 0),
    )
    d.text((bx + (box_w - ctw) // 2, 1635), cta_text, font=f_cta, fill=(8, 15, 32))

    # Handle
    hw = int(d.textlength(IG_HANDLE, font=f_small))
    d.text(((w - hw) // 2, 1715), IG_HANDLE, font=f_small, fill=(160, 185, 220))

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=94)
    return buf.getvalue()


def _tg_call(method: str, **kwargs) -> dict:
    r = requests.post(API.format(token=TELEGRAM_BOT_TOKEN, method=method), timeout=90, **kwargs)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram Studio xatosi ({method}): {data.get('description')}")
    return data["result"]


def deliver_to_admin(image_bytes: bytes, html_text: str) -> bool:
    """
    Tayyor 4:5 Feed + 9:16 Story rasmlarini va 1 marta bosib nusxalanadigan Instagram matnini
    admin shaxsiy chatiga (@MarketpulseZK_bot orqali) yuboradi.
    """
    if not is_enabled() or not image_bytes:
        return False

    chat_id = get_admin_chat_id()
    try:
        feed_bytes = render_instagram_feed(image_bytes, html_text)
        story_bytes = render_instagram_story(image_bytes, html_text)
        ig_caption = format_instagram_caption(html_text, kind="FEED")

        # 1. Feed (4:5) + Story (9:16) ni bitta tartibli albom qilib yuboramiz
        media = [
            {
                "type": "photo",
                "media": "attach://feed",
                "caption": to_new_uzbek(
                    "📸 <b>INSTAGRAM UÇUN TAYYOR PAKET</b>\n"
                    "1️⃣ Rasm: <b>4:5 Feed Post</b> (1080×1350)\n"
                    "2️⃣ Rasm: <b>9:16 Story</b> (1080×1920)\n\n"
                    "👇 Pastdagi matnni <b>1 marta bosib</b> nusxalañ va Instagram’ga joylañ!"
                ),
                "parse_mode": "HTML",
            },
            {
                "type": "photo",
                "media": "attach://story",
            },
        ]
        _tg_call(
            "sendMediaGroup",
            data={"chat_id": chat_id, "media": json.dumps(media)},
            files={
                "feed": ("marketpulse_ig_feed_4x5.jpg", feed_bytes, "image/jpeg"),
                "story": ("marketpulse_ig_story_9x16.jpg", story_bytes, "image/jpeg"),
            },
        )

        # 2. 1 marta bosib nusxalanadigan tayyor Instagram izohi (<pre> blokida)
        safe_cap = html.escape(ig_caption[:3800])
        _tg_call(
            "sendMessage",
            data={
                "chat_id": chat_id,
                "text": f"📋 <b>Instagram Caption (nusxalaş uçun bosiñ):</b>\n\n<pre>{safe_cap}</pre>",
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )
        log.info("Instagram Feed + Story paketi adminga (%s) yuborildi!", chat_id)
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("Instagram Studio adminga yuboriş xatosi: %s", e)
        return False
