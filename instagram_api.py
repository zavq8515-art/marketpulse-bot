"""MARKETPULSE — Rasmiy Meta Instagram Graph API Crossposting Moduli.

100% rasmiy Meta Graph API (v21.0) orqali ishlaydi (ban xavfi 0%, bepul).
- .env da IG_ACCESS_TOKEN va IG_ACCOUNT_ID kiritilmagan bo'lsa, jimgina o'tkazib yuboradi
  (Telegram kanal faoliyatiga hech qanday ta'sir qilmaydi!).
- 16:9 / 16:10 MarketPulse infografikalarini Instagram 4:5 (1080x1350) premium formatiga
  kesmasdan, chiroyli ramka va brend sarlavhasi bilan moslashtiradi.
- 9:16 (720x1280 / 1080x1920) videolarni to'g'ridan-to'g'ri Instagram REELS sifatida joylaydi.
"""
import io
import logging
import os
import re
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw

from config import TASHKENT
from uz_alphabet import to_new_uzbek

log = logging.getLogger("instagram_api")

GRAPH_API = "https://graph.facebook.com/v21.0"

IG_ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN", "").strip()
IG_ACCOUNT_ID = os.getenv("IG_ACCOUNT_ID", "").strip()
IG_ENABLED = bool(IG_ACCESS_TOKEN and IG_ACCOUNT_ID)

DEFAULT_HASHTAGS = (
    "#MarketPulse #moliya #investitsiya #treyding #aksiyalar "
    "#fondbozori #kripto #forex #oltin #uzbekistan #toshkent #biznes"
)


def is_configured() -> bool:
    return bool(os.getenv("IG_ACCESS_TOKEN", "").strip() and os.getenv("IG_ACCOUNT_ID", "").strip())


def _get_creds() -> tuple[str, str]:
    return (
        os.getenv("IG_ACCESS_TOKEN", "").strip(),
        os.getenv("IG_ACCOUNT_ID", "").strip(),
    )


