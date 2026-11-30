"""Gemini Native Neural TTS (Charon — tabiiy studiya diktori, inglizcha terminlarni asl talaffuzda o'qiydi!)
+ Zaxira edge-tts (uz-UZ-SardorNeural fonetik talaffuz lug'ati bilan) + studiya mastering + sinxron subtitrlar.
"""
import asyncio
import base64
import logging
import re
import shutil
import subprocess
import time
import wave
from pathlib import Path

import edge_tts
import requests

from config import GEMINI_API_KEY, TTS_PITCH, TTS_RATE, TTS_VOICE
from uz_alphabet import to_classic_uzbek_for_tts, to_new_uzbek

log = logging.getLogger("tts_engine")

GEMINI_TTS_MODELS = [
    "gemini-2.5-flash-preview-tts",
    "gemini-3.1-flash-tts-preview",
]
GEMINI_TTS_VOICE = "Charon"  # Chuqur, ishonchli, tabiiy hujjatli film diktori

# Yengil studiya mastering (Gemini ovozi allaqachon tabiiy — faqat toza balans va broadcast loudness)
GEMINI_MASTER_FILTER = (
    "highpass=f=65,"
    "equalizer=f=140:t=q:w=1.2:g=1.5,"
    "acompressor=threshold=-18dB:ratio=2.5:attack=15:release=180:makeup=1.5,"
    "loudnorm=I=-16:TP=-1.5:LRA=9"
)

# edge-tts zaxirasi uchun kuchliroq iliq studiya filtri
EDGE_MASTER_FILTER = (
    "highpass=f=75,"
    "equalizer=f=155:t=q:w=1.2:g=3.2,"
    "equalizer=f=2700:t=q:w=1.4:g=1.6,"
    "equalizer=f=6500:t=q:w=1.8:g=-2.8,"
    "acompressor=threshold=-18dB:ratio=3:attack=15:release=180:makeup=2,"
    "aecho=0.8:0.88:16:0.05,"
    "loudnorm=I=-16:TP=-1.5:LRA=9"
)

# edge-tts zaxira ishlatilganda inglizcha qisqartma va terminlarni to'g'ri talaffuzga o'girish
PRONUNCIATION_MAP = [
    (r"\bS&P\s*500\b", "es-end-pi besh yuz"),
    (r"\bS&P\b", "es-end-pi"),
    (r"\bP/E\b", "pi-i"),
    (r"\bIPO\b", "ay-pi-ou"),
    (r"\bETF\b", "i-ti-ef"),
    (r"\bSEC\b", "es-i-si"),
    (r"\bCEO\b", "si-i-ou"),
    (r"\bCFO\b", "si-ef-ou"),
    (r"\bEPS\b", "i-pi-es"),
    (r"\bAI\b", "ey-ay"),
    (r"\bGPU\b", "ji-pi-yu"),
    (r"\bDCA\b", "di-si-ey"),
    (r"\bRSI\b", "ar-es-ay"),
    (r"\bEMA\b", "i-em-ey"),
    (r"\bGDP\b", "ji-di-pi"),
    (r"\bCPI\b", "si-pi-ay"),
    (r"\bPCE\b", "pi-si-i"),
    (r"\bNFP\b", "en-ef-pi"),
    (r"\bDXY\b", "di-eks-uay"),
    (r"\bVIX\b", "viks"),
    (r"\bNYSE\b", "Nyu-York birjasi"),
    (r"\bNASDAQ\b", "Nazdak"),
    (r"\bFOMC\b", "ef-ou-em-si"),
    (r"\bWall\s+Street\b", "Uol-Strit"),
    (r"\bShort\s+Squeeze\b", "Short Skviz"),
    (r"\bFree\s+Cash\s+Flow\b", "Fri Kesh Flou"),
    (r"\bCash\s+Flow\b", "Kesh Flou"),
    (r"\bCompound\s+Interest\b", "Kompaund Interest"),
    (r"\bYield\s+Curve\b", "Yild Kyorv"),
    (r"\bMarket\s+Cap\b", "Market Kep"),
    (r"\bApple\b", "Eppl"),
    (r"\bMicrosoft\b", "Maykrosoft"),
    (r"\bGoogle\b", "Gugl"),
    (r"\biPhone\b", "Ayfon"),
    (r"\biPod\b", "Aypod"),
    (r"\bBitcoin\b", "Bitkoin"),
    (r"\bEthereum\b", "Efirium"),
    (r"\bBlockchain\b", "Blokcheyn"),
    (r"\bWarren\s+Buffett\b", "Uorren Baffet"),
]


