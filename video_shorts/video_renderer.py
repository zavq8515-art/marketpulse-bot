"""Bloomberg / Netflix Mini-Documentary 9:16 (720x1280, 24fps) animatsiyali hujjatli video renderer.

Har bir sahnada real tarixiy/kompaniya fotosurati + silliq Ken Burns kamera harakati +
sahnalararo 0.25s crossfade o'tish + ovozsiz ham 100% tushunarli vizual fakt kartasi +
ixtiyoriy shaffof mini-grafik + Karaoke sinxron o'zbekcha subtitrlar!
Server CPU/RAM uchun optimallashtirilgan (720x1280, 24fps, -threads 2).
"""
import logging
import math
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from media_fetcher import fetch_scene_photo
from tts_engine import get_ffmpeg_exe
from uz_alphabet import to_new_uzbek

log = logging.getLogger("video_renderer")

W, H = 720, 1280
FPS = 24

NAVY_TOP = (5, 13, 30)
NAVY_BOT = (10, 24, 52)
WHITE = (248, 250, 255)
GREY = (182, 198, 222)

ACCENTS = {
    "gold": (255, 195, 0),
    "green": (34, 211, 130),
    "red": (248, 81, 100),
    "cyan": (0, 212, 255),
}

FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
FONT_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
]

_FONT_CACHE = {}


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for path in (FONT_BOLD_CANDIDATES if bold else FONT_REG_CANDIDATES):
        if os.path.exists(path):
            f = ImageFont.truetype(path, size)
            _FONT_CACHE[key] = f
            return f
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if draw.textlength(test, font=font) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _build_vignette_overlay() -> Image.Image:
    """Yuqori va pastki qismni silliq qoraytiruvchi kino-vinyetka (real foto o'rtada tiniq ko'rinadi)."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for y in range(H):
        if y < 185:
            alpha = int(225 * (1.0 - y / 185.0))
        elif y < 520:
            alpha = 28
        elif y < 780:
            t = (y - 520) / 260.0
            alpha = int(28 + 205 * (t ** 1.35))
        else:
            alpha = 238
        d.line([(0, y), (W, y)], fill=(5, 12, 26, alpha))
    return ov


def _build_fallback_bg(w: int, h: int) -> Image.Image:
    bg = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(bg)
    for y in range(h):
        t = y / float(h)
        col = tuple(int(NAVY_TOP[i] + (NAVY_BOT[i] - NAVY_TOP[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=col)
    for x in range(0, w, 64):
        d.line([(x, 0), (x, h)], fill=(15, 32, 66), width=1)
    for y in range(0, h, 64):
        d.line([(0, y), (w, y)], fill=(15, 32, 66), width=1)
    return bg


def _ken_burns_crop(photo: Image.Image, prog: float, mode: int) -> Image.Image:
    """Real fotosuratga silliq kino kamera harakati (Zoom-in / Zoom-out / Pan) qo'llaydi."""
    pw, ph = photo.size  # 820 x 1400 atrofida
    p = max(0.0, min(1.0, prog))
    if mode % 4 == 0:
        # Silliq yaqinlashish (Zoom-in)
        scale = 1.0 - 0.08 * p
        cw, ch = int(W * scale), int(H * scale)
        cx = (pw - cw) // 2
        cy = int((ph - ch) * (0.28 + 0.08 * p))
    elif mode % 4 == 1:
        # Chapdan o'ngga silliq pan + yengil zoom
        cw, ch = int(W * 0.94), int(H * 0.94)
        cx = int((pw - cw) * (0.15 + 0.70 * p))
        cy = (ph - ch) // 3
    elif mode % 4 == 2:
        # Silliq uzoqlashish (Zoom-out)
        scale = 0.92 + 0.08 * p
        cw, ch = int(W * scale), int(H * scale)
        cx = (pw - cw) // 2
        cy = int((ph - ch) * (0.36 - 0.08 * p))
    else:
        # O'ngdan chapga silliq pan
        cw, ch = int(W * 0.94), int(H * 0.94)
        cx = int((pw - cw) * (0.85 - 0.70 * p))
        cy = (ph - ch) // 3

    cx = max(0, min(pw - cw, cx))
    cy = max(0, min(ph - ch, cy))
    return photo.crop((cx, cy, cx + cw, cy + ch)).resize((W, H), Image.Resampling.BILINEAR)


