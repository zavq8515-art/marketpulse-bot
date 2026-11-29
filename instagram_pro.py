"""MARKETPULSE — Instagram PRO Content Engine (Admin Bot @MarketpulseZK_bot uchun).

Faqat ADMIN_CHAT_ID (624921034) shaxsiy chatiga yuboradi — @MarketPulseZK Telegram kanaliga
MUTLAQO ta'sir qilmaydi!

Har kuni quyidagi 4 ta viral Instagram formatini avtomatik tayyorlaydi:
  1. 09:30-11:30 — "Agar 5 yil oldin $1,000 tikkan bölsañiz..." (5Y Real Wealth Growth Chart: 4:5 + 9:16 Story)
  2. 13:00-15:00 — "Dunyoniñ Eñ Qimmat 10 Kompaniyasi" (Global Titans Live Chart: 4:5 + 9:16 Story)
  3. 16:30-18:30 — Pro Candlestick + EMA20/50 + RSI(14) Grafik (Kunlik Top Aksiya: 4:5 + 9:16 Story)
  4. 20:30-22:30 — 4-Slaydli Swipeable Instagram Karusel (Moliya sirlari / Investor qoidalari)
"""
import html
import io
import json
import logging
import math
from datetime import datetime

import requests
from PIL import Image, ImageDraw

import db
import instagram_studio
from config import TASHKENT, TELEGRAM_BOT_TOKEN, USER_AGENT
from images import _font, _wrap
from uz_alphabet import to_new_uzbek

log = logging.getLogger("instagram_pro")

API = "https://api.telegram.org/bot{token}/{method}"
IG_HANDLE = "@marketpulse_world"

BG_TOP = (6, 12, 26)
BG_BOT = (13, 25, 48)
CARD_BG = (15, 28, 54)
CARD_BORDER = (38, 66, 112)
GOLD = (255, 195, 0)
CYAN = (0, 212, 255)
GREEN = (0, 214, 126)
RED = (255, 78, 92)
WHITE = (248, 251, 255)
MUTED = (156, 178, 210)

WEALTH_SETS = [
    ("5 YILDA $1,000 QANÇA BÖLDI?", [
        ("NVDA", "NVIDIA"),
        ("TSLA", "Tesla"),
        ("AAPL", "Apple"),
        ("MSFT", "Microsoft"),
        ("GLD", "Oltin (Gold)"),
        ("SPY", "S&P 500"),
    ]),
    ("AI VA GIGANTLAR: 5 YILLIK $1,000", [
        ("AVGO", "Broadcom"),
        ("LLY", "Eli Lilly"),
        ("META", "Meta"),
        ("GOOGL", "Google"),
        ("AMZN", "Amazon"),
        ("QQQ", "Nasdaq 100"),
    ]),
    ("KRIPTO, TEXNO VA OLTIN: 5 YILLIK $1,000", [
        ("BTC-USD", "Bitcoin"),
        ("NVDA", "NVIDIA"),
        ("COST", "Costco"),
        ("NFLX", "Netflix"),
        ("GLD", "Oltin (Gold)"),
        ("SPY", "S&P 500"),
    ]),
]

GLOBAL_TITANS = [
    ("NVDA", "NVIDIA", 3.45),
    ("AAPL", "Apple", 3.40),
    ("MSFT", "Microsoft", 3.15),
    ("AMZN", "Amazon", 2.35),
    ("GOOGL", "Alphabet", 2.25),
    ("META", "Meta", 1.65),
    ("AVGO", "Broadcom", 1.05),
    ("TSLA", "Tesla", 1.02),
    ("LLY", "Eli Lilly", 0.82),
    ("WMT", "Walmart", 0.78),
]

PRO_CHART_STOCKS = [
    ("NVDA", "NVIDIA Corp"),
    ("AAPL", "Apple Inc"),
    ("TSLA", "Tesla Inc"),
    ("MSFT", "Microsoft"),
    ("META", "Meta Platforms"),
    ("AMZN", "Amazon.com"),
    ("GOOGL", "Alphabet"),
    ("AMD", "AMD"),
    ("AVGO", "Broadcom"),
    ("NFLX", "Netflix"),
    ("LLY", "Eli Lilly"),
    ("GLD", "Oltin (Gold ETF)"),
    ("BTC-USD", "Bitcoin"),
]