def format_caption_for_instagram(html_text: str, extra_tags: str = "") -> str:
    """Telegram HTML postini Instagram uchun toza, o'qishli izoh + trenddagi hashtaglarga aylantiradi."""
    # HTML teglarni olib tashlaymiz (Instagram plain-text ishlatadi)
    text = re.sub(r"<br\s*/?>", "\n", html_text or "", flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").strip()

    # Telegram havolasini Instagramga mos qisqa chaqiriqqa o'giramiz
    text = re.sub(r"📊\s*MARKETPULSE\s*\|\s*@MarketPulseZK", "", text, flags=re.I).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Instagram caption limiti 2200 belgi
    cta = "\n\n📲 Tezkor real-time signallar va bepul 100 darslik Akademiya — Telegram: @MarketPulseZK"
    tags = f"\n\n{DEFAULT_HASHTAGS}" + (f" {extra_tags.strip()}" if extra_tags else "")
    max_body = 2150 - len(cta) - len(tags)
    if len(text) > max_body:
        text = text[:max_body].rsplit(" ", 1)[0] + "..."

    return to_new_uzbek(text + cta + tags)


def adapt_image_to_4x5(image_bytes: bytes) -> bytes:
    """Istalgan MarketPulse infografikasini Instagram 4:5 (1080x1350) premium kartaga joylaydi."""
    src = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    target_w, target_h = 1080, 1350

    # Agar rasm allaqachon 4:5 yoki 1:1 ga yaqin bo'lsa, to'g'ridan-to'g'ri qaytaramiz
    ratio = src.width / float(src.height)
    if 0.78 <= ratio <= 1.05:
        out_im = src.resize((target_w, int(target_w / ratio)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        out_im.save(buf, format="JPEG", quality=93)
        return buf.getvalue()

    # To'q ko'k premium 4:5 fon (1080x1350)
    canvas = Image.new("RGB", (target_w, target_h), (6, 15, 34))
    d = ImageDraw.Draw(canvas)
    for y in range(target_h):
        t = y / float(target_h)
        col = (int(6 + 5 * t), int(15 + 18 * t), int(34 + 34 * t))
        d.line([(0, y), (target_w, y)], fill=col)

    d.rectangle([0, 0, target_w, 8], fill=(255, 195, 0))
    d.rectangle([0, target_h - 8, target_w, target_h], fill=(0, 212, 255))

    # Asosiy infografikani kengligi 1020px qilib markazga joylaymiz (hech narsa kesilmaydi!)
    fit_w = 1020
    fit_h = int(src.height * (fit_w / float(src.width)))
    if fit_h > 960:
        fit_h = 960
        fit_w = int(src.width * (fit_h / float(src.height)))
    resized = src.resize((fit_w, fit_h), Image.Resampling.LANCZOS)

    px = (target_w - fit_w) // 2
    py = (target_h - fit_h) // 2
    d.rounded_rectangle([px - 4, py - 4, px + fit_w + 4, py + fit_h + 4], radius=16, outline=(0, 212, 255), width=3)
    canvas.paste(resized, (px, py))

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=93)
    return buf.getvalue()


def _upload_temp_public_url(file_bytes: bytes, filename: str, mime: str) -> str:
    """
    Meta Instagram Graph API rasm/videoni ochiq HTTPS havoladan yuklab oladi.
    tmpfiles.org orqali vaqtinchalik (60 daqiqada avtomatik o'chadigan) bepul HTTPS URL yaratadi.
    """
    r = requests.post(
        "https://tmpfiles.org/api/v1/upload",
        files={"file": (filename, file_bytes, mime)},
        timeout=90,
    )
    r.raise_for_status()
    data = r.json()
    raw_url = (data.get("data") or {}).get("url", "")
    if not raw_url:
        raise RuntimeError(f"Vaqtinchalik HTTPS URL olinmadi: {data}")
    # tmpfiles.org/12345/file.jpg -> tmpfiles.org/dl/12345/file.jpg (direct download)
    direct_url = raw_url.replace("http://", "https://").replace("tmpfiles.org/", "tmpfiles.org/dl/", 1)
    return direct_url


def _graph_base(token: str) -> str:
    """IG... (Instagram Login) yoki EAA... (Facebook Page) tokeniga qarab rasmiy API manzilini tanlaydi."""
    return "https://graph.instagram.com/v21.0" if (token or "").startswith("IG") else "https://graph.facebook.com/v21.0"


def _wait_for_container(creation_id: str, token: str, timeout_sec: int = 90) -> bool:
    """Meta serveri rasm/videoni qayta ishlab bo'lishini (FINISHED) kutadi."""
    base = _graph_base(token)
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        r = requests.get(
            f"{base}/{creation_id}",
            params={"fields": "status_code,status", "access_token": token},
            timeout=20,
        )
        data = r.json()
        st = data.get("status_code")
        if st == "FINISHED":
            return True
        if st == "ERROR":
            raise RuntimeError(f"Instagram konteyner xatosi: {data}")
        time.sleep(3)
    return False


def publish_photo(image_bytes: bytes, caption_html: str, extra_tags: str = "") -> str | None:
    """4:5 formatdagi infografika/grafik postni rasmiy Instagram Graph API orqali joylaydi."""
    token, ig_id = _get_creds()
    if not token or not ig_id:
        return None

    try:
        base = _graph_base(token)
        ig_img = adapt_image_to_4x5(image_bytes)
        public_url = _upload_temp_public_url(ig_img, "marketpulse_ig.jpg", "image/jpeg")
        caption = format_caption_for_instagram(caption_html, extra_tags=extra_tags)

        # 1-qadam: Media konteyner yaratish
        r1 = requests.post(
            f"{base}/{ig_id}/media",
            data={"image_url": public_url, "caption": caption, "access_token": token},
            timeout=30,
        )
        d1 = r1.json()
        creation_id = d1.get("id")
        if not creation_id:
            raise RuntimeError(f"Instagram media yaratishda xato: {d1}")

        _wait_for_container(creation_id, token, timeout_sec=45)

        # 2-qadam: Profilga nashr etish
        r2 = requests.post(
            f"{base}/{ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
            timeout=30,
        )
        d2 = r2.json()
        media_id = d2.get("id")
        if not media_id:
            raise RuntimeError(f"Instagram nashr etishda xato: {d2}")

        log.info("Instagram Feed posti muvaffaqiyatli joylandi (media_id=%s)!", media_id)
        return media_id
    except Exception as e:
        log.warning("Instagram photo crosspost xatosi (Telegramga ta'sir qilmaydi): %s", e)
        return None


def publish_reel(mp4_path: Path, caption_html: str, extra_tags: str = "#reels #shorts") -> str | None:
    """9:16 MP4 videoni rasmiy Instagram Graph API orqali REELS sifatida joylaydi."""
    token, ig_id = _get_creds()
    if not token or not ig_id:
        return None

    try:
        base = _graph_base(token)
        video_bytes = Path(mp4_path).read_bytes()
        public_url = _upload_temp_public_url(video_bytes, Path(mp4_path).name, "video/mp4")
        caption = format_caption_for_instagram(caption_html, extra_tags=extra_tags)

        # 1-qadam: REELS konteyner yaratish
        r1 = requests.post(
            f"{base}/{ig_id}/media",
            data={
                "media_type": "REELS",
                "video_url": public_url,
                "caption": caption,
                "share_to_feed": "true",
                "access_token": token,
            },
            timeout=45,
        )
        d1 = r1.json()
        creation_id = d1.get("id")
        if not creation_id:
            raise RuntimeError(f"Instagram Reel yaratishda xato: {d1}")

        if not _wait_for_container(creation_id, token, timeout_sec=120):
            raise RuntimeError("Instagram Reel qayta ishlash vaqti tugadi.")

        # 2-qadam: Reels nashr etish
        r2 = requests.post(
            f"{base}/{ig_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
            timeout=30,
        )
        d2 = r2.json()
        media_id = d2.get("id")
        if not media_id:
            raise RuntimeError(f"Instagram Reel nashrida xato: {d2}")

        log.info("Instagram REEL muvaffaqiyatli joylandi (media_id=%s)!", media_id)
        return media_id
    except Exception as e:
        log.warning("Instagram Reel crosspost xatosi (Telegramga ta'sir qilmaydi): %s", e)
        return None


def check_connection() -> dict:
    """IG_ACCESS_TOKEN va IG_ACCOUNT_ID to'g'ri ulanganini tekshiradi."""
    token, ig_id = _get_creds()
    if not token or not ig_id:
        return {"ok": False, "error": ".env da IG_ACCESS_TOKEN yoki IG_ACCOUNT_ID kiritilmagan."}
    base = _graph_base(token)
    r = requests.get(
        f"{base}/{ig_id}",
        params={"fields": "id,username,name,followers_count,media_count", "access_token": token},
        timeout=20,
    )
    data = r.json()
    if "id" in data:
        return {"ok": True, "profile": data}
    return {"ok": False, "error": str(data)}
