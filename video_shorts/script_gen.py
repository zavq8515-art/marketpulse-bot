"""Gemini AI orqali mavzuga mos dinamik davomiylikdagi (35-80s) hujjatli video ssenariysi yaratadi."""
import json
import logging
import re
import time
import requests

from config import GEMINI_API_KEY, GEMINI_MODEL

log = logging.getLogger("script_gen")

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SCRIPT_PROMPT = """Sen YouTube va Instagram'dagi eng nufuzli moliya akademiyalari va hujjatli kanallar (Vox, MagnatesMedia, Ali Abdaal, VisualCapitalist) darajasidagi bosh ustoz va rejissyorsan!
Kanal: MARKETPULSE (@MarketPulseZK). Shior: "Murakkab moliya → oddiy til → kuchli signal."

MAVZU: {title}
KATEGORIYA: {category}
YO‘NALISH: {angle}

VAZIFA:
9:16 formatdagi YouTube Shorts / Instagram Reels uslubidagi professional, dinamik video uchun O‘ZBEK LOTIN tilida ssenariy yarat!
Hajm: 5–6 ta DINAMIK sahna (jami 105–135 so‘z ≈ 50–65 soniya).

QAT’IY QOIDALAR:
1. Faqat adabiy O‘ZBEK LOTIN alifbosida (O‘, o‘, G‘, g‘, Sh, sh, Ch, ch to‘g‘ri). Kirill va diniy/halol/shariat so‘zlari TAQIQLANADI!
2. JONLI INSONIY NUTQ (USTOZ USLUBI): `narration` matnini quruq maqoladek emas, balki katta moliya o‘quv markazi ustozi kameraga qarab jonli, hayajonli va aniq raqamlar bilan tushuntirayotgandek yoz! Yuzaki oddiy gaplar bo‘lmasin — real fakt, mexanizm va foydali bilimga to‘la bo‘lsin!
3. HAR BIR SAHNADA `visual_query` MUTLAQO HAR XIL VA MAVZUGA 100% MOS BO‘LSIN:
   - QAT’IY TAQIQ: Agar mavzu bevosita birja binosi haqida bo‘lmasa, "Wall Street" yoki "stock exchange" deb YOZMA!
   - Har bir sahna uchun alohida real hayotiy vizual yoz (masalan: "gold bullion bank vault", "semiconductor silicon microchip", "modern glass corporate office", "cargo container ship ocean", "data center glowing servers", "smartphone finance analytics").
4. XILMA-XIL SAHNA DIZAYNI (`layout`):
   - 1-sahna: `"hook_full"` (kuchli vizual kirish — ilk 3 soniyada diqqatni tortuvchi savol yoki hayratlanarli fakt!)
   - 2-sahna: `"split_data"` (yuqorida tiniq kadr, pastda jonli animatsiyali grafik va raqam)
   - 3-sahna: `"stat_focus"` (yirik animatsiyali raqam va ichki mexanizm)
   - 4-sahna: `"split_data"` (real misol / taqqoslash grafigi)
   - 5-sahna (oxirgi sahna): `"cta_outro"` (kuchli xulosa va "@MarketPulseZK kanaliga obuna bo‘ling!" chaqirig‘i)
5. Har bir sahna uchun:
   - `headline`: 2–4 so‘zlik kuchli sarlavha (katta harf)
   - `big_stat`: ekranda yirik ko‘rinadigan asosiy fakt/raqam (masalan: "$3.5 TRLN", "+420%", "10X") — max 12 belgi
   - `visual_caption`: ekranda aniq ko‘rinadigan 1 ta qisqa, mazmunli izoh (6–10 so‘z)
   - `show_chart`: `split_data` sahnalarida `true`, boshqalarida `false`
   - `accent`: "gold", "green", "red", yoki "cyan"
   - `chart_type`: "line_up", "line_down", "bars", "compare"
   - `chart_values`: 5 ta mantiqiy son
6. `caption_uz`: Telegram video ostiga 2–3 jumlalik professional, saqlashga arziydigan izoh (HTML `<b>`, `<i>`, max 400 belgi).

FAQAT quyidagi JSON formatida javob qaytar:
{{
  "video_title": "Video sarlavhasi",
  "caption_uz": "🎬 <b>60 SONIYADA MOLIYA: ...</b>\\n\\nQisqa izoh...",
  "scenes": [
    {{
      "narration": "Jonli, tabiiy o‘zbekcha ustoz nutqi...",
      "headline": "QISQA SARLAVHA",
      "big_stat": "$3.5 TRLN",
      "visual_caption": "Apple 1997-yilda bankrotlikka atigi 90 kun qolgan edi",
      "visual_query": "Apple Park Cupertino headquarters building",
      "layout": "hook_full",
      "show_chart": false,
      "accent": "gold",
      "chart_type": "line_up",
      "chart_values": [10, 22, 48, 76, 100]
    }}
  ]
}}
"""