# 100% sifatli, faktga asoslangan, Yangi Özbek Alifbosidagi 4-slaydli Karusellar
CAROUSELS_DB = [
    {
        "id": "compound_100",
        "tag": "MOLIYA SIRI",
        "cover_title": "OYIGA $100 BILAN QANDAY QILIB $100,000 YIĞIŞ MUMKIN?",
        "cover_sub": "Murakkab foiz (Compound Interest) matematikasiniñ real kuçi",
        "slides": [
            ("01", "VAQT — EÑ KATTA KAPITAL", "S&P 500 indeksi söñgi 30 yilda yiliga örtaca ~10% daromad bergan. Oyiga $100 ni şünçaki yiğiş va investitsiya qiliş örtaçasi osmon bilan yerça farq qiladi."),
            ("02", "REAL HISOB-KITOB (10% YILLIK)", "• 10 yilda: $12,000 tikasiz → $20,480 böladi\n• 20 yilda: $24,000 tikasiz → $75,900 böladi\n• 25 yilda: $30,000 tikasiz → $132,680 böladi!"),
            ("03", "ASOSIY XATO NIMA?", "Köpçilik 1 oyda boyişni istaydi va 3-yilda sabri tugaydi. Murakkab foizniñ eñ katta ösişi aynan 10-yildan keyin başlanadi."),
            ("04", "BUGUNDAN BAŞLAŞ QOIDASI", "Katta pul kutmañ — har oy daromadiñizniñ 10-15% ini tizimli ravışda sifatli aktivlarga yönaltiriñ. Intizom hamma narsani hal qiladi."),
        ],
        "question": "Siz har oy daromadiñizniñ neça foizini jamğarasiz? Izohda yozing 👇",
    },
    {
        "id": "buffett_5_rules",
        "tag": "INVESTOR PSIXOLOGIYASI",
        "cover_title": "UORREN BAFFETTNIÑ 5 TA OLTIN QOIDASI",
        "cover_sub": "$140 milliardlik boylik ortidagi oddiy, ammo temir prinsiplar",
        "slides": [
            ("01", "1-QOIDA: HEÇ QAÇON PUL YÖQOTMA", "2-qoida: 1-qoidani heç qaçon unutma. Yirik zarar (masalan -50%) ni qoplaş uçun +100% foyda kerak böladi."),
            ("02", "TUŞUNMAGAN BIZNESGA TIKMA", "Baffett faqat daromad modeli aniq, kuçli brendga ega (Apple, Coca-Cola) va 10 yildan keyin ham yök bölmas kompaniyalarni sotib oladi."),
            ("03", "BOZOR QÖRQQANDA OÇKÖZ BÖL", "Hamma vahimada sotaётgan payt — sifatli aksiyalarni arzon narxda oliş uçun eñ yaxşi fursatdir."),
            ("04", "SABR — PULNI SABRSIZLARDAN OLADI", "Fond bozori qisqa muddatda ovoz beriş maşinasi, uzoq muddatda esa biznesniñ real qiymatini ölçaydigan tarozidir."),
        ],
        "question": "Baffettniñ qaysi qoidasi sizga eñ köp yoqdi (1, 2, 3 yoki 4)? Izohda yozing 👇",
    },
    {
        "id": "stock_4_metrics",
        "tag": "AKSIYA TANLAŞ",
        "cover_title": "AKSIYA SOTIB OLIŞDAN OLDIN TEKŞIRIŞ KERAK BÖLGAN 4 RAQAM",
        "cover_sub": "Professional investorlar 60 soniyada kompaniyani qanday baholaydi?",
        "slides": [
            ("01", "P/E RATIO (NARX / FOYDA)", "Kompaniya 1 dollar foydasi uçun bozor qança tölashini körsatadi. Sektor örtaçasidan juda baland P/E — aksiya qimmatlaşib ketganidan darak."),
            ("02", "REVENUE GROWTH (DAROMAD ÖSIŞI)", "Söñgi 3-5 yilda savdo hajmi har yili kamida 10-15% ösib borayotgan kompaniyalar bozor yetakçisiga aylanadi."),
            ("03", "PROFIT MARGIN (SOF FOYDA MARJASI)", "20% dan yuqori sof marja (masalan NVDA, MSFT, AAPL) kompaniyada kuçli raqobat ustunligi borligini isbotlaydi."),
            ("04", "FREE CASH FLOW (ERKIN NAQD PUL)", "Hisobotdagi foyda qöğozda bölişi mumkin, lekin Erkin Naqd Pul (FCF) — kompaniya hisobiga real tüşayotgan haqiqiy puldir."),
        ],
        "question": "Aksiya tanlaşda siz birinçi bölib qaysi körsatkiçga qaraysiz? 👇",
    },
    {
        "id": "inflation_silent",
        "tag": "MAKRO IQTISODIYOT",
        "cover_title": "INFLYATSIYA PULIÑIZNI QANDAY SEZDIRMASDAN YEYDI?",
        "cover_sub": "Naqd pulda saqlangan $10,000 10 yildan keyin qançaga teñ böladi?",
        "slides": [
            ("01", "YILLIK 5% INFLYATSIYA TA’SIRI", "Bugungi $10,000 puliñiz 10 yildan keyin xarid qobiliyati böyiça atigi $6,139 ga tüşib qoladi — heç narsa sarflamasañiz ham!"),
            ("02", "OLTIN VA AKSIYALAR HIMOYASI", "Tarixan sifatli aksiyalar (S&P 500) va Oltin uzoq muddatda inflyatsiyadan ança tezroq ösib, kapitalniñ real qiymatini saqlab qolgan."),
            ("03", "NEGA MARKAZIY BANKLAR STAVKANI KÖTARADI?", "Inflyatsiya ösganda Fed foiz stavkasini oşiradi — bu kreditni qimmatlaştirib, bozordagi ortiqça pulni sovutadi."),
            ("04", "AMALIY YEÇIM", "Faqat 3-6 oylik favqulodda zaxirani naqd/likvid holatda saqlañ. Qolgan kapital esa albatta işlaşi kerak!"),
        ],
        "question": "Siz jamğarmañizni qaysi aktivda saqlaşni ma’qul körasiz: Oltin, Aksiya yoki Dollar? 👇",
    },
    {
        "id": "crash_strategy",
        "tag": "BOZOR STRATEGIYASI",
        "cover_title": "BOZOR QULAGANDA YIRIK FONDLAR NIMA QILADI?",
        "cover_sub": "Vahima paytida kapitalni saqlaş va köpaytirişniñ 4 qadami",
        "slides": [
            ("01", "KORREKSIYA — BU TABIIY HOL", "S&P 500 tarixan deyarli har yili kamida 1 marta 10% ga pasayadi. Bu bozor sinishi emas, balki normal nafas olişdir."),
            ("02", "DCA (BÖLIB-BÖLIB XARID) STRATEGIYASI", "Hamma pulni bir kunda tikmasdan, har oy aniq bir kunda teñ miqdorda xarid qiliş — örtaca kirish narxini keskin pasaytiradi."),
            ("03", "SIFATLI GIGANTLARGA ÖTIŞ", "Inqirozda kuchsiz kompaniyalar yök böladi, lekin kuçli balansga ega texno va sanoat gigantlari yanada kuçliroq qaytadi."),
            ("04", "EMOTSIYANI ÖÇIRIÑ", "Qizil grafikni körib vahimada sotiş — vaqtinçali zararni abadiy zararga aylantiriş demakdir."),
        ],
        "question": "Bozor -10% ga tüşsa: sotasizmi, kutasizmi yoki qöşimça xarid qilasizmi? 👇",
    },
    {
        "id": "diversification_rule",
        "tag": "PORTFEL BOŞQARUVI",
        "cover_title": "TUXUMLARNI BITTA SAVATGA SOLMAÑ: IDEAL PORTFEL",
        "cover_sub": "Riskni kamaytiriş va barqaror ösiş uçun professional taqsimot",
        "slides": [
            ("01", "BITTA AKSIYA XAVFI", "Hatto eñ yirik kompaniya ham kutilmagan yangilik sabab 1 kunda -20% ga tüşişi mumkin. Yagona aktivga bog‘laniş — katta tavakkal."),
            ("02", "SEKTORLARARO TAQSIMOT", "Texnologiya (AI), Soğliqni saqlaş, Iste’mol va Energetika sektorlarini birlaştirish portfel tebranişini keskin yumşatadi."),
            ("03", "HIMOYA AKTIVLARI (OLTIN + NAQD)", "Portfelniñ 10-20% qismini Oltin va erkin naqd pulda saqlaş — bozor tüşganda arzon xarid qiliş uçun qurol beradi."),
            ("04", "YILIGA 2 MARTA REBALANS", "Juda tez ösib ketgan aktivdan qisman foyda olib, pastroq qolgan sifatli aktivlarni tölğazib borish professional odatdir."),
        ],
        "question": "Sizniñça ideal portfelda neçta kompaniya bölişi kerak? Izohda yozing 👇",
    },
]