def _draw_compact_chart(d: ImageDraw.ImageDraw, x1: int, y1: int, x2: int, y2: int, chart_type: str, values: list[float], accent: tuple, anim: float):
    """Raqamli sahnalarda silliq animatsiyali shaffof mini-grafik."""
    d.rounded_rectangle([x1, y1, x2, y2], radius=14, fill=(8, 18, 38, 210), outline=(42, 74, 128, 220), width=2)
    gx1, gy1, gx2, gy2 = x1 + 22, y1 + 18, x2 - 22, y2 - 18
    vals = [float(v) for v in (values or [20, 45, 65, 82, 100])]
    vmin, vmax = min(vals), max(vals)
    if vmax == vmin:
        vmax = vmin + 1.0
    v_lo = min(0.0, vmin) if chart_type in ("bars", "compare") else vmin - (vmax - vmin) * 0.15
    v_hi = vmax + (vmax - vmin) * 0.15
    span = max(v_hi - v_lo, 0.01)
    ease = 1.0 - (1.0 - min(1.0, max(0.0, anim))) ** 3

    if chart_type in ("bars", "compare"):
        n = len(vals)
        bw = max(12, int((gx2 - gx1) / (n * 1.65)))
        gap = int((gx2 - gx1 - bw * n) / max(n - 1, 1))
        for i, v in enumerate(vals):
            bx1 = gx1 + i * (bw + gap)
            bh = int(((v - v_lo) / span) * (gy2 - gy1) * ease)
            col = accent if i == n - 1 else (52, 122, 210)
            d.rounded_rectangle([bx1, gy2 - max(6, bh), bx1 + bw, gy2], radius=5, fill=col)
    else:
        n = len(vals)
        pts = [(int(gx1 + i * ((gx2 - gx1) / max(n - 1, 1))), int(gy2 - ((v - v_lo) / span) * (gy2 - gy1))) for i, v in enumerate(vals)]
        prog = ease * (n - 1)
        draw_pts = [pts[0]]
        for s_idx in range(n - 1):
            if prog >= s_idx + 1:
                draw_pts.append(pts[s_idx + 1])
            elif prog > s_idx:
                frac = prog - s_idx
                draw_pts.append((
                    int(pts[s_idx][0] + (pts[s_idx + 1][0] - pts[s_idx][0]) * frac),
                    int(pts[s_idx][1] + (pts[s_idx + 1][1] - pts[s_idx][1]) * frac),
                ))
                break
        if len(draw_pts) >= 2:
            d.line(draw_pts, fill=accent, width=5)
        for px, py in draw_pts:
            d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=WHITE, outline=accent, width=2)


def _group_subtitles(word_timings: list[dict], max_words: int = 4) -> list[dict]:
    chunks, cur = [], []
    for wt in word_timings:
        if cur and (len(cur) >= max_words or cur[-1]["scene_idx"] != wt["scene_idx"]):
            chunks.append({"start": cur[0]["start"], "end": cur[-1]["end"], "words": cur})
            cur = []
        cur.append(wt)
    if cur:
        chunks.append({"start": cur[0]["start"], "end": cur[-1]["end"], "words": cur})
    return chunks