def _normalize_uz(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"([OoGg])['`ʼ’]", lambda m: m.group(1) + "‘", text)
    return text.strip()


def generate_script(topic: dict) -> dict:
    """Mavzu asosida dinamik sahnali hujjatli video ssenariysi yaratadi."""
    models = list(dict.fromkeys([
        "gemini-3.5-flash",
        "gemini-flash-latest",
        "gemini-3-flash-preview",
        "gemini-3.6-flash",
        GEMINI_MODEL,
        "gemini-3.5-flash-lite",
        "gemini-flash-lite-latest",
        "gemini-3.1-flash-lite",
        "gemma-4-31b-it",
    ]))
    prompt = SCRIPT_PROMPT.format(
        title=topic["title"],
        category=topic["category"],
        angle=topic["angle"],
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.45,
            "responseMimeType": "application/json",
            "maxOutputTokens": 8192,
        },
    }

    last_err = None
    for attempt in range(10):
        model = models[attempt % len(models)]
        try:
            r = requests.post(
                API_URL.format(model=model),
                params={"key": GEMINI_API_KEY},
                json=body,
                timeout=60,
            )
            if r.status_code != 200:
                last_err = f"HTTP {r.status_code} ({model}): {r.text[:160]}"
                log.warning("Gemini xato: %s", last_err)
                time.sleep(min(6, 2 + attempt))
                continue
            parts = r.json()["candidates"][0]["content"]["parts"]
            raw = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            data = json.loads(raw)
            scenes = data.get("scenes") or []
            if len(scenes) >= 4:
                data["video_title"] = _normalize_uz(data.get("video_title") or topic["title"])
                data["caption_uz"] = _normalize_uz(data.get("caption_uz") or f"🎬 <b>60 SONIYADA MOLIYA: {topic['title']}</b>")
                for sc in scenes:
                    sc["narration"] = _normalize_uz(sc.get("narration", ""))
                    sc["headline"] = _normalize_uz(sc.get("headline", "")).upper()
                    sc["big_stat"] = _normalize_uz(str(sc.get("big_stat", "")))[:14]
                    sc["visual_caption"] = _normalize_uz(sc.get("visual_caption") or sc.get("sub_label") or "")
                    sc["visual_query"] = (sc.get("visual_query") or topic["title"][:40]).strip()
                    sc["show_chart"] = bool(sc.get("show_chart", False))
                    if sc.get("accent") not in ("gold", "green", "red", "cyan"):
                        sc["accent"] = "gold"
                    if sc.get("chart_type") not in ("line_up", "line_down", "bars", "compare", "gauge"):
                        sc["chart_type"] = "line_up"
                    vals = sc.get("chart_values")
                    if not isinstance(vals, list) or len(vals) < 3:
                        sc["chart_values"] = [20, 40, 55, 78, 95]
                    else:
                        sc["chart_values"] = [float(v) for v in vals[:6]]
                data["scenes"] = scenes[:9]
                data["category"] = topic["category"]
                return data
        except Exception as e:
            last_err = str(e)
            log.warning("Ssenariy yaratishda xato (%s): %s", model, e)
            time.sleep(2)

    raise RuntimeError(f"Ssenariy generatsiyasi amalga oshmadi: {last_err}")