def _tg_call(method: str, **kwargs) -> dict:
    r = requests.post(API.format(token=TELEGRAM_BOT_TOKEN, method=method), timeout=90, **kwargs)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram IG Pro xatosi ({method}): {data.get('description')}")
    return data["result"]


def _yahoo_chart(symbol: str, rng: str = "5y", interval: str = "1wk") -> dict | None:
    try:
        r = requests.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
            params={"range": rng, "interval": interval},
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )
        res = r.json()["chart"]["result"][0]
        return res
    except Exception as e:
        log.warning("Yahoo chart (%s, %s) xatosi: %s", symbol, rng, e)
        return None


def _draw_pro_bg(w: int, h: int, accent: tuple[int, int, int]) -> Image.Image:
    canvas = Image.new("RGB", (w, h), BG_TOP)
    d = ImageDraw.Draw(canvas)
    for y in range(h):
        t = y / float(h)
        col = (
            int(BG_TOP[0] + (BG_BOT[0] - BG_TOP[0]) * t),
            int(BG_TOP[1] + (BG_BOT[1] - BG_TOP[1]) * t),
            int(BG_TOP[2] + (BG_BOT[2] - BG_TOP[2]) * t),
        )
        d.line([(0, y), (w, y)], fill=col)

    for x in range(60, w, 90):
        d.line([(x, 0), (x, h)], fill=(17, 32, 58), width=1)
    for y in range(60, h, 90):
        d.line([(0, y), (w, y)], fill=(17, 32, 58), width=1)

    d.rectangle([0, 0, w, 10], fill=GOLD)
    d.rectangle([0, h - 10, w, h], fill=accent)
    return canvas


