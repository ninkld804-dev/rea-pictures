#!/usr/bin/env python3
"""Generate deterministic synthetic fixtures for the rea-pictures script tests.

Usage: python make_fixtures.py [--out DIR] [--no-video]

Writes PNG fixtures to DIR/images/ (default: ./images next to this file), an
optional MP4, and DIR/ground_truth.json. Everything is drawn with Pillow from
fixed parameters and a fixed random seed, so ground truth is exact by
construction. OCR strings are read from texts.json (non-Latin text is allowed
only there, in ground_truth.json and in the generated images).

Required fonts (apt-get install -y fonts-noto-core fonts-noto-cjk fonts-thai-tlwg):
Noto Sans, Noto Sans Arabic, Noto Sans Thai, Noto Sans CJK. The script fails
with a clear message if one is missing. Video needs ffmpeg; without it the
video fixture is skipped and the ground truth omits it.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import unicodedata

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont, features
except ImportError:
    sys.exit("ERROR: Pillow and numpy are required. Run: pip install pillow numpy")

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = 20240601

FONT_CANDIDATES = {
    "sans": ["/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"],
    "sans-bold": ["/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"],
    "arabic": ["/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"],
    "arabic-bold": ["/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf"],
    "thai": ["/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf"],
    "thai-bold": ["/usr/share/fonts/truetype/noto/NotoSansThai-Bold.ttf"],
    # Noto Sans Thai has no Latin glyphs, so mixed English+Thai uses Loma (Thai and Latin).
    "thai-latin-bold": ["/usr/share/fonts/opentype/tlwg/Loma-Bold.otf"],
    "cjk-jp": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"],
    "cjk-sc": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"],
}
CJK_INDEX = {"cjk-jp": "JP", "cjk-sc": "SC"}

# Platform UI zones copied from `safe_zone_check.py --list`, for 1080x1920.
# Used only to compute expected flags independently of the script under test.
ZONES = {  # name: (top, bottom, left, right) as fractions
    "meta-stories-reels": (0.14, 0.35, 0.06, 0.06),
    "meta-reels-disclaimer": (0.14, 0.40, 0.06, 0.06),
    "tiktok-infeed": (240 / 1920, 660 / 1920, 120 / 1080, 120 / 1080),
    "youtube-shorts": (288 / 1920, 672 / 1920, 48 / 1080, 192 / 1080),
    "tiktok-anchor": (252 / 1920, 1014 / 1920, 120 / 1080, 120 / 1080),
}
# Extra rectangles anchored bottom-right: (x_from_right, y_from_bottom) as fractions.
EXTRA = {
    "meta-stories-reels": [(0.21, 0.40)],
    "tiktok-infeed": [(300 / 1080, 1080 / 1920)],
    "tiktok-anchor": [(240 / 1080, 1520 / 1920)],
}


def fail(msg):
    sys.exit(f"ERROR: {msg}")


def load_font(role, size):
    for path in FONT_CANDIDATES[role]:
        if os.path.exists(path):
            if role in CJK_INDEX:
                for i in range(8):
                    try:
                        f = ImageFont.truetype(path, size, index=i,
                                               layout_engine=ImageFont.Layout.RAQM)
                    except OSError:
                        break
                    if f.getname()[0].endswith(CJK_INDEX[role]):
                        return f
                fail(f"font {path} has no {CJK_INDEX[role]} face")
            return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)
    fail(f"font for role '{role}' not found (looked for {FONT_CANDIDATES[role]}). "
         "Install: apt-get install -y fonts-noto-core fonts-noto-cjk fonts-thai-tlwg")


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(rgb):
    def ch(c):
        c /= 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def save(img, out, rel, store):
    path = os.path.join(out, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True)
    store.append(path)
    return rel


def text_kwargs(direction, lang):
    kw = {}
    if direction == "rtl":
        kw["direction"] = "rtl"
    if lang:
        kw["language"] = lang
    return kw


# ---------------------------------------------------------------- OCR text
def ocr_fixture(out, files, name, text, role, size, fg, bg, lang, langs, script,
                direction="ltr", pad=50, noise=0.0, rng=None, note="", case_insensitive_reason=None):
    font = load_font(role, size)
    kw = text_kwargs(direction, lang if direction == "rtl" else None)
    probe = Image.new("RGB", (10, 10))
    l, t, r, b = ImageDraw.Draw(probe).textbbox((0, 0), text, font=font, anchor="la", **kw)
    w, h = (r - l) + 2 * pad, (b - t) + 2 * pad
    img = Image.new("RGB", (w, h), hex_to_rgb(bg))
    d = ImageDraw.Draw(img)
    d.text((pad - l, pad - t), text, font=font, fill=hex_to_rgb(fg), anchor="la", **kw)
    bbox = list(d.textbbox((pad - l, pad - t), text, font=font, anchor="la", **kw))
    if noise and rng is not None:
        arr = np.asarray(img).astype(np.float64)
        arr += rng.normal(0, noise, arr.shape)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    rel = save(img, out, f"images/{name}.png", files)
    extra = {}
    if case_insensitive_reason:
        # Only fixtures marked like this may be downgraded from FAIL to WARN when the letters
        # are right and only the case is wrong (run_checks.py check_ocr).
        extra = {"case_insensitive_ok": True, "case_insensitive_reason": case_insensitive_reason}
    return {
        **extra,
        "id": name, "kind": "ocr", "file": rel, "size": [w, h],
        "text": text, "bbox": [int(v) for v in bbox], "lang": lang, "langs": langs,
        "script": script, "cer_max": 0.10 if script == "latin" else 0.25,
        "font_role": role, "font_px": size, "fg": fg, "bg": bg,
        "contrast_ratio": round(wcag(hex_to_rgb(fg), hex_to_rgb(bg)), 2),
        "noise_sigma": noise, "note": note,
    }


# ----------------------------------------------------------------- palette
def palette_fixture(out, files, name, size, rects):
    """rects: list of (hex, (x0,y0,x1,y1)); later rects paint over earlier ones."""
    img = Image.new("RGB", size, hex_to_rgb(rects[0][0]))
    d = ImageDraw.Draw(img)
    for hx, box in rects:
        d.rectangle([box[0], box[1], box[2] - 1, box[3] - 1], fill=hex_to_rgb(hx))
    arr = np.asarray(img).reshape(-1, 3)
    cols, counts = np.unique(arr, axis=0, return_counts=True)
    total = counts.sum()
    colors = [{"hex": "#%02X%02X%02X" % tuple(c), "share": round(float(n) / total, 4)}
              for c, n in sorted(zip(map(tuple, cols), counts), key=lambda t: -t[1])]
    rel = save(img, out, f"images/{name}.png", files)
    return {"id": name, "kind": "palette", "file": rel, "size": list(size), "colors": colors}


# --------------------------------------------------------------- safe zone
def zone_rects(plat, W, H):
    t, b, l, r = ZONES[plat]
    rects = [[0, 0, W, round(t * H)], [0, H - round(b * H), W, H],
             [0, 0, round(l * W), H], [W - round(r * W), 0, W, H]]
    for xr, yb in EXTRA.get(plat, []):
        rects.append([W - round(xr * W), H - round(yb * H), W, H])
    return rects


def overlaps(bb, z):
    return min(bb[2], z[2]) - max(bb[0], z[0]) > 0 and min(bb[3], z[3]) - max(bb[1], z[1]) > 0


def expected_flags(bbox, W, H):
    """Per platform: does the box overlap a danger zone. Asserts a 12 px margin
    so OCR box jitter cannot change the answer."""
    res = {}
    for plat in ZONES:
        zs = zone_rects(plat, W, H)
        grow = [bbox[0] - 12, bbox[1] - 12, bbox[2] + 12, bbox[3] + 12]
        shrink = [bbox[0] + 12, bbox[1] + 12, bbox[2] - 12, bbox[3] - 12]
        flag = any(overlaps(bbox, z) for z in zs)
        if any(overlaps(grow, z) for z in zs) != any(overlaps(shrink, z) for z in zs):
            fail(f"safe-zone fixture box {bbox} is within 12 px of a {plat} boundary")
        res[plat] = flag
    return res


def safe_fixture(out, files, name, bg, items, intent):
    """items: list of dicts {text, xy, size, fg, button(optional rgb hex)}."""
    W, H = 1080, 1920
    img = Image.new("RGB", (W, H), hex_to_rgb(bg))
    d = ImageDraw.Draw(img)
    regions = []
    for it in items:
        font = load_font("sans-bold", it["size"])
        x, y = it["xy"]
        l, t, r, b = d.textbbox((x, y), it["text"], font=font, anchor="la")
        if it.get("button"):
            d.rounded_rectangle([l - 40, t - 24, r + 40, b + 24], radius=24,
                                fill=hex_to_rgb(it["button"]))
        d.text((x, y), it["text"], font=font, fill=hex_to_rgb(it["fg"]), anchor="la")
        bb = [int(l), int(t), int(r), int(b)]
        regions.append({"label": it["label"], "text": it["text"], "bbox": bb,
                        "flags": expected_flags(bb, W, H)})
    for reg, want in zip(regions, intent):
        if reg["flags"] != want:
            fail(f"{name}/{reg['label']}: flags {reg['flags']} differ from design intent {want}")
    rel = save(img, out, f"images/{name}.png", files)
    return {"id": name, "kind": "safe_zone", "file": rel, "size": [W, H], "regions": regions}


# ---------------------------------------------------------------- contrast
CONTRAST_ROWS = [  # (fg, bg, size_px, label)
    ("#000000", "#FFFFFF", 84, "large"),
    ("#595959", "#FFFFFF", 36, "small"),
    ("#8A8A8A", "#FFFFFF", 84, "large"),   # about 3.4:1, passes large text only
    ("#8A8A8A", "#FFFFFF", 36, "small"),   # same colors, small text: fails 4.5
    ("#A9A9A9", "#FFFFFF", 36, "small"),   # about 2.3:1, fails
    ("#FFFFFF", "#D2452B", 84, "large"),   # about 4.4:1, passes large text
    ("#F2C200", "#FFFFFF", 84, "large"),   # about 1.5:1, fails
    ("#1B5E20", "#E8F5E9", 36, "small"),   # about 7:1, passes
]


def contrast_fixture(out, files, name):
    W, ROW = 1000, 125
    H = ROW * len(CONTRAST_ROWS)
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    boxes = []
    for i, (fg, bg, size, label) in enumerate(CONTRAST_ROWS):
        y0 = i * ROW
        d.rectangle([0, y0, W - 1, y0 + ROW - 1], fill=hex_to_rgb(bg))
        font = load_font("sans-bold", size)
        text = "Sample text 123"
        l, t, r, b = d.textbbox((60, y0 + 20), text, font=font, anchor="la")
        d.text((60, y0 + 20), text, font=font, fill=hex_to_rgb(fg), anchor="la")
        pad = 3
        bb = [int(l) - pad, int(t) - pad, int(r) + pad, int(b) + pad]
        hpct = 100.0 * (bb[3] - bb[1]) / H
        thr = 3.0 if hpct >= 5.0 else 4.5   # WCAG large/small text rule used by thumb_sim.py
        ratio = round(wcag(hex_to_rgb(fg), hex_to_rgb(bg)), 2)
        boxes.append({"text": text, "bbox": bb, "height_pct": round(hpct, 2), "fg": fg, "bg": bg,
                      "size_class": label, "ratio": ratio, "threshold": thr, "pass": ratio >= thr})
        if abs(ratio - thr) < 0.4:
            fail(f"contrast row {i} ratio {ratio} too close to threshold {thr}")
    rel = save(img, out, f"images/{name}.png", files)
    return {"id": name, "kind": "contrast", "file": rel, "size": [W, H], "boxes": boxes}


# -------------------------------------------------------------- text area
def words_layout(draw, lines, font, x0, y0, line_h):
    """Draw word by word; return word ink boxes (what a word-level OCR reports)."""
    boxes = []
    space = font.getlength(" ")
    for li, line in enumerate(lines):
        x, y = x0, y0 + li * line_h
        for wd in line.split():
            l, t, r, b = draw.textbbox((x, y), wd, font=font, anchor="la")
            draw.text((x, y), wd, font=font, fill=(0, 0, 0), anchor="la")
            boxes.append([int(l), int(t), int(r), int(b)])
            x += font.getlength(wd) + space
    return boxes


def textarea_fixture(out, files, name, size, lines, role, px, line_h, x0, y0):
    W, H = size
    img = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(img)
    boxes = words_layout(d, lines, load_font(role, px), x0, y0, line_h)
    mask = np.zeros((H, W), dtype=bool)
    for b in boxes:
        mask[b[1]:b[3], b[0]:b[2]] = True
    rel = save(img, out, f"images/{name}.png", files)
    return {"id": name, "kind": "text_area", "file": rel, "size": [W, H], "lang": "en", "langs": "en",
            "text": " ".join(lines), "text_area_ratio": round(float(mask.mean()), 4),
            "word_boxes": boxes, "definition": "union of per-word ink boxes / image area"}


# --------------------------------------------------------------- thumbnail
def thumb_fixture(out, files, name):
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), hex_to_rgb("#14213D"))
    d = ImageDraw.Draw(img)
    items = [("WIN BIG", 230, (140, 120)),
             ("Weekend only deal", 100, (140, 440)),
             ("Terms apply, see store for details", 40, (140, 640))]
    boxes = []
    smallest = min(168 / W, 94 / H)
    for text, px, xy in items:
        font = load_font("sans-bold", px)
        l, t, r, b = d.textbbox(xy, text, font=font, anchor="la")
        d.text(xy, text, font=font, fill=(255, 255, 255), anchor="la")
        h = int(b) - int(t)
        px_small = h * smallest
        if abs(px_small - 8.0) < 1.5:
            fail("thumbnail text height too close to the 8 px readability threshold")
        boxes.append({"text": text, "bbox": [int(l), int(t), int(r), int(b)],
                      "height_pct": round(100.0 * h / H, 2),
                      "px_at_168x94": round(px_small, 1), "readable_at_168x94": px_small >= 8.0})
    rel = save(img, out, f"images/{name}.png", files)
    return {"id": name, "kind": "thumbnail", "file": rel, "size": [W, H],
            "smallest_size": "168x94", "min_readable_px": 8, "boxes": boxes}


# ---------------------------------------------------------------- saliency
def saliency_fixture(out, files, name, size, center, radius, bg, fg):
    W, H = size
    img = Image.new("RGB", size, hex_to_rgb(bg))
    d = ImageDraw.Draw(img)
    cx, cy = center
    d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=hex_to_rgb(fg))
    rel = save(img, out, f"images/{name}.png", files)
    return {"id": name, "kind": "saliency", "file": rel, "size": [W, H],
            "object": {"shape": "circle", "center": [cx, cy], "radius": radius,
                       "center_pct": [round(100 * cx / W, 1), round(100 * cy / H, 1)],
                       "color": fg, "background": bg}}


# ------------------------------------------------------------------- video
def video_fixture(out, files, name, cut_s, total_s):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("SKIP video fixture: ffmpeg/ffprobe not found")
        return None
    rel = f"images/{name}.mp4"
    path = os.path.join(out, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fps = 25
    a = f"color=c=0x1E88E5:s=270x480:r={fps}:d={cut_s}"
    b = f"color=c=0xFFB300:s=270x480:r={fps}:d={total_s - cut_s}"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", a, "-f", "lavfi", "-i", b,
           "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p[v]", "-map", "[v]",
           "-c:v", "libx264", "-preset", "veryslow", "-crf", "34", "-g", "50", "-bf", "0",
           "-fflags", "+bitexact", "-flags:v", "+bitexact", "-movflags", "+faststart", path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("SKIP video fixture: ffmpeg failed:", r.stderr.strip()[-200:])
        return None
    files.append(path)
    return {"id": name, "kind": "video", "file": rel, "size": [270, 480], "fps": fps,
            "duration_s": total_s, "cuts_s": [cut_s], "note": "solid blue to solid amber, hard cut"}


# -------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=HERE, help="output directory (default: this folder)")
    ap.add_argument("--no-video", action="store_true", help="do not build the video fixture")
    a = ap.parse_args()

    if not features.check("raqm"):
        fail("Pillow was built without libraqm; Arabic/Thai shaping needs it. "
             "Install a Pillow wheel with raqm or apt-get install libraqm0")
    with open(os.path.join(HERE, "texts.json"), encoding="utf-8") as f:
        T = json.load(f)
    for k, v in T.items():
        if k != "_comment" and unicodedata.normalize("NFC", v) != v:
            fail(f"texts.json[{k}] is not NFC-normalized")

    rng = np.random.default_rng(SEED)
    out = a.out
    files, fx = [], []

    # OCR fixtures: large/small, high/low contrast, several scripts.
    O = lambda *args, **kw: fx.append(ocr_fixture(out, files, *args, **kw))
    O("ocr_en_large_hi", T["en_large"], "sans-bold", 96, "#111111", "#FFFFFF", "en", "en", "latin")
    O("ocr_en_small_lo", T["en_small"], "sans", 30, "#666666", "#C8C8C8", "en", "en", "latin",
      pad=30, noise=3.0, rng=rng, note="small text, contrast about 3.4:1, Gaussian noise sigma 3 (seeded)")
    O("ocr_es", T["es"], "sans", 64, "#7A1020", "#FFF4E0", "es", "es", "latin")
    O("ocr_vi", T["vi"], "sans", 60, "#0B3D2E", "#E9F7EF", "vi", "vi", "latin")
    O("ocr_ja", T["ja"], "cjk-jp", 64, "#102A43", "#FFFFFF", "ja", "ja", "cjk")
    O("ocr_zh", T["zh"], "cjk-sc", 40, "#FFFFFF", "#B71C1C", "zh", "ch_sim", "cjk",
      note="small CJK text, light on dark")
    O("ocr_ar", T["ar"], "arabic", 64, "#1A1A1A", "#FFFFFF", "ar", "ar", "arabic", direction="rtl")
    O("ocr_th", T["th"], "thai", 64, "#222222", "#FFFFFF", "th", "th", "thai")
    O("ocr_mixed_en_ja", T["mixed_en_ja"], "cjk-jp", 60, "#000000", "#FFE082", "mixed", "en,ja", "mixed",
      note="English plus Japanese in one line")
    O("ocr_mixed_en_th", T["mixed_en_th"], "thai-latin-bold", 64, "#FFFFFF", "#1565C0", "mixed", "en,th", "mixed",
      note="English plus Thai in one line, light on dark",
      case_insensitive_reason="EasyOCR's Thai model has no uppercase Latin letters and returns the English "
                              "part in lowercase; letters are right, only case is lost (documented engine limit)")

    # Palette fixtures: flat colors, known areas.
    fx.append(palette_fixture(out, files, "palette_2", (400, 400), [
        ("#1F3A93", (0, 0, 400, 400)), ("#F5E6C8", (0, 240, 400, 400))]))
    fx.append(palette_fixture(out, files, "palette_3", (400, 400), [
        ("#E63946", (0, 0, 400, 400)), ("#F1FAEE", (200, 0, 400, 400)), ("#1D3557", (200, 200, 400, 400))]))
    fx.append(palette_fixture(out, files, "palette_5", (400, 400), [
        ("#5A3A22", (0, 0, 400, 400)), ("#2E8B57", (200, 0, 400, 100)),
        ("#8E44AD", (200, 100, 300, 250)), ("#FFFFFF", (300, 100, 400, 250)),
        ("#FFC928", (200, 250, 400, 400))]))

    # Safe-zone fixtures (1080x1920). Intent order = items order; flags per platform
    # are in order meta-stories-reels, meta-reels-disclaimer, tiktok-infeed, youtube-shorts.
    allf = {p: False for p in ZONES}
    allt = {p: True for p in ZONES}
    sub_only = {"meta-stories-reels": False, "meta-reels-disclaimer": True,
                "tiktok-infeed": False, "youtube-shorts": False,
                "tiktok-anchor": True}
    fx.append(safe_fixture(out, files, "safe_cta_bottom", "#F4F1EA", [
        {"label": "headline", "text": "FRESH BAKED BREAD", "xy": (150, 480), "size": 64, "fg": "#222222"},
        {"label": "subline", "text": "Free delivery today", "xy": (150, 1175), "size": 40, "fg": "#444444"},
        {"label": "cta", "text": "ORDER NOW", "xy": (300, 1520), "size": 72, "fg": "#FFFFFF", "button": "#C62828"},
    ], [allf, sub_only, allt]))
    fx.append(safe_fixture(out, files, "safe_all_safe", "#EAF2F8", [
        {"label": "headline", "text": "FRESH BAKED BREAD", "xy": (150, 560), "size": 64, "fg": "#1B2631"},
        {"label": "cta", "text": "ORDER NOW", "xy": (300, 800), "size": 72, "fg": "#FFFFFF", "button": "#1565C0"},
    ], [allf, allf]))
    fx.append(safe_fixture(out, files, "safe_tiktok_rail", "#FDF2E9", [
        {"label": "headline", "text": "SHOP THE LOOK", "xy": (150, 560), "size": 64, "fg": "#222222"},
        {"label": "rail", "text": "SALE", "xy": (960, 900), "size": 48, "fg": "#B03A2E"},
    ], [allf, allt]))
    # Same x (872-942, left of TikTok's 120 px right margin, inside its 300 px rail span, x >= 780):
    # upper right (y~500, above the rail top at y=840) is not flagged for TikTok, the same x at y~1050
    # is (rail). Meta's rail (x >= 853, y >= 1152) starts below both boxes. Shorts flags both
    # (right margin 192 px).
    upper = {"meta-stories-reels": False, "meta-reels-disclaimer": False,
             "tiktok-infeed": False, "youtube-shorts": True,
             "tiktok-anchor": True}
    lower = {"meta-stories-reels": False, "meta-reels-disclaimer": False,
             "tiktok-infeed": True, "youtube-shorts": True,
             "tiktok-anchor": True}
    fx.append(safe_fixture(out, files, "safe_tiktok_rail_split", "#EBF5FB", [
        {"label": "upper_right", "text": "ON", "xy": (872, 500), "size": 44, "fg": "#1B2631"},
        {"label": "rail_height", "text": "ON", "xy": (872, 1050), "size": 44, "fg": "#1B2631"},
    ], [upper, lower]))

    fx.append(contrast_fixture(out, files, "contrast_pairs"))

    # Text-area fixtures: ground truth is the union of word boxes over the image area.
    fx.append(textarea_fixture(out, files, "textarea_5pct", (900, 600),
                               ["BIG SALE", "NOW ON"], "sans-bold", 66, 110, 90, 170))
    fx.append(textarea_fixture(out, files, "textarea_25pct", (900, 600), [
        "Fresh handmade bread baked", "every morning with local", "flour and plenty of love for",
        "the whole family to enjoy", "at home every day"], "sans", 54, 110, 40, 30))

    fx.append(thumb_fixture(out, files, "thumb_small_text"))
    fx.append(saliency_fixture(out, files, "saliency_object", (800, 600), (210, 390), 60, "#202020", "#FFF176"))

    if not a.no_video:
        v = video_fixture(out, files, "video_cut", 2.4, 5.0)
        if v:
            fx.append(v)

    gt = {"seed": SEED, "generator": "make_fixtures.py", "fixtures": fx}
    with open(os.path.join(out, "ground_truth.json"), "w", encoding="utf-8") as f:
        json.dump(gt, f, ensure_ascii=False, indent=1)
        f.write("\n")
    total = sum(os.path.getsize(p) for p in files)
    print(f"Wrote {len(fx)} fixtures ({len(files)} files, {total / 1024:.0f} KiB) and ground_truth.json to {out}")


if __name__ == "__main__":
    main()