def _draw_subtitles(d: ImageDraw.ImageDraw, t: float, sub_chunks: list[dict], accent: tuple):
    active = None
    for ch in sub_chunks:
        if ch["start"] - 0.05 <= t <= ch["end"] + 0.16:
            active = ch
            break
    if not active:
        return

    words = active["words"]
    font = _font(36, bold=True)
    full_txt = " ".join(w["word"] for w in words)
    max_w = W - 96
    lines_words = [words] if d.textlength(full_txt, font=font) <= max_w else [words[: max(1, len(words) // 2)], words[max(1, len(words) // 2):]]

    line_h = 46
    box_h = len(lines_words) * line_h + 28
    box_w = min(W - 56, max(int(d.textlength(" ".join(w["word"] for w in lw), font=font)) for lw in lines_words) + 56)
    bx1 = (W - box_w) // 2
    by1 = 1045 - (box_h // 2)
    d.rounded_rectangle([bx1, by1, bx1 + box_w, by1 + box_h], radius=18, fill=(5, 11, 22, 232), outline=accent, width=2)

    cur_y = by1 + 13
    for lw in lines_words:
        line_str = " ".join(w["word"] for w in lw)
        cur_x = (W - d.textlength(line_str, font=font)) / 2.0
        for w in lw:
            is_spoken = w["start"] - 0.04 <= t <= w["end"] + 0.08
            d.text((cur_x, cur_y), w["word"], font=font, fill=ACCENTS["gold"] if is_spoken else WHITE)
            cur_x += d.textlength(w["word"] + " ", font=font)
        cur_y += line_h


def render_video(
    script: dict,
    tts_data: dict,
    bgm_wav: Path,
    out_mp4: Path,
    preview_dir: Path | None = None,
) -> Path:
    """720x1280 24fps H.264 MP4 + Studiya ovozi + Real foto Ken Burns hujjatli videosini yaratadi."""
    ffmpeg = get_ffmpeg_exe()
    scenes = script["scenes"]
    scene_timings = tts_data["scene_timings"]
    sub_chunks = _group_subtitles(tts_data["word_timings"], max_words=4)
    total_dur = tts_data["total_duration"]
    total_frames = int(math.ceil(total_dur * FPS))
    category = to_new_uzbek(script.get("category", "MOLIYA"))
    for sc in scenes:
        sc["headline"] = to_new_uzbek(sc.get("headline", ""))
        sc["big_stat"] = to_new_uzbek(sc.get("big_stat", ""))
        sc["visual_caption"] = to_new_uzbek(sc.get("visual_caption", ""))

    # 1. Har bir sahna uchun noyob, xilma-xil REAL HD fotosuratni oldindan yuklab olamiz
    used_urls = set()
    scene_photos = []
    fallback_bg = _build_fallback_bg(820, 1400)
    for idx_sc, sc in enumerate(scenes):
        photo = fetch_scene_photo(
            sc.get("visual_query", ""),
            script.get("video_title", ""),
            used_urls,
            target_w=820,
            target_h=1400,
            scene_idx=idx_sc,
        )
        scene_photos.append(photo if photo is not None else fallback_bg)

    vignette = _build_vignette_overlay()
    crossfade_sec = 0.25

    cmd = [
        ffmpeg, "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}",
        "-r", str(FPS),
        "-i", "pipe:0",
        "-i", str(tts_data["voice_wav"]),
        "-i", str(bgm_wav),
        "-filter_complex",
        "[1:a]volume=1.08[v];[2:a]volume=0.14[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2[aout]",
        "-map", "0:v:0",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "22",
        "-threads", "2",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]

    log.info("Hujjatli video render boshlandi: %d kadr (%.1fs, 720x1280 @ %dfps)", total_frames, total_dur, FPS)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    snap_frames = {int(total_frames * 0.14), int(total_frames * 0.50), int(total_frames * 0.84)} if preview_dir else set()

    try:
        for f_idx in range(total_frames):
            t = f_idx / float(FPS)

            st = scene_timings[-1]
            for item in scene_timings:
                if item["start"] <= t < item["end"]:
                    st = item
                    break
            s_idx = st["scene_idx"]
            sc = scenes[s_idx]
            local_t = max(0.0, t - st["start"])
            prog = local_t / max(st["duration"], 0.1)
            accent = ACCENTS.get(sc.get("accent", "gold"), ACCENTS["gold"])

            # 1. Real fotosurat + Ken Burns kamera harakati
            bg_img = _ken_burns_crop(scene_photos[s_idx], prog, s_idx)

            # Sahnalar orasida 0.25 soniyalik silliq crossfade o'tish!
            if s_idx > 0 and local_t < crossfade_sec:
                prev_img = _ken_burns_crop(scene_photos[s_idx - 1], 1.0, s_idx - 1)
                bg_img = Image.blend(prev_img, bg_img, local_t / crossfade_sec)

            # 2. Kino-vinyetka + HUD qatlami
            frame_rgba = Image.alpha_composite(bg_img.convert("RGBA"), vignette)
            d = ImageDraw.Draw(frame_rgba)

            # Yuqori Instagram Stories / YouTube Shorts uslubidagi segmentli progress bar
            n_sc = max(1, len(scenes))
            seg_gap = 8
            seg_w = (W - 64 - seg_gap * (n_sc - 1)) / float(n_sc)
            for si in range(n_sc):
                sx1 = int(32 + si * (seg_w + seg_gap))
                sx2 = int(sx1 + seg_w)
                d.rounded_rectangle([sx1, 14, sx2, 21], radius=3, fill=(255, 255, 255, 70))
                if si < s_idx:
                    d.rounded_rectangle([sx1, 14, sx2, 21], radius=3, fill=ACCENTS["gold"])
                elif si == s_idx:
                    fill_x = int(sx1 + seg_w * min(1.0, prog))
                    if fill_x > sx1 + 2:
                        d.rounded_rectangle([sx1, 14, fill_x, 21], radius=3, fill=accent)

            # Chap yuqori: 60 SONIYADA MOLIYA + Kategoriya
            f_pill = _font(18, bold=True)
            pill_txt = "60 SONIYADA MOLIYA"
            pw = d.textlength(pill_txt, font=f_pill) + 28
            d.rounded_rectangle([32, 34, 32 + pw, 70], radius=10, fill=ACCENTS["gold"])
            d.text((46, 41), pill_txt, font=f_pill, fill=NAVY_TOP)
            d.text((34, 80), category.upper(), font=_font(16, bold=True), fill=ACCENTS["cyan"])

            # O'ng yuqori: @MarketPulseZK + Sahna raqami
            wm_txt = "@MarketPulseZK"
            f_wm = _font(18, bold=True)
            wm_w = d.textlength(wm_txt, font=f_wm) + 32
            d.rounded_rectangle([W - 32 - wm_w, 34, W - 32, 70], radius=10, fill=(8, 18, 38, 220), outline=ACCENTS["cyan"], width=2)
            d.rounded_rectangle([W - 32 - wm_w + 9, 43, W - 32 - wm_w + 13, 61], radius=2, fill=ACCENTS["cyan"])
            d.text((W - 32 - wm_w + 22, 41), wm_txt, font=f_wm, fill=WHITE)

            sc_txt = f"{s_idx + 1} / {len(scenes)}"
            d.text((W - 34 - d.textlength(sc_txt, font=_font(16, bold=True)), 80), sc_txt, font=_font(16, bold=True), fill=GREY)

            # 3. XILMA-XIL YOUTUBE / INSTAGRAM PRO LAYOUTLAR (har sahna turlicha!)
            enter = 1.0 - (1.0 - min(1.0, local_t / 0.32)) ** 3
            slide_y = int((1.0 - enter) * 32)
            layout = sc.get("layout") or (
                "hook_full" if s_idx == 0 else (
                    "cta_outro" if s_idx == len(scenes) - 1 else (
                        "split_data" if (sc.get("show_chart") or s_idx % 2 == 1) else "stat_focus"
                    )
                )
            )
            stat_txt = sc["big_stat"]

            if layout == "hook_full":
                # 1-sahna: Dramatik markaziy HOOK banner (orqada kadr keng ko'rinadi!)
                hy1 = 560 + slide_y
                hy2 = 900 + slide_y
                d.rounded_rectangle([32, hy1, W - 32, hy2], radius=24, fill=(6, 13, 28, 222), outline=accent, width=3)
                d.rounded_rectangle([54, hy1 + 18, 210, hy1 + 26], radius=4, fill=accent)
                f_head = _font(36, bold=True)
                ty = hy1 + 42
                for hl in _wrap_text(d, sc["headline"], f_head, W - 112)[:2]:
                    d.text((54, ty), hl, font=f_head, fill=WHITE)
                    ty += 44
                f_stat = _font(70 if len(stat_txt) <= 8 else 52, bold=True)
                d.text((54, ty + 6), stat_txt, font=f_stat, fill=accent)
                ty += f_stat.size + 16
                for cl in _wrap_text(d, sc.get("visual_caption", ""), _font(24, bold=False), W - 112)[:2]:
                    d.text((54, ty), cl, font=_font(24, bold=False), fill=GREY)
                    ty += 32

            elif layout == "split_data":
                # Vox / VisualCapitalist uslubi: pastda to'liq kenglikdagi jonli grafik + KPI karta
                card_y1 = 585 + slide_y
                card_y2 = 935 + slide_y
                d.rounded_rectangle([28, card_y1, W - 28, card_y2], radius=22, fill=(7, 15, 32, 232), outline=accent, width=3)
                f_head = _font(28, bold=True)
                d.text((50, card_y1 + 22), _wrap_text(d, sc["headline"], f_head, W - 260)[0] if sc["headline"] else "", font=f_head, fill=WHITE)
                f_st = _font(44 if len(stat_txt) <= 9 else 34, bold=True)
                stw = d.textlength(stat_txt, font=f_st)
                d.text((W - 50 - stw, card_y1 + 14), stat_txt, font=f_st, fill=accent)
                _draw_compact_chart(
                    d,
                    x1=48,
                    y1=card_y1 + 78,
                    x2=W - 48,
                    y2=card_y2 - 76,
                    chart_type=sc.get("chart_type", "line_up"),
                    values=sc.get("chart_values", [18, 36, 58, 82, 100]),
                    accent=accent,
                    anim=min(1.0, local_t / 1.15),
                )
                cap_y = card_y2 - 64
                for cl in _wrap_text(d, sc.get("visual_caption", ""), _font(22, bold=False), W - 104)[:2]:
                    d.text((50, cap_y), cl, font=_font(22, bold=False), fill=GREY)
                    cap_y += 28

            elif layout == "cta_outro":
                # Oxirgi sahna: Kuchli brendli @MarketPulseZK CTA karta
                cy1 = 560 + slide_y
                cy2 = 925 + slide_y
                d.rounded_rectangle([32, cy1, W - 32, cy2], radius=26, fill=(6, 14, 30, 238), outline=ACCENTS["gold"], width=4)
                f_h = _font(36, bold=True)
                ty = cy1 + 36
                for hl in _wrap_text(d, sc["headline"], f_h, W - 110)[:2]:
                    hw = d.textlength(hl, font=f_h)
                    d.text(((W - hw) / 2.0, ty), hl, font=f_h, fill=WHITE)
                    ty += 44
                cta_pill = "@MarketPulseZK  •  OBUNA BÖLIÑ"
                f_cta = _font(28, bold=True)
                cpw = d.textlength(cta_pill, font=f_cta) + 64
                d.rounded_rectangle([(W - cpw) / 2.0, ty + 24, (W + cpw) / 2.0, ty + 90], radius=32, fill=ACCENTS["gold"])
                d.text(((W - d.textlength(cta_pill, font=f_cta)) / 2.0, ty + 40), cta_pill, font=f_cta, fill=NAVY_TOP)
                ty += 112
                for cl in _wrap_text(d, sc.get("visual_caption", ""), _font(23, bold=False), W - 120)[:2]:
                    cw = d.textlength(cl, font=_font(23, bold=False))
                    d.text(((W - cw) / 2.0, ty), cl, font=_font(23, bold=False), fill=GREY)
                    ty += 30

            else:
                # stat_focus: Markaziy yirik raqam + keng izohli editorial karta
                card_y1 = 605 + slide_y
                card_y2 = 930 + slide_y
                d.rounded_rectangle([32, card_y1, W - 32, card_y2], radius=22, fill=(7, 16, 34, 224), outline=accent, width=3)
                d.rounded_rectangle([54, card_y1 + 16, 150, card_y1 + 22], radius=3, fill=accent)
                f_head = _font(30, bold=True)
                ty = card_y1 + 34
                for hl in _wrap_text(d, sc["headline"], f_head, W - 112)[:2]:
                    d.text((54, ty), hl, font=f_head, fill=WHITE)
                    ty += 36
                f_stat = _font(66 if len(stat_txt) <= 8 else (52 if len(stat_txt) <= 11 else 42), bold=True)
                d.text((54, ty + 6), stat_txt, font=f_stat, fill=accent)
                ty += f_stat.size + 16
                for cl in _wrap_text(d, sc.get("visual_caption", ""), _font(23, bold=False), W - 112)[:3]:
                    d.text((54, ty), cl, font=_font(23, bold=False), fill=GREY)
                    ty += 30

            # 4. Karaoke sinxron o'zbekcha subtitrlar
            _draw_subtitles(d, t, sub_chunks, accent)

            # 5. Pastki progress-bar va brend imzo
            pb_x1, pb_x2, pb_y = 38, W - 38, 1172
            d.rounded_rectangle([pb_x1, pb_y, pb_x2, pb_y + 12], radius=6, fill=(22, 40, 74, 230))
            prog_w = int((pb_x2 - pb_x1) * min(1.0, t / max(total_dur, 0.1)))
            if prog_w > 8:
                d.rounded_rectangle([pb_x1, pb_y, pb_x1 + prog_w, pb_y + 12], radius=6, fill=accent)

            t_cur = f"{int(t // 60)}:{int(t % 60):02d}"
            t_tot = f"{int(total_dur // 60)}:{int(total_dur % 60):02d}"
            d.text((pb_x1, pb_y + 22), f"{t_cur} / {t_tot}", font=_font(19, bold=True), fill=GREY)
            brand_bot = "MARKETPULSE  •  t.me/MarketPulseZK"
            f_bot = _font(20, bold=True)
            d.text((pb_x2 - d.textlength(brand_bot, font=f_bot), pb_y + 20), brand_bot, font=f_bot, fill=WHITE)

            final_rgb = frame_rgba.convert("RGB")
            if f_idx in snap_frames and preview_dir:
                preview_dir.mkdir(parents=True, exist_ok=True)
                final_rgb.save(preview_dir / f"v2_frame_{f_idx}.jpg", format="JPEG", quality=90)

            proc.stdin.write(final_rgb.tobytes())

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg xatosi (code={ret}): {stderr_out[-400:]}")
    finally:
        if proc.poll() is None:
            proc.kill()

    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    log.info("Hujjatli video tayyor: %s (%.2f MB)", out_mp4, size_mb)
    return out_mp4