def _draw_header_footer(d: ImageDraw.ImageDraw, w: int, h: int, tag: str, accent: tuple[int, int, int], top_y: int = 44):
    f_brand = _font(32, bold=True)
    f_pill = _font(24, bold=True)
    f_foot = _font(23, bold=True)

    d.text((54, top_y), "MARKETPULSE", font=f_brand, fill=GOLD)
    hw = int(d.textlength(IG_HANDLE, font=f_pill))
    d.rounded_rectangle([w - hw - 90, top_y - 4, w - 50, top_y + 40], radius=22, fill=(16, 33, 62), outline=accent, width=2)
    d.text((w - hw - 70, top_y + 3), IG_HANDLE, font=f_pill, fill=WHITE)

    tw = int(d.textlength(tag, font=f_pill))
    d.rounded_rectangle([54, top_y + 62, 54 + tw + 36, top_y + 104], radius=12, fill=(accent[0] // 5, accent[1] // 5, accent[2] // 5), outline=accent, width=2)
    d.text((72, top_y + 69), tag, font=f_pill, fill=accent)

    date_s = datetime.now(TASHKENT).strftime("%d.%m.%Y")
    dw = int(d.textlength(date_s, font=f_pill))
    d.text((w - dw - 54, top_y + 69), date_s, font=f_pill, fill=MUTED)

    d.line([(54, h - 98), (w - 54, h - 98)], fill=(32, 56, 94), width=2)
    d.text((54, h - 74), "TELEGRAM: @MarketPulseZK", font=f_foot, fill=MUTED)
    cta = "SAQLAB QÖYIÑ  •  ULAŞIÑ"
    cw = int(d.textlength(cta, font=f_foot))
    d.text((w - cw - 54, h - 74), cta, font=f_foot, fill=GOLD)


# ==============================================================================
# 1. VIRAL "AGAR 5 YIL OLDIN $1,000 TIKKAN BÖLSAÑIZ..." WEALTH GROWTH CHART
# ==============================================================================
def render_wealth_growth_chart(title: str, rows: list[dict], story: bool = False) -> bytes:
    """rows: [{'symbol','name','value','pct','mult'}], sorted desc by value."""
    w, h = (1080, 1920) if story else (1080, 1350)
    top_y = 205 if story else 44
    canvas = _draw_pro_bg(w, h, GOLD)
    d = ImageDraw.Draw(canvas)
    _draw_header_footer(d, w, h, "5 YILLIK REAL NATIJA", GOLD, top_y=top_y)

    f_title = _font(46 if not story else 52, bold=True)
    f_sub = _font(26, bold=False)
    f_name = _font(32, bold=True)
    f_sym = _font(22, bold=True)
    f_val = _font(36, bold=True)
    f_pct = _font(24, bold=True)

    ty = top_y + 126
    for ln in _wrap(d, to_new_uzbek(title), f_title, w - 108)[:2]:
        d.text((54, ty), ln, font=f_title, fill=WHITE)
        ty += 58
    d.text((54, ty + 6), to_new_uzbek("Yahoo Finance real bozor narxlari asosida ($1,000 boshlanğiç kapital)"), font=f_sub, fill=MUTED)

    max_val = max(r["value"] for r in rows) if rows else 1000.0
    start_y = ty + (74 if story else 58)
    row_h = 150 if story else 128
    bar_max_w = w - 140

    for idx, r in enumerate(rows[:6]):
        ry = start_y + idx * (row_h + (22 if story else 14))
        is_top = idx == 0
        bar_col = GOLD if is_top else (GREEN if r["pct"] >= 0 else RED)
        border = GOLD if is_top else CARD_BORDER

        d.rounded_rectangle([54, ry, w - 54, ry + row_h], radius=20, fill=CARD_BG, outline=border, width=3 if is_top else 2)

        # Rank + Name
        rank_txt = f"#{idx + 1}  {r['name']}"
        d.text((78, ry + 18), to_new_uzbek(rank_txt), font=f_name, fill=GOLD if is_top else WHITE)
        d.text((78, ry + 58), f"#{r['symbol']}", font=f_sym, fill=CYAN)

        # Value + % right aligned
        val_txt = f"${r['value']:,.0f}"
        vw = int(d.textlength(val_txt, font=f_val))
        d.text((w - vw - 78, ry + 14), val_txt, font=f_val, fill=GOLD if is_top else WHITE)

        pct_txt = f"{r['pct']:+.0f}%  ({r['mult']:.1f}x)"
        pw = int(d.textlength(pct_txt, font=f_pct))
        d.text((w - pw - 78, ry + 58), pct_txt, font=f_pct, fill=GREEN if r["pct"] >= 0 else RED)

        # Proportional Bar
        bar_y = ry + row_h - 30
        d.rounded_rectangle([78, bar_y, w - 78, bar_y + 14], radius=7, fill=(24, 42, 74))
        frac = max(0.06, min(1.0, r["value"] / max_val))
        fill_w = int((w - 156) * frac)
        d.rounded_rectangle([78, bar_y, 78 + fill_w, bar_y + 14], radius=7, fill=bar_col)

    if story:
        # Story bottom CTA pill (safe zone)
        cta_txt = "BATAFSIL TAHLIL: @MarketPulseZK"
        f_cta = _font(30, bold=True)
        cw = int(d.textlength(cta_txt, font=f_cta))
        bx = (w - cw - 80) // 2
        d.rounded_rectangle([bx, 1650, bx + cw + 80, 1724], radius=36, fill=GOLD)
        d.text((bx + 40, 1669), cta_txt, font=f_cta, fill=BG_TOP)

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=94)
    return buf.getvalue()


def send_wealth_growth_pack(set_idx: int | None = None) -> bool:
    if not instagram_studio.is_enabled():
        return False
    idx = (datetime.now(TASHKENT).timetuple().tm_yday % len(WEALTH_SETS)) if set_idx is None else (set_idx % len(WEALTH_SETS))
    title, items = WEALTH_SETS[idx]
    rows = []
    for sym, name in items:
        res = _yahoo_chart(sym, rng="5y", interval="1mo")
        if not res:
            continue
        closes = [c for c in res.get("indicators", {}).get("quote", [{}])[0].get("close", []) if c]
        if len(closes) < 2:
            continue
        start_p, end_p = closes[0], closes[-1]
        mult = end_p / start_p
        rows.append({
            "symbol": sym.replace("-USD", ""),
            "name": name,
            "value": 1000.0 * mult,
            "pct": (mult - 1.0) * 100.0,
            "mult": mult,
        })
    if len(rows) < 4:
        return False
    rows.sort(key=lambda x: x["value"], reverse=True)

    feed_img = render_wealth_growth_chart(title, rows, story=False)
    story_img = render_wealth_growth_chart(title, rows, story=True)

    lines = [f"• {i}. {r['name']} (#{r['symbol']}): ${r['value']:,.0f} ({r['pct']:+.0f}% | {r['mult']:.1f}x)" for i, r in enumerate(rows, 1)]
    winner = rows[0]
    caption = to_new_uzbek(
        f"💰 Agar 5 yil oldin $1,000 tikkan bölsañiz, bugun qança bölardi?\n\n"
        f"Eñ katta ösişni {winner['name']} (#{winner['symbol']}) körsatdi — $1,000 kapital ${winner['value']:,.0f} ga ({winner['mult']:.1f} barobar!) aylandi 🚀\n\n"
        + "\n".join(lines)
        + "\n\n❓ Siz 5 yil oldin qaysi birini tanlagan bölardiñiz? Izohda yozing 👇\n\n"
        "📌 Postni saqlab qöyiñ va döstlariñizga yuboriñ!\n"
        "📲 Kunlik jonli tahlillar — Telegram: @MarketPulseZK\n\n"
        "#MarketPulse #investitsiya #aksiyalar #moliya #treyding #fondbozori #oltin #uzbekistan #toshkent #biznes"
    )
    return _deliver_album_and_caption(
        [("feed_4x5.jpg", feed_img), ("story_9x16.jpg", story_img)],
        "💰 <b>PRO INSTAGRAM PAKET: 5 YILLIK $1,000 GRAFIGI</b>\n1️⃣ 4:5 Feed Chart  |  2️⃣ 9:16 Story",
        caption,
    )


# ==============================================================================
# 2. GLOBAL TITANS LEADERBOARD (DUNYONIÑ EÑ QIMMAT 10 KOMPANIYASI)
# ==============================================================================
def render_titans_chart(rows: list[dict], story: bool = False) -> bytes:
    w, h = (1080, 1920) if story else (1080, 1350)
    top_y = 205 if story else 44
    canvas = _draw_pro_bg(w, h, CYAN)
    d = ImageDraw.Draw(canvas)
    _draw_header_footer(d, w, h, "GLOBAL GIGANTLAR REYTINGI", CYAN, top_y=top_y)

    f_title = _font(44 if not story else 50, bold=True)
    f_name = _font(26 if not story else 30, bold=True)
    f_val = _font(25 if not story else 28, bold=True)

    ty = top_y + 124
    for ln in _wrap(d, to_new_uzbek("DUNYONIÑ EÑ QIMMAT 10 KOMPANIYASI"), f_title, w - 108)[:2]:
        d.text((54, ty), ln, font=f_title, fill=WHITE)
        ty += 54

    start_y = ty + (36 if story else 20)
    row_h = 104 if story else 82
    gap = 14 if story else 10
    max_cap = max(r["cap"] for r in rows) if rows else 3.5

    for i, r in enumerate(rows[:10]):
        ry = start_y + i * (row_h + gap)
        is_top = i < 3
        d.rounded_rectangle([54, ry, w - 54, ry + row_h], radius=16, fill=CARD_BG, outline=GOLD if i == 0 else CARD_BORDER, width=2)

        d.text((74, ry + (16 if story else 12)), f"{i + 1:2d}. {r['name']} (#{r['symbol']})", font=f_name, fill=GOLD if is_top else WHITE)

        right_txt = f"${r['cap']:.2f}T   |   ${r['price']:,.1f} ({r['pct']:+.1f}%)"
        rw = int(d.textlength(right_txt, font=f_val))
        d.text((w - rw - 74, ry + (16 if story else 12)), right_txt, font=f_val, fill=GREEN if r["pct"] >= 0 else RED)

        bar_y = ry + row_h - (24 if story else 20)
        d.rounded_rectangle([74, bar_y, w - 74, bar_y + 10], radius=5, fill=(24, 42, 74))
        fw = int((w - 148) * max(0.08, r["cap"] / max_cap))
        d.rounded_rectangle([74, bar_y, 74 + fw, bar_y + 10], radius=5, fill=GOLD if i == 0 else CYAN)

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=94)
    return buf.getvalue()


