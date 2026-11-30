"""V3 Multi-Source Editorial Media Fetcher (Openverse + Wikipedia + Wikimedia Commons).

Har bir sahna uchun bir-biridan TUBDAN FARQ QILUVCHI zamonaviy, mavzuga 100% mos HD tasvirlar yuklaydi.
Hech qachon har bir sahnada bir xil birja fonini takrorlamaydi!
"""
import io
import logging
import requests
from PIL import Image, ImageOps

log = logging.getLogger("media_fetcher")

HEADERS = {"User-Agent": "MarketPulseVideoBot/3.0 (https://t.me/MarketPulseZK)"}
BAD_PATTERNS = (
    "logo", "icon", "flag_of", "map_of", "coat_of_arms", "signature",
    ".svg", ".gif", "placeholder", "diagram", "blank", "avatar",
)

# Turli sahnalar uchun xilma-xil zamonaviy zaxira mavzular (hech qachon bir xil birja takrorlanmaydi!)
DIVERSE_FALLBACKS = [
    "modern glass skyscraper architecture night city",
    "microchip semiconductor silicon wafer technology",
    "gold bullion bars luxury finance vault",
    "container ship cargo port global trade",
    "data center server room glowing blue lights",
    "modern corporate boardroom business strategy",
    "smartphone digital banking modern dark desk",
    "industrial robotics automated factory future",
    "historic university library classic books wealth",
    "aerial metropolitan financial city skyline sunset",
]


def _search_urls(query: str) -> list[str]:
    if not query:
        return []
    urls, seen = [], set()

    def add(u: str):
        low = (u or "").lower()
        if not u or u in seen:
            return
        if any(b in low for b in BAD_PATTERNS):
            return
        seen.add(u)
        urls.append(u)

    # 1. Openverse (zamonaviy editorial Flickr/Unsplash/CC HD fotosuratlar — kalitsiz!)
    try:
        r = requests.get(
            "https://api.openverse.org/v1/images/",
            params={"q": query, "page_size": 8, "mature": "false"},
            headers=HEADERS,
            timeout=10,
        )
        if r.status_code == 200:
            for item in r.json().get("results", []):
                w, h = item.get("width") or 0, item.get("height") or 0
                src = item.get("url") or ""
                if src and w >= 650 and h >= 420:
                    add(src)
    except Exception:
        pass

    # 2. Wikipedia pageimages (kompaniya bosh ofislari, shaxslar, tarixiy voqealar uchun a'lo)
    try:
        r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": query,
                "gsrlimit": 5,
                "prop": "pageimages",
                "piprop": "original",
                "format": "json",
            },
            headers=HEADERS,
            timeout=10,
        ).json()
        pages = sorted(r.get("query", {}).get("pages", {}).values(), key=lambda x: x.get("index", 99))
        for p in pages:
            orig = p.get("original", {})
            src = orig.get("source", "")
            w, h = orig.get("width", 0), orig.get("height", 0)
            if src and w >= 600 and h >= 400:
                add(src)
    except Exception:
        pass

    # 3. Wikimedia Commons bitmap search
    try:
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": f"filetype:bitmap {query}",
                "gsrnamespace": 6,
                "gsrlimit": 6,
                "prop": "imageinfo",
                "iiprop": "url|dimensions",
                "iiurlwidth": 1280,
                "format": "json",
            },
            headers=HEADERS,
            timeout=10,
        ).json()
        pages = sorted(r.get("query", {}).get("pages", {}).values(), key=lambda x: x.get("index", 99))
        for p in pages:
            ii = (p.get("imageinfo") or [{}])[0]
            src = ii.get("thumburl") or ii.get("url", "")
            w, h = ii.get("width", 0), ii.get("height", 0)
            if src and w >= 600 and h >= 400:
                add(src)
    except Exception:
        pass

    return urls


def fetch_scene_photo(
    query: str,
    fallback_query: str,
    used_urls: set,
    target_w: int = 820,
    target_h: int = 1400,
    scene_idx: int = 0,
) -> Image.Image | None:
    """Har bir sahna uchun noyob, xilma-xil, zamonaviy HD kadr yuklaydi."""
    diverse_fb = DIVERSE_FALLBACKS[scene_idx % len(DIVERSE_FALLBACKS)]
    for q in (query, fallback_query, diverse_fb):
        if not q:
            continue
        for url in _search_urls(q):
            if url in used_urls:
                continue
            try:
                r = requests.get(url, headers=HEADERS, timeout=12)
                if r.status_code != 200 or len(r.content) < 18000:
                    continue
                im = Image.open(io.BytesIO(r.content)).convert("RGB")
                if im.width < 500 or im.height < 350:
                    continue
                used_urls.add(url)
                centering = (0.5, 0.25) if im.height >= im.width * 0.8 else (0.5, 0.45)
                fitted = ImageOps.fit(im, (target_w, target_h), method=Image.Resampling.LANCZOS, centering=centering)
                log.info("Sahna #%d fotosi topildi ('%s'): %s", scene_idx + 1, q[:32], url[:65])
                return fitted
            except Exception:
                continue
    return None
