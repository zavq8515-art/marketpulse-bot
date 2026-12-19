"""Tayyor MP4 videoni @MarketPulseZK Telegram kanaliga va Admin DM (Instagram Reels Studio) ga yuboradi."""
import html
import logging
import os
import re
from pathlib import Path
import requests

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL
from uz_alphabet import to_new_uzbek

log = logging.getLogger("publisher")
API_VIDEO = "https://api.telegram.org/bot{token}/sendVideo"
API_MSG = "https://api.telegram.org/bot{token}/sendMessage"
DEFAULT_ADMIN_CHAT_ID = "624921034"
REELS_HASHTAGS = (
    "#MarketPulse #moliya #investitsiya #treyding #aksiyalar "
    "#fondbozori #moliyaviysavodxonlik #uzbekistan #toshkent #reels #reelsuz #biznes"
)


def _format_reels_caption(html_text: str) -> str:
    plain = re.sub(r"<br\s*/?>", "\n", html_text or "", flags=re.I)
    plain = re.sub(r"<[^>]+>", "", plain)
    plain = html.unescape(plain)
    plain = re.sub(r"📊\s*MARKETPULSE\s*\|\s*@MarketPulseZK", "", plain, flags=re.I).strip()
    plain = re.sub(r"Manba:.*", "", plain, flags=re.I).strip()
    plain = re.sub(r"\n{3,}", "\n\n", plain)
    cta = (
        "\n\n📌 Saqlab qöyiñ va döstlariñizga yuboriñ!"
        "\n📲 Kunlik fond bozori tahlillari va 100 darslik bepul Akademiya — Telegram: @MarketPulseZK"
    )
    return to_new_uzbek(plain + cta + "\n\n" + REELS_HASHTAGS)


def _deliver_reel_to_admin(mp4_path: Path, caption_html: str, duration_sec: int):
    """Tayyor 9:16 Reels MP4 va 1-tap nusxalanadigan izohni adminga (@MarketpulseZK_bot) yuboradi."""
    admin_id = os.getenv("ADMIN_CHAT_ID", DEFAULT_ADMIN_CHAT_ID).strip()
    if not admin_id or os.getenv("IG_STUDIO_ENABLED", "false").strip().lower() not in ("1", "true", "yes", "on"):
        return
    try:
        with open(mp4_path, "rb") as vf:
            r = requests.post(
                API_VIDEO.format(token=TELEGRAM_BOT_TOKEN),
                data={
                    "chat_id": admin_id,
                    "caption": to_new_uzbek(
                        "🎬 <b>INSTAGRAM REELS UÇUN TAYYOR VIDEO (9:16)</b>\n"
                        "👇 Galereyaga saqlab, pastdagi matnni <b>1 marta bosib</b> Instagram Reels’ga joylañ!"
                    ),
                    "parse_mode": "HTML",
                    "supports_streaming": "true",
                    "width": "720",
                    "height": "1280",
                    "duration": str(int(round(duration_sec))),
                },
                files={"video": (mp4_path.name, vf, "video/mp4")},
                timeout=180,
            )
        if not r.json().get("ok"):
            log.warning("Admin Reel video yuborish xatosi: %s", r.text[:200])
            return

        reels_cap = html.escape(_format_reels_caption(caption_html)[:3800])
        requests.post(
            API_MSG.format(token=TELEGRAM_BOT_TOKEN),
            data={
                "chat_id": admin_id,
                "text": f"📋 <b>Instagram Reels Caption (nusxalaş uçun bosiñ):</b>\n\n<pre>{reels_cap}</pre>",
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=60,
        )
        log.info("Instagram Reels paketi adminga (%s) muvaffaqiyatli yuborildi!", admin_id)
    except Exception as e:
        log.warning("Admin Reel delivery xatosi: %s", e)


def send_video(mp4_path: Path, caption_html: str, duration_sec: int, admin_only: bool = False) -> dict:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN topilmadi!")

    text = caption_html.strip()
    if "manba" not in text.lower():
        text += '\n\n<i>Manba: <a href="https://t.me/MarketPulseZK">MarketPulse • 60 Soniyada Moliya</a></i>'
    if "@marketpulsezk" not in text.lower() and "t.me/marketpulsezk" not in text.lower():
        text += '\n\n📊 <b>MARKETPULSE</b> | <a href="https://t.me/MarketPulseZK">@MarketPulseZK</a>'
    text = to_new_uzbek(text)

    if admin_only:
        _deliver_reel_to_admin(mp4_path, text, duration_sec)
        return {"ok": True, "admin_only": True}

    with open(mp4_path, "rb") as vf:
        r = requests.post(
            API_VIDEO.format(token=TELEGRAM_BOT_TOKEN),
            data={
                "chat_id": TELEGRAM_CHANNEL,
                "caption": text[:1020],
                "parse_mode": "HTML",
                "supports_streaming": "true",
                "width": "720",
                "height": "1280",
                "duration": str(int(round(duration_sec))),
            },
            files={"video": (mp4_path.name, vf, "video/mp4")},
            timeout=180,
        )
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram sendVideo xatosi: {data.get('description')}")
    log.info("Video @MarketPulseZK kanaliga muvaffaqiyatli yuborildi (msg_id=%s)!", data["result"].get("message_id"))

    # 1. Admin shaxsiy chatiga Instagram Reels paketi yuborish
    _deliver_reel_to_admin(mp4_path, text, duration_sec)

    # 2. Rasmiy Meta Graph API ulangan bo'lsa, 60 soniyalik HD videoni avtomatik REELS + STORY qilib joylaydi
    try:
        import instagram_api
        if instagram_api.is_configured():
            instagram_api.maybe_refresh_token()
            instagram_api.publish_reel(mp4_path, text, also_story=True)
    except Exception as e:
        log.warning("Instagram Reel crosspost xatosi (Telegramga ta'sir qilmaydi): %s", e)

    return data["result"]