def send_global_titans_pack() -> bool:
    if not instagram_studio.is_enabled():
        return False
    rows = []
    for sym, name, approx_cap in GLOBAL_TITANS:
        res = _yahoo_chart(sym, rng="5d", interval="1d")
        price, pct = 0.0, 0.0
        if res:
            meta = res.get("meta", {})
            price = float(meta.get("regularMarketPrice") or 0)
            prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or price or 1)
            pct = ((price - prev) / prev) * 100.0 if prev else 0.0
        rows.append({"symbol": sym, "name": name, "cap": approx_cap, "price": price, "pct": pct})

    feed_img = render_titans_chart(rows, story=False)
    story_img = render_titans_chart(rows, story=True)

    top3 = ", ".join(f"#{r['symbol']} (${r['cap']:.2f}T)" for r in rows[:3])
    caption = to_new_uzbek(
        f"🏆 Dunyoniñ eñ qimmat 10 kompaniyasi — bugungi jonli reyting!\n\n"
        f"Kuçli uçlik: {top3} — ularning umumiy qiymati $10 trilliondan oşadi 🌍\n\n"
        "AI inqilobi va bulutli texnologiyalar texno-gigantlarni global iqtisodiyot markaziga olib çiqdi.\n\n"
        "❓ Sizniñça 2030-yilga borib 1-örinda qaysi kompaniya böladi? Izohda yozing 👇\n\n"
        "📌 Saqlab qöyiñ!\n"
        "📲 Real-time fond bozori tahlillari — Telegram: @MarketPulseZK\n\n"
        "#MarketPulse #NVDA #AAPL #MSFT #aksiyalar #investitsiya #moliya #fondbozori #uzbekistan #biznes"
    )
    return _deliver_album_and_caption(
        [("titans_feed_4x5.jpg", feed_img), ("titans_story_9x16.jpg", story_img)],
        "🏆 <b>PRO INSTAGRAM PAKET: TOP-10 GLOBAL GIGANTLAR</b>\n1️⃣ 4:5 Feed Chart  |  2️⃣ 9:16 Story",
        caption,
    )


# ==============================================================================
# 3. PRO CANDLESTICK + EMA20/50 + RSI(14) INSTAGRAM CHART
# ==============================================================================
def _ema(vals: list[float], period: int) -> list[float]:
    k = 2.0 / (period + 1)
    out = [vals[0]]
    for v in vals[1:]:
        out.append(v * k + out[-1] * (1.0 - k))
    return out