def get_ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise RuntimeError("ffmpeg topilmadi! Sistema PATH ga yoki imageio-ffmpeg o'rnating.")


def _apply_edge_pronunciation(text: str) -> str:
    """edge-tts uchun inglizcha terminlarni to'g'ri fonetik talaffuzga keltiradi."""
    t = to_classic_uzbek_for_tts(text)
    for pat, repl in PRONUNCIATION_MAP:
        t = re.sub(pat, repl, t, flags=re.IGNORECASE)
    return t


def _synth_scene_gemini(text: str, wav_path: Path) -> float | None:
    """Gemini Native Neural TTS orqali tabiiy inson ovozi (YouTube/Netflix moliya ustozi uslubida) yaratadi."""
    if not GEMINI_API_KEY:
        return None
    classic_text = to_classic_uzbek_for_tts(text)
    prompt = (
        "You are a charismatic, warm, deeply knowledgeable Uzbek finance educator and documentary narrator "
        "on YouTube (like a top financial academy host). Read the following Uzbek narration in a completely "
        "natural human voice with authentic breathing, lively expressive emphasis on key numbers and questions, "
        "smooth conversational rhythm, and zero robotic monotone. Pronounce all English financial terms, "
        "company names, and acronyms (IPO, S&P 500, P/E, ETF, SEC, EPS, AI, GPU, Wall Street, Apple, Nvidia, "
        "Short Squeeze, Cash Flow, Compound Interest, NASDAQ, NYSE) cleanly and naturally. "
        "Output ONLY the spoken narration:\n\n"
        f"{classic_text}"
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": GEMINI_TTS_VOICE}
                }
            },
        },
    }

    for model in GEMINI_TTS_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(3):
            try:
                r = requests.post(url, params={"key": GEMINI_API_KEY}, json=body, timeout=55)
                if r.status_code == 429:
                    wait_s = 14 + attempt * 6
                    log.info("Gemini TTS (%s) 429 limit — %ds kutilmoqda (tabiiy ovoz uchun)...", model, wait_s)
                    time.sleep(wait_s)
                    continue
                if r.status_code != 200:
                    log.debug("Gemini TTS %s HTTP %d: %s", model, r.status_code, r.text[:140])
                    time.sleep(2.5)
                    continue
                parts = r.json()["candidates"][0]["content"]["parts"]
                inline = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
                if not inline or not inline.get("data"):
                    continue
                pcm_bytes = base64.b64decode(inline["data"])
                if len(pcm_bytes) < 4000:
                    continue
                with wave.open(str(wav_path), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(24000)
                    wf.writeframes(pcm_bytes)
                time.sleep(3.5)  # Rate-limitga tushmasdan barcha sahnalarda 100% Gemini ovoz olish uchun
                return len(pcm_bytes) / (2.0 * 24000.0)
            except Exception as e:
                log.debug("Gemini TTS error (%s): %s", model, e)
                time.sleep(2.0)
    return None


def _mp3_to_wav(mp3_path: Path, wav_path: Path) -> float:
    ffmpeg = get_ffmpeg_exe()
    subprocess.run(
        [ffmpeg, "-y", "-i", str(mp3_path), "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(wav_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    with wave.open(str(wav_path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def _master_voice_wav(raw_wav: Path, mastered_wav: Path, used_gemini: bool):
    ffmpeg = get_ffmpeg_exe()
    filt = GEMINI_MASTER_FILTER if used_gemini else EDGE_MASTER_FILTER
    subprocess.run(
        [
            ffmpeg, "-y", "-i", str(raw_wav),
            "-af", filt,
            "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le",
            str(mastered_wav),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


async def _synth_scene_edge_async(text: str, mp3_path: Path) -> list[dict]:
    tts_text = _apply_edge_pronunciation(text)
    communicate = edge_tts.Communicate(text=tts_text, voice=TTS_VOICE, rate=TTS_RATE, pitch=TTS_PITCH)
    word_events = []
    with open(mp3_path, "wb") as f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                start_s = chunk.get("offset", 0) / 10_000_000.0
                dur_s = chunk.get("duration", 0) / 10_000_000.0
                word_events.append({
                    "word": chunk.get("text", "").strip(),
                    "start": start_s,
                    "end": start_s + max(dur_s, 0.08),
                })
    return word_events


def _proportional_word_timings(text: str, duration: float) -> list[dict]:
    """Ekrandagi asl so'zlarni (IPO, S&P 500, Ö, Ğ, Ş, Ç) audio davomiyligiga aniq sinxronlaydi."""
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    if not words:
        return []
    weights = [max(len(re.sub(r"[^\w]", "", w)), 2) + (3 if w.endswith((".", "!", "?", ",")) else 0) for w in words]
    total_w = float(sum(weights))
    cur = 0.0
    out = []
    for w, wt in zip(words, weights):
        seg = (wt / total_w) * duration
        out.append({"word": w, "start": cur, "end": cur + seg})
        cur += seg
    return out


def synthesize_all_scenes(scenes: list[dict], work_dir: Path) -> dict:
    """
    1-o'rin: Gemini Native Neural TTS (tabiiy inson ovozi + inglizcha terminlarni to'g'ri talaffuz qiladi!)
    2-o'rin (zaxira): edge-tts (fonetik talaffuz lug'ati + studiya mastering bilan)
    Subtitrlar har doim Yangi Özbek Alifbosida (Ö ö, Ğ ğ, Ş ş, Ç ç) asl terminlar bilan chiqadi.
    """
    pause_sec = 0.30
    sample_rate = 24000
    pause_bytes = b"\x00\x00" * int(sample_rate * pause_sec)

    scene_timings = []
    word_timings = []
    combined_pcm = bytearray()
    cursor = 0.0
    gemini_count = 0

    for idx, sc in enumerate(scenes):
        narration = sc["narration"].strip()
        wav_path = work_dir / f"scene_{idx}.wav"
        mp3_path = work_dir / f"scene_{idx}.mp3"

        dur = _synth_scene_gemini(narration, wav_path)
        if dur is not None:
            gemini_count += 1
            words_raw = _proportional_word_timings(narration, dur)
        else:
            log.info("Sahna #%d uchun edge-tts zaxirasiga o'tildi (fonetik lug'at bilan).", idx + 1)
            asyncio.run(_synth_scene_edge_async(narration, mp3_path))
            dur = _mp3_to_wav(mp3_path, wav_path)
            # Ekranda asl terminlar (IPO, S&P 500) ko'rinishi uchun narration so'zlari bilan sinxronlaymiz
            words_raw = _proportional_word_timings(narration, dur)

        for w in words_raw:
            word_timings.append({
                "word": to_new_uzbek(w["word"]),
                "start": cursor + w["start"],
                "end": cursor + w["end"],
                "scene_idx": idx,
            })

        with wave.open(str(wav_path), "rb") as wf:
            combined_pcm.extend(wf.readframes(wf.getnframes()))

        scene_start = cursor
        scene_end = cursor + dur + (pause_sec if idx < len(scenes) - 1 else 0.50)
        scene_timings.append({
            "scene_idx": idx,
            "start": scene_start,
            "end": scene_end,
            "duration": scene_end - scene_start,
        })

        if idx < len(scenes) - 1:
            combined_pcm.extend(pause_bytes)
        else:
            combined_pcm.extend(b"\x00\x00" * int(sample_rate * 0.50))

        cursor = scene_end
        mp3_path.unlink(missing_ok=True)
        wav_path.unlink(missing_ok=True)

    raw_wav = work_dir / "voice_raw.wav"
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(combined_pcm))

    voice_wav = work_dir / "voice_mastered.wav"
    used_gemini = gemini_count >= max(1, len(scenes) // 2)
    _master_voice_wav(raw_wav, voice_wav, used_gemini=used_gemini)
    raw_wav.unlink(missing_ok=True)

    engine_name = f"Gemini Native TTS ({GEMINI_TTS_VOICE})" if used_gemini else f"edge-tts ({TTS_VOICE})"
    log.info("TTS yakunlandi [%s]: %d/%d Gemini sahna, %.2f soniya, %d so'z.", engine_name, gemini_count, len(scenes), cursor, len(word_timings))
    return {
        "voice_wav": voice_wav,
        "total_duration": cursor,
        "scene_timings": scene_timings,
        "word_timings": word_timings,
    }
