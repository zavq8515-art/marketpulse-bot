"""MARKETPULSE — '60 Soniyada Moliya' avtomatik video generator va 24/7 jadval xizmati.

Ishga tushirish:
    python main.py                  # 24/7 rejim (Toshkent vaqti 10:00, 15:00, 20:00)
    python main.py --test-only      # Faqat lokal sinov videosini yaratadi (kanalga yubormaydi)
    python main.py --publish-now    # Bitta yangi video yaratib darhol kanalga joylaydi
    python main.py --topic-id 1     # Aniq mavzu ID bo'yicha yaratish
"""
import argparse
import logging
import shutil
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

from config import BASE_DIR, SCHEDULE_HOURS, TASHKENT, TMP_DIR
from music_gen import generate_ambient_bgm
from publisher import send_video
from script_gen import generate_script
from topics import get_next_topic, init_db, is_slot_done, mark_slot_done, mark_topic_used
from tts_engine import synthesize_all_scenes
from video_renderer import render_video

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("video_shorts")


def produce_video(topic_id: int | None = None, publish: bool = True, save_preview: bool = False, admin_only: bool = False) -> Path:
    init_db()
    topic = get_next_topic(topic_id)
    log.info("Mavzu tanlandi: #%d — %s (admin_only=%s)", topic["id"], topic["title"], admin_only)

    job_dir = TMP_DIR / f"job_{uuid.uuid4().hex[:8]}"
    job_dir.mkdir(parents=True, exist_ok=True)
    out_dir = BASE_DIR / "output"

    try:
        # 1. Gemini AI ssenariy
        script = generate_script(topic)
        log.info("Ssenariy tayyor: %d sahna — %s", len(script["scenes"]), script["video_title"])

        # 2. Gemini Neural TTS / edge-tts + WordBoundary subtitrlar
        tts_data = synthesize_all_scenes(script["scenes"], job_dir)

        # 3. Yumshoq korporativ/lo-fi fon musiqasi (11% ovozda aralashtiriladi)
        bgm_wav = generate_ambient_bgm(job_dir / "bgm.wav", tts_data["total_duration"] + 0.5)

        # 4. 720x1280 24fps Documentary MP4 render
        mp4_path = job_dir / f"marketpulse_short_{topic['id']}.mp4"
        preview_dir = (out_dir / "previews") if save_preview else None
        render_video(script, tts_data, bgm_wav, mp4_path, preview_dir=preview_dir)

        if publish:
            send_video(mp4_path, script["caption_uz"], int(round(tts_data["total_duration"])), admin_only=admin_only)
            mark_topic_used(topic["id"], topic["title"])
            return mp4_path
        else:
            out_dir.mkdir(parents=True, exist_ok=True)
            final_mp4 = out_dir / f"test_topic_{topic['id']}.mp4"
            shutil.copy2(mp4_path, final_mp4)
            log.info("Sinov videosi saqlandi: %s", final_mp4)
            return final_mp4
    finally:
        # Har safar vaqtinchalik fayllarni to'liq tozalash
        shutil.rmtree(job_dir, ignore_errors=True)


# Har kuni 13:00 Toshkent vaqtida qo'shimcha 4-video FAQAT Instagram Reels uchun admin botiga boradi!
IG_BONUS_REEL_HOURS = (13,)


def run_scheduler():
    init_db()
    log.info(
        "MARKETPULSE '60 Soniyada Moliya' 24/7 xizmati ishga tushdi. Kanal jadvali: %s | IG Bonus Reels: %s",
        SCHEDULE_HOURS,
        IG_BONUS_REEL_HOURS,
    )
    while True:
        try:
            now = datetime.now(TASHKENT)
            if now.hour in SCHEDULE_HOURS:
                slot_key = f"{now.strftime('%Y-%m-%d')}_h{now.hour:02d}"
                if not is_slot_done(slot_key):
                    topic = get_next_topic()
                    log.info("Jadval vaqti keldi (%s) -> Mavzu #%d", slot_key, topic["id"])
                    produce_video(topic_id=topic["id"], publish=True, save_preview=False, admin_only=False)
                    mark_slot_done(slot_key, topic["id"])
            elif now.hour in IG_BONUS_REEL_HOURS:
                slot_key = f"{now.strftime('%Y-%m-%d')}_ig_h{now.hour:02d}"
                if not is_slot_done(slot_key):
                    topic = get_next_topic()
                    log.info("Instagram Bonus Reel vaqti (%s) -> Mavzu #%d", slot_key, topic["id"])
                    produce_video(topic_id=topic["id"], publish=True, save_preview=False, admin_only=True)
                    mark_slot_done(slot_key, topic["id"])
        except Exception:
            log.exception("Video yaratish/yuborishda kutilmagan xato (60s dan keyin qayta tekshiriladi)")
            time.sleep(60)
        time.sleep(30)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--test-only", action="store_true", help="Kanalga yubormasdan lokal sinov videosini yaratadi")
    p.add_argument("--publish-now", action="store_true", help="Hozir bitta video yaratib kanalga joylaydi")
    p.add_argument("--topic-id", type=int, default=None, help="Aniq mavzu ID raqami (1-65)")
    args = p.parse_args()

    if args.test_only:
        produce_video(topic_id=args.topic_id or 1, publish=False, save_preview=True)
        return
    if args.publish_now:
        produce_video(topic_id=args.topic_id, publish=True, save_preview=False)
        return
    run_scheduler()


if __name__ == "__main__":
    main()