def _rsi(vals: list[float], period: int = 14) -> float:
    if len(vals) <= period:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(vals)):
        diff = vals[i] - vals[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_g = sum(gains[-period:]) / period
    avg_l = sum(losses[-period:]) / period
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return 100.0 - (100.0 / (1.0 + rs))


def render_pro_candlestick_card(sym: str, name: str, candles: list[dict], rsi_val: float, story: bool = False) -> bytes:
    w, h = (1080, 1920) if story else (1080, 1350)
    top_y = 205 if story else 44
    canvas = _draw_pro_bg(w, h, CYAN)
    d = ImageDraw.Draw(canvas)
    _draw_header_footer(d, w, h, "PRO TEXNIK GRAFIK", CYAN, top_y=top_y)

    last = candles[-1]["c"]
    prev = candles[-2]["c"] if len(candles) > 1 else last
    day_pct = ((last - prev) / prev) * 100.0 if prev else 0.0
    closes = [c["c"] for c in candles]
    ema20 = _ema(closes, 20)
    ema50 = _ema(closes, 50)
    hi_52 = max(c["h"] for c in candles)
    lo_52 = min(c["l"] for c in candles)

    f_title = _font(46, bold=True)
    f_price = _font(48, bold=True)
    f_sub = _font(26, bold=True)
    f_sm = _font(22, bold=True)

    ty = top_y + 124
    d.text((54, ty), f"{name}  (#{sym.replace('-USD','')})", font=f_title, fill=WHITE)
    p_txt = f"${last:,.2f}"
    d.text((54, ty + 58), p_txt, font=f_price, fill=GOLD)
    pw = int(d.textlength(p_txt, font=f_price))
    d.text((54 + pw + 24, ty + 72), f"{day_pct:+.2f}%", font=_font(32, bold=True), fill=GREEN if day_pct >= 0 else RED)

    # Chart Panel
    cx1, cy1 = 54, ty + 145
    cx2, cy2 = w - 54, (1320 if story else 1045)
    d.rounded_rectangle([cx1, cy1, cx2, cy2], radius=22, fill=(10, 20, 40), outline=CARD_BORDER, width=2)

    view = candles[-45:]
    e20_v = ema20[-len(view):]
    e50_v = ema50[-len(view):]
    p_min = min(min(c["l"] for c in view), min(e20_v), min(e50_v)) * 0.992
    p_max = max(max(c["h"] for c in view), max(e20_v), max(e50_v)) * 1.008
    span = max(1e-6, p_max - p_min)

    pad_l, pad_r, pad_t, pad_b = 26, 98, 36, 42
    plot_w = (cx2 - cx1) - pad_l - pad_r
    plot_h = (cy2 - cy1) - pad_t - pad_b

    def py(val: float) -> int:
        return int(cy1 + pad_t + plot_h * (1.0 - (val - p_min) / span))

    # Horizontal grid + right price labels
    for i in range(5):
        v = p_min + span * (i / 4.0)
        yy = py(v)
        d.line([(cx1 + pad_l, yy), (cx2 - pad_r, yy)], fill=(24, 42, 74), width=1)
        d.text((cx2 - pad_r + 10, yy - 12), f"${v:,.0f}" if v >= 100 else f"${v:,.2f}", font=f_sm, fill=MUTED)

    # Candlesticks
    step = plot_w / float(len(view))
    cw = max(5, int(step * 0.58))
    for i, c in enumerate(view):
        mx = int(cx1 + pad_l + (i + 0.5) * step)
        col = GREEN if c["c"] >= c["o"] else RED
        d.line([(mx, py(c["h"])), (mx, py(c["l"]))], fill=col, width=2)
        y1, y2 = py(c["o"]), py(c["c"])
        top_b, bot_b = min(y1, y2), max(y1, y2)
        if bot_b - top_b < 2:
            bot_b = top_b + 2
        d.rectangle([mx - cw // 2, top_b, mx + cw // 2, bot_b], fill=col)

    # EMA20 (Gold) & EMA50 (Cyan)
    pts20 = [(int(cx1 + pad_l + (i + 0.5) * step), py(e20_v[i])) for i in range(len(view))]
    pts50 = [(int(cx1 + pad_l + (i + 0.5) * step), py(e50_v[i])) for i in range(len(view))]
    d.line(pts20, fill=GOLD, width=3)
    d.line(pts50, fill=CYAN, width=3)

    # Legend inside chart
    d.text((cx1 + 28, cy1 + 12), "EMA20", font=f_sm, fill=GOLD)
    d.text((cx1 + 120, cy1 + 12), "EMA50", font=f_sm, fill=CYAN)

    # Metrics Row below chart
    my = cy2 + 28
    trend = "KUÇLI ÖSIŞ (BULLISH)" if last > ema20[-1] > ema50[-1] else ("BOSIM OSTIDA (BEARISH)" if last < ema20[-1] < ema50[-1] else "MUVOZANAT (NEUTRAL)")
    t_col = GREEN if "BULLISH" in trend else (RED if "BEARISH" in trend else GOLD)

    cards = [
        ("RSI (14)", f"{rsi_val:.1f}", RED if rsi_val > 70 else (GREEN if rsi_val < 30 else CYAN)),
        ("TREND HOLATI", trend.split("(")[0].strip(), t_col),
        ("QÖLLAB-QUVVATLAŞ", f"${lo_52:,.2f}", GOLD),
    ]
    bw = (w - 108 - 32) // 3
    for i, (lbl, val, col) in enumerate(cards):
        bx = 54 + i * (bw + 16)
        d.rounded_rectangle([bx, my, bx + bw, my + 120], radius=18, fill=CARD_BG, outline=CARD_BORDER, width=2)
        d.text((bx + 20, my + 18), to_new_uzbek(lbl), font=f_sm, fill=MUTED)
        d.text((bx + 20, my + 58), to_new_uzbek(val), font=_font(28, bold=True), fill=col)

    if story:
        cta_txt = "JONLI SIGNALLAR: @MarketPulseZK"
        f_cta = _font(30, bold=True)
        cw_t = int(d.textlength(cta_txt, font=f_cta))
        bx = (w - cw_t - 80) // 2
        d.rounded_rectangle([bx, 1650, bx + cw_t + 80, 1724], radius=36, fill=GOLD)
        d.text((bx + 40, 1669), cta_txt, font=f_cta, fill=BG_TOP)

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=94)
    return buf.getvalue()


def send_pro_candlestick_pack(symbol: str | None = None) -> bool:
    if not instagram_studio.is_enabled():
        return False
    if symbol:
        sym = symbol.upper()
        name = dict(PRO_CHART_STOCKS).get(sym, sym)
    else:
        idx = datetime.now(TASHKENT).timetuple().tm_yday % len(PRO_CHART_STOCKS)
        sym, name = PRO_CHART_STOCKS[idx]

    res = _yahoo_chart(sym, rng="6mo", interval="1d")
    if not res:
        return False
    q = res.get("indicators", {}).get("quote", [{}])[0]
    opens, highs, lows, closes = q.get("open", []), q.get("high", []), q.get("low", []), q.get("close", [])
    candles = []
    for o, hi, lo, c in zip(opens, highs, lows, closes):
        if None not in (o, hi, lo, c):
            candles.append({"o": float(o), "h": float(hi), "l": float(lo), "c": float(c)})
    if len(candles) < 30:
        return False

    rsi_val = _rsi([c["c"] for c in candles])
    feed_img = render_pro_candlestick_card(sym, name, candles, rsi_val, story=False)
    story_img = render_pro_candlestick_card(sym, name, candles, rsi_val, story=True)

    clean_sym = sym.replace("-USD", "")
    last = candles[-1]["c"]
    caption = to_new_uzbek(
        f"📈 {name} (#{clean_sym}) — Bugungi Pro Texnik Grafik!\n\n"
        f"• Joriy narx: ${last:,.2f}\n"
        f"• RSI (14) indikatori: {rsi_val:.1f}\n"
        f"• Grafikda EMA20 (oltin) va EMA50 (moviy) dinamik chiziqlari aniq körsatilgan.\n\n"
        f"❓ Sizniñça #{clean_sym} keyingi haftada yuqoriga çiqadimi yoki korreksiya beradimi? Izohda yozing 👇\n\n"
        "📌 Grafikni saqlab qöyiñ!\n"
        "📲 Har kuni real-time grafiklar — Telegram: @MarketPulseZK\n\n"
        f"#MarketPulse #{clean_sym} #texniktahlil #treyding #aksiyalar #investitsiya #moliya #uzbekistan"
    )
    return _deliver_album_and_caption(
        [(f"{clean_sym}_feed_4x5.jpg", feed_img), (f"{clean_sym}_story_9x16.jpg", story_img)],
        f"📈 <b>PRO INSTAGRAM PAKET: #{clean_sym} TEXNIK GRAFIK</b>\n1️⃣ 4:5 Feed Chart  |  2️⃣ 9:16 Story",
        caption,
    )


# ==============================================================================
# 4. 4-SLIDE SWIPEABLE INSTAGRAM CAROUSEL (1080x1350)
# ==============================================================================
def render_carousel_slides(carousel: dict) -> list[bytes]:
    w, h = 1080, 1350
    out = []

    # Slide 1: Viral Cover
    c1 = _draw_pro_bg(w, h, GOLD)
    d1 = ImageDraw.Draw(c1)
    _draw_header_footer(d1, w, h, carousel["tag"], GOLD, top_y=48)

    f_big = _font(64, bold=True)
    f_sub = _font(32, bold=False)
    f_swipe = _font(30, bold=True)

    # Gold vertical accent bar
    d1.rounded_rectangle([54, 270, 68, 760], radius=6, fill=GOLD)
    ty = 270
    for ln in _wrap(d1, to_new_uzbek(carousel["cover_title"]), f_big, w - 150)[:5]:
        d1.text((96, ty), ln, font=f_big, fill=WHITE)
        ty += 80

    sy = max(ty + 40, 790)
    for ln in _wrap(d1, to_new_uzbek(carousel["cover_sub"]), f_sub, w - 130)[:3]:
        d1.text((54, sy), ln, font=f_sub, fill=MUTED)
        sy += 44

    # Swipe CTA pill
    sw_txt = "KEYINGI SLAYDGA SURING  →"
    sww = int(d1.textlength(sw_txt, font=f_swipe))
    d1.rounded_rectangle([54, 1080, 54 + sww + 72, 1154], radius=36, fill=GOLD)
    d1.text((90, 1098), sw_txt, font=f_swipe, fill=BG_TOP)

    buf1 = io.BytesIO()
    c1.save(buf1, format="JPEG", quality=94)
    out.append(buf1.getvalue())

    # Slides 2 & 3: 2 structured cards per slide (clean, scannable!)
    slides_data = carousel["slides"]
    pairs = [slides_data[0:2], slides_data[2:4]]
    for page_idx, pair in enumerate(pairs, start=2):
        cs = _draw_pro_bg(w, h, CYAN)
        ds = ImageDraw.Draw(cs)
        _draw_header_footer(ds, w, h, f"{carousel['tag']}  •  {page_idx}/4", CYAN, top_y=48)

        cy = 215
        for num, heading, body in pair:
            ds.rounded_rectangle([54, cy, w - 54, cy + 445], radius=26, fill=CARD_BG, outline=CARD_BORDER, width=2)
            # Number badge
            ds.rounded_rectangle([84, cy + 32, 168, cy + 98], radius=16, fill=GOLD)
            ds.text((104, cy + 44), num, font=_font(36, bold=True), fill=BG_TOP)

            # Heading
            hy = cy + 34
            for ln in _wrap(ds, to_new_uzbek(heading), _font(36, bold=True), w - 260)[:2]:
                ds.text((192, hy), ln, font=_font(36, bold=True), fill=WHITE)
                hy += 44

            # Body
            by = max(hy + 26, cy + 130)
            for raw_ln in to_new_uzbek(body).splitlines():
                for ln in _wrap(ds, raw_ln, _font(30, bold=False), w - 168):
                    if by > cy + 400:
                        break
                    ds.text((84, by), ln, font=_font(30, bold=False), fill=(228, 238, 252))
                    by += 42
                by += 6
            cy += 480

        bufs = io.BytesIO()
        cs.save(bufs, format="JPEG", quality=94)
        out.append(bufs.getvalue())

    # Slide 4: Summary + Save/Follow CTA
    c4 = _draw_pro_bg(w, h, GOLD)
    d4 = ImageDraw.Draw(c4)
    _draw_header_footer(d4, w, h, f"{carousel['tag']}  •  4/4", GOLD, top_y=48)

    d4.rounded_rectangle([54, 260, w - 54, 960], radius=30, fill=CARD_BG, outline=GOLD, width=3)
    d4.text((96, 320), "FOYDALI BÖLDIMI?", font=_font(58, bold=True), fill=GOLD)
    cta_lines = [
        "1. Postni SAQLAB QÖYIÑ — kerak paytda qayta öqiş uçun",
        "2. Investitsiyaga qiziqadigan döstiñizga ULAŞIÑ",
        "3. Har kuni real-time bozor signallari va bepul 100 darslik Moliya Akademiyasi — Telegram kanalimizda!",
    ]
    yy = 435
    for line in cta_lines:
        for ln in _wrap(d4, to_new_uzbek(line), _font(34, bold=False), w - 200):
            d4.text((96, yy), ln, font=_font(34, bold=False), fill=WHITE)
            yy += 48
        yy += 24

    pill = "TELEGRAM: @MarketPulseZK"
    pw = int(d4.textlength(pill, font=_font(36, bold=True)))
    bx = (w - pw - 90) // 2
    d4.rounded_rectangle([bx, 1040, bx + pw + 90, 1130], radius=44, fill=GOLD)
    d4.text((bx + 45, 1063), pill, font=_font(36, bold=True), fill=BG_TOP)

    buf4 = io.BytesIO()
    c4.save(buf4, format="JPEG", quality=94)
    out.append(buf4.getvalue())
    return out


def send_carousel_pack(carousel_idx: int | None = None) -> bool:
    if not instagram_studio.is_enabled():
        return False
    idx = (datetime.now(TASHKENT).timetuple().tm_yday % len(CAROUSELS_DB)) if carousel_idx is None else (carousel_idx % len(CAROUSELS_DB))
    car = CAROUSELS_DB[idx]
    slides = render_carousel_slides(car)

    caption = to_new_uzbek(
        f"💎 {car['cover_title']}\n\n"
        f"{car['cover_sub']}.\n"
        "Batafsil bilib oliş uçun slaydlarni öñdan çapga suring 👉\n\n"
        f"❓ {car['question']}\n\n"
        "📌 Postni SAQLAB QÖYIÑ va @marketpulse_world ga obuna böliñ!\n"
        "📲 Kunlik jonli fond bozori tahlillari — Telegram: @MarketPulseZK\n\n"
        "#MarketPulse #moliyaviysavodxonlik #investitsiya #moliya #aksiyalar #treyding #biznes #uzbekistan #toshkent"
    )
    return _deliver_album_and_caption(
        [(f"carousel_slide_{i}.jpg", b) for i, b in enumerate(slides, 1)],
        f"💎 <b>PRO INSTAGRAM KARUSEL (4 SLAYD)</b>\n"
        "Barcha 4 ta rasmni saqlab, Instagram’da bitta Karusel (albom) qilib joylañ!",
        caption,
    )


def _deliver_album_and_caption(files_list: list[tuple[str, bytes]], header_html: str, ig_caption: str) -> bool:
    chat_id = instagram_studio.get_admin_chat_id()
    try:
        media = []
        files = {}
        for i, (fname, fbytes) in enumerate(files_list):
            key = f"photo_{i}"
            item = {"type": "photo", "media": f"attach://{key}"}
            if i == 0:
                item["caption"] = to_new_uzbek(header_html)
                item["parse_mode"] = "HTML"
            media.append(item)
            files[key] = (fname, fbytes, "image/jpeg")

        _tg_call("sendMediaGroup", data={"chat_id": chat_id, "media": json.dumps(media)}, files=files)
        safe_cap = html.escape(ig_caption[:3800])
        _tg_call(
            "sendMessage",
            data={
                "chat_id": chat_id,
                "text": f"📋 <b>Instagram Caption (1 marta bosib nusxalañ):</b>\n\n<pre>{safe_cap}</pre>",
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )
        log.info("Instagram Pro paket adminga (%s) yuborildi!", chat_id)
        return True
    except Exception as e:
        log.warning("Instagram Pro yuborish xatosi: %s", e)
        return False


def process_scheduled_ig_pro():
    """Kunlik 4 ta Instagram Pro paketni avtomatik jadval böyiça faqat adminga yuboradi."""
    if not instagram_studio.is_enabled():
        return
    now = datetime.now(TASHKENT)
    today = now.strftime("%Y-%m-%d")

    # 1. 09:30-11:30 — 5 yillik $1,000 Wealth Growth Chart
    if 9 <= now.hour <= 11 and not db.is_feature_done("ig_pro_wealth", today):
        if send_wealth_growth_pack():
            db.mark_feature_done("ig_pro_wealth", today)

    # 2. 13:00-15:00 — Global Titans Top-10 Chart
    if 13 <= now.hour <= 15 and not db.is_feature_done("ig_pro_titans", today):
        if send_global_titans_pack():
            db.mark_feature_done("ig_pro_titans", today)

    # 3. 16:30-18:30 — Pro Candlestick Technical Chart
    if 16 <= now.hour <= 18 and not db.is_feature_done("ig_pro_chart", today):
        if send_pro_candlestick_pack():
            db.mark_feature_done("ig_pro_chart", today)

    # 4. 20:30-22:30 — 4-Slide Viral Finance Carousel
    if 20 <= now.hour <= 22 and not db.is_feature_done("ig_pro_carousel", today):
        if send_carousel_pack():
            db.mark_feature_done("ig_pro_carousel", today)
