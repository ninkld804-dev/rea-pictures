#!/usr/bin/env python3
"""Regression tests for bugs found by the rea-pictures robustness and security bug hunts.

Usage: python evals/test_regressions.py [-k SUBSTRING]

Stdlib-only runner (no pytest). Prints PASS / FAIL / SKIP per test and exits 1 if
any test FAILs. A test is skipped (never failed) when an optional dependency
(easyocr, ffmpeg, cv2, PIL, numpy) is missing. Everything is generated in a temp dir.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


class Skip(Exception):
    pass


def need(*mods):
    for m in mods:
        if importlib.util.find_spec(m) is None:
            raise Skip(f"{m} not installed")


def need_bin(name):
    if shutil.which(name) is None:
        raise Skip(f"{name} not installed")


def run(cmd, timeout=300):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def script(name, *args, timeout=300):
    return run([sys.executable, os.path.join(SCRIPTS, name), *args], timeout=timeout)


def no_traceback(rc, so, se, what):
    assert "Traceback" not in se and "Traceback" not in so, f"{what}: raw traceback:\n{se[-600:]}"


def base_image(w=600, h=1000, text=True):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (w, h), (30, 60, 120))
    if text:
        try:
            f = ImageFont.truetype(FONT, 60)
        except OSError:
            f = ImageFont.load_default()
        d = ImageDraw.Draw(im)
        d.text((40, 80), "HELLO WORLD", fill=(255, 255, 255), font=f)
        d.text((40, 800), "BOTTOM TEXT", fill=(255, 220, 0), font=f)
    return im


_EASY = {}


def easyocr_works():
    """True when `import easyocr` succeeds in a fresh interpreter (find_spec alone can be fooled by a shadow module)."""
    if "v" not in _EASY:
        r = subprocess.run([sys.executable, "-c", "import easyocr"], capture_output=True, timeout=300)
        _EASY["v"] = r.returncode == 0
    return _EASY["v"]


def ocr(path, tmp, langs=None):
    """Run ocr_text.py with whatever engine is installed. When EasyOCR is installed it must be the
    engine that produced the result: a silent fall back to Tesseract would hide an EasyOCR crash."""
    easy = easyocr_works()
    if not easy:
        need("pytesseract")
        need_bin("tesseract")
    out = os.path.join(tmp, "o.json")
    args = [path, "--out", out] + (["--langs", langs] if langs else [])
    rc, so, se = script("ocr_text.py", *args)
    assert rc == 0, f"ocr_text.py exit {rc}: {se.strip()[-300:]}"
    with open(out, encoding="utf-8") as f:
        data = json.load(f)
    s = data["summary"]
    if easy:
        assert s["engine"] == "easyocr" and "easyocr_fallback" not in s["flags"], \
            f"EasyOCR is installed but the result came from {s['engine']} (fallback_reason: {s.get('fallback_reason')})"
    else:
        assert s["engine"] == "pytesseract", f"unexpected engine {s['engine']}"
    return data


def texts(data):
    return " ".join(b["text"] for b in data["boxes"]).upper()


# ------------------------------------------------------------------ OCR
def test_ocr_exif_rotated_jpeg(tmp):
    need("PIL", "numpy")
    from PIL import Image
    upright = base_image(600, 1000)
    stored = upright.rotate(90, expand=True)  # stored 1000x600, EXIF 6 = rotate 90 CW to display
    ex = Image.Exif()
    ex[0x0112] = 6
    p = os.path.join(tmp, "phone6.jpg")
    stored.save(p, exif=ex, quality=95)
    data = ocr(p, tmp)
    w, h = 600, 1000
    assert data["size"] == f"{w}x{h}", f"size should be upright {w}x{h}, got {data['size']}"
    for b in data["boxes"]:
        x0, y0, x1, y1 = b["bbox"]
        assert 0 <= x0 <= x1 <= w and 0 <= y0 <= y1 <= h, f"bbox {b['bbox']} outside upright {w}x{h}"
    assert "HELLO" in texts(data), f"expected upright text read, got {texts(data)!r}"


def test_ocr_la_png(tmp):
    need("PIL", "numpy")
    p = os.path.join(tmp, "la.png")
    base_image().convert("LA").save(p)
    assert "HELLO" in texts(ocr(p, tmp))


def test_ocr_1bit_png(tmp):
    need("PIL", "numpy")
    p = os.path.join(tmp, "onebit.png")
    base_image().convert("1").save(p)
    t = texts(ocr(p, tmp))
    assert "HELLO" in t or "BOTTOM" in t, f"expected HELLO or BOTTOM, got {t!r}"


def test_ocr_rgba_transparent_background(tmp):
    """A cut-out style RGBA image (half transparent, black stored under the transparency) must still be read."""
    need("PIL", "numpy")
    import numpy as np
    from PIL import Image
    im = base_image().convert("RGBA")
    a = np.asarray(im).copy()
    a[400:700, :, :3] = 0
    a[400:700, :, 3] = 0
    p = os.path.join(tmp, "cutout.png")
    Image.fromarray(a).save(p)
    data = ocr(p, tmp)
    assert "HELLO" in texts(data) and "BOTTOM" in texts(data), f"got {texts(data)!r}"
    assert "note_alpha" in data["summary"], "transparency not reported"


# -------------------------------------------------------------- palette
def test_palette_i16_not_white(tmp):
    need("PIL", "numpy")
    import numpy as np
    from PIL import Image
    arr = np.asarray(base_image().convert("L"), dtype=np.uint16) * 257
    p = os.path.join(tmp, "gray16.png")
    Image.fromarray(arr).save(p)
    rc, so, se = script("extract_palette.py", p, "--json")
    assert rc == 0, se[-300:]
    d = json.loads(so)
    top = d["dominant_colors"][0]
    assert not (top["hex"].upper() == "#FFFFFF" and top["share"] > 0.9), f"I;16 became all white: {top}"
    assert d["mean_brightness"] < 0.9, f"mean_brightness {d['mean_brightness']}"


def test_palette_rgba_transparent_not_black(tmp):
    need("PIL", "numpy")
    import numpy as np
    from PIL import Image
    a = np.asarray(base_image().convert("RGBA")).copy()
    a[:500, :, :3] = 0
    a[:500, :, 3] = 0
    p = os.path.join(tmp, "rgba.png")
    Image.fromarray(a).save(p)
    rc, so, se = script("extract_palette.py", p, "--json")
    assert rc == 0, se[-300:]
    cols = json.loads(so)["dominant_colors"]
    black = sum(c["share"] for c in cols if c["hex"].upper() in ("#000000", "#010101", "#000001"))
    assert black < 0.1, f"transparent area counted as black ({black:.2f}): {cols[:3]}"


# ------------------------------------------------- downscaling / size limit
def load_common():
    sys.path.insert(0, SCRIPTS)
    import _common
    return _common


def test_downscale_loader_scale_and_boxes(tmp):
    need("PIL", "numpy")
    from PIL import Image
    c = load_common()
    p = os.path.join(tmp, "wide.png")
    Image.new("RGB", (5000, 2000), (10, 20, 30)).save(p)
    ld = c.load_image(p, max_side=4000)
    assert ld.img.size == (4000, 1600), f"analysis size {ld.img.size}"
    assert (ld.orig_w, ld.orig_h) == (5000, 2000) and abs(ld.analysis_scale - 0.8) < 1e-6, (ld.orig_w, ld.analysis_scale)
    assert ld.to_orig([0, 0, 4000, 1600]) == [0, 0, 5000, 2000], ld.to_orig([0, 0, 4000, 1600])
    assert ld.to_orig([400, 160, 800, 320]) == [500, 200, 1000, 400]
    assert ld.to_analysis([500, 200, 1000, 400]) == [400, 160, 800, 320]


def test_downscale_cli_reports_scale(tmp):
    need("PIL", "numpy")
    from PIL import Image
    p = os.path.join(tmp, "big.png")
    Image.new("RGB", (5000, 1200), (200, 30, 30)).save(p)
    rc, so, se = script("extract_palette.py", p, "--json")
    assert rc == 0, se[-300:]
    d = json.loads(so)
    assert d["analysis_scale"] < 1 and abs(d["analysis_scale"] - 0.8) < 0.001, f"analysis_scale {d['analysis_scale']}"


def test_downscale_ocr_boxes_in_original_pixels(tmp):
    """4000x1500 is above the 3000 px OCR limit: OCR runs at 0.75 scale, boxes must come back in original pixels."""
    need("PIL", "numpy")
    from PIL import Image, ImageDraw, ImageFont
    W, H = 4000, 1500
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype(FONT, 140)
    except OSError:
        raise Skip("DejaVu Sans Bold font missing")
    xy = (1800, 600)
    want = d.textbbox(xy, "HELLO", font=f)
    d.text(xy, "HELLO", fill=(0, 0, 0), font=f)
    p = os.path.join(tmp, "big_text.png")
    im.save(p)
    data = ocr(p, tmp)
    assert data["size"] == f"{W}x{H}", data["size"]
    assert data["analysis_scale"] < 1 and abs(data["analysis_scale"] - 0.75) < 0.001, f"analysis_scale {data['analysis_scale']}"
    hits = [b for b in data["boxes"] if "HELLO" in b["text"].upper()]
    assert hits, f"HELLO not found after downscaling: {texts(data)!r}"
    x0, y0, x1, y1 = hits[0]["bbox"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    wx, wy = (want[0] + want[2]) / 2, (want[1] + want[3]) / 2
    assert abs(cx - wx) <= 80 and abs(cy - wy) <= 80, \
        f"box centre ({cx:.0f},{cy:.0f}) is not in original pixels, expected about ({wx:.0f},{wy:.0f})"
    assert x1 <= W and y1 <= H


def test_pixel_limit_clean_error(tmp):
    """200 MP declared in the header of a tiny 1-bit PNG: every image script must refuse with a clear error."""
    need("PIL", "numpy")
    from PIL import Image
    p = os.path.join(tmp, "huge.png")
    Image.new("1", (20000, 10000), 0).save(p)
    assert os.path.getsize(p) < 5_000_000
    cases = [("extract_palette.py", [p, "--json"]), ("ocr_text.py", [p]), ("thumb_sim.py", [p]),
             ("safe_zone_check.py", [p, "--platform", "tiktok-infeed"])]
    if importlib.util.find_spec("cv2") is not None:
        cases.append(("saliency.py", [p]))
    for name, args in cases:
        t = time.time()
        rc, so, se = script(name, *args, timeout=120)
        no_traceback(rc, so, se, name)
        assert rc != 0, f"{name} accepted a 200 MP image (exit 0)"
        assert "MP" in se and "safety limit" in se, f"{name}: unclear error: {se.strip()[-200:]!r}"
        assert time.time() - t < 60, f"{name} took too long to refuse"


def test_rgba_composited_on_white(tmp):
    """Transparent pixels (stored as black) must be composited on white, which is what OCR and saliency see."""
    need("PIL", "numpy")
    import numpy as np
    from PIL import Image
    c = load_common()
    a = np.zeros((40, 60, 4), dtype=np.uint8)  # fully transparent black
    a[:, 30:] = (200, 0, 0, 255)               # right half opaque red
    p = os.path.join(tmp, "half.png")
    Image.fromarray(a, "RGBA").save(p)
    ld = c.load_image(p)
    assert ld.has_alpha, "alpha not detected"
    assert tuple(ld.img.getpixel((5, 5))) == (255, 255, 255), f"transparent pixel became {ld.img.getpixel((5, 5))}"
    assert tuple(ld.img.getpixel((50, 5))) == (200, 0, 0)


# ----------------------------------------------------------- bad boxes
def test_bad_boxes_no_traceback(tmp):
    need("PIL", "numpy")
    img = os.path.join(tmp, "base.png")
    base_image().save(img)
    bad = {"boxes": [
        None,
        {"text": "nobbox"},
        {"text": "three", "bbox": [1, 2, 3]},
        {"text": "str", "bbox": ["a", "b", "c", "d"]},
        {"text": "inverted", "bbox": [300, 400, 100, 200]},
        {"text": "far", "bbox": [5000, 5000, 6000, 6000]},
        {"text": "nullpct", "bbox": [40, 80, 400, 150], "height_pct": None},
    ]}
    bj = os.path.join(tmp, "bad.json")
    with open(bj, "w") as f:
        json.dump(bad, f)
    cases = [
        ("safe_zone_check.py", [img, "--platform", "tiktok-infeed", "--boxes", bj,
                                "--overlay", os.path.join(tmp, "ov.png")]),
        ("thumb_sim.py", [img, "--boxes", bj]),
        ("saliency.py", [img, "--boxes", bj]),
    ]
    for name, args in cases:
        if name == "saliency.py":
            need("cv2")
        rc, so, se = script(name, *args)
        no_traceback(rc, so, se, name)


# ------------------------------------------------------ safe-zone values (1.5.0, 1.5.1)
def safe_run(tmp, platform, bbox, *extra):
    """Run safe_zone_check.py on a blank 1080x1920 image with one hand-made box."""
    need("PIL", "numpy")
    from PIL import Image
    img = os.path.join(tmp, "frame.png")
    Image.new("RGB", (1080, 1920), (240, 240, 240)).save(img)
    bj = os.path.join(tmp, "one.json")
    with open(bj, "w") as f:
        json.dump({"boxes": [{"text": "T", "bbox": bbox}]}, f)
    rc, so, se = script("safe_zone_check.py", img, "--platform", platform, "--boxes", bj, *extra)
    assert rc == 0, f"safe_zone_check.py failed: {se[-400:]}"
    return so


def test_safezone_tiktok_rail_hit(tmp):
    # x 900-940 is left of the 120 px right margin (x >= 960), so only the rail can flag it.
    so = safe_run(tmp, "tiktok-infeed", [900, 1200, 940, 1240])
    assert "right_rail 100%" in so, f"rail hit expected, got:\n{so}"


def test_safezone_tiktok_rail_miss_above(tmp):
    so = safe_run(tmp, "tiktok-infeed", [900, 500, 940, 540])
    assert "0 of 1 text boxes overlap" in so, f"upper-right text must not be flagged, got:\n{so}"


def test_safezone_tiktok_left_120(tmp):
    so = safe_run(tmp, "tiktok-infeed", [100, 800, 160, 840])
    assert "left " in so and "1 of 1 text boxes overlap" in so, f"x=100 must hit left 120, got:\n{so}"


def test_safezone_shorts_bottom_1300(tmp):
    so = safe_run(tmp, "youtube-shorts", [300, 1300, 400, 1340])
    assert "bottom 100%" in so, f"y=1300 must hit the Shorts bottom zone (starts 1248), got:\n{so}"


def test_safezone_list_shows_rail(tmp):
    rc, so, se = script("safe_zone_check.py", "--list")
    assert rc == 0 and "right_rail" in so, f"--list must show the TikTok rail, got:\n{so}"
    assert "same as TikTok" not in so


def test_safezone_tiktok_rail_300_wide(tmp):
    # x 800-850 is inside the 300 px rail (x >= 780) and left of the right margin (x >= 960).
    # Under the 1.5.0 value (180 px, x >= 900) this box was not flagged.
    so = safe_run(tmp, "tiktok-infeed", [800, 1300, 850, 1340])
    assert "right_rail 100%" in so, f"x 800-850 at y 1300 must hit the 300 px rail, got:\n{so}"


def test_safezone_meta_rail(tmp):
    # Meta's lower-right area: x >= 853 (21% of 1080), y >= 1152 (40% of 1920 from the bottom).
    # x 900-1000 overlaps the right margin only from x 1015, so the rail alone flags it at y 1300.
    so = safe_run(tmp, "meta-stories-reels", [900, 1300, 1000, 1340])
    assert "right_rail 100%" in so, f"Meta rail hit expected at y 1300, got:\n{so}"
    so = safe_run(tmp, "meta-stories-reels", [900, 800, 1000, 840])
    assert "0 of 1 text boxes overlap" in so, f"Meta box at y 800 must not be flagged, got:\n{so}"


def test_safezone_anchor_bottom_4_lines(tmp):
    # y 1000-1040 is inside the anchor 4-line bottom (starts 906) but above the infeed bottom (starts 1260).
    so = safe_run(tmp, "tiktok-anchor", [300, 1000, 700, 1040])
    assert "bottom 100%" in so, f"anchor 4 lines must flag y 1000-1040, got:\n{so}"
    so = safe_run(tmp, "tiktok-infeed", [300, 1000, 700, 1040])
    assert "0 of 1 text boxes overlap" in so, f"infeed must not flag y 1000-1040, got:\n{so}"


def test_safezone_anchor_caption_lines_1(tmp):
    # With 1 caption line the bottom is 812 px (starts y 1108), so y 1000-1040 is clear.
    so = safe_run(tmp, "tiktok-anchor", [300, 1000, 700, 1040], "--caption-lines", "1")
    assert "0 of 1 text boxes overlap" in so, f"1 caption line must not flag y 1000-1040, got:\n{so}"


def test_safezone_anchor_rail_taller(tmp):
    # x 860-900 is left of the 120 px margin; anchor rail starts y 400, infeed rail starts y 840.
    so = safe_run(tmp, "tiktok-anchor", [860, 700, 900, 740])
    assert "right_rail 100%" in so, f"anchor rail must flag y 700, got:\n{so}"
    so = safe_run(tmp, "tiktok-infeed", [860, 700, 900, 740])
    assert "0 of 1 text boxes overlap" in so, f"infeed rail must not flag y 700, got:\n{so}"


def test_safezone_anchor_price_ad_committed_image(tmp):
    # The committed synthetic ad (evals/files/anchor-price-ad.png) has its price in a box at
    # x 300-700, y 960-1060. A 4-line caption covers it; a 1-line caption and plain infeed do not.
    img = os.path.join(os.path.dirname(os.path.abspath(__file__)), "files", "anchor-price-ad.png")
    assert os.path.exists(img), f"missing {img}"
    bj = os.path.join(tmp, "price.json")
    with open(bj, "w") as f:
        json.dump({"boxes": [{"text": "$19.99", "bbox": [300, 960, 700, 1060]}]}, f)

    def run(platform, *extra):
        rc, so, se = script("safe_zone_check.py", img, "--platform", platform, "--boxes", bj, *extra)
        assert rc == 0, f"safe_zone_check.py failed: {se[-400:]}"
        return so

    so = run("tiktok-anchor", "--caption-lines", "4")
    assert "1 of 1 text boxes overlap" in so and "bottom 100%" in so, f"4 caption lines must flag the price, got:\n{so}"
    so = run("tiktok-anchor", "--caption-lines", "1")
    assert "0 of 1 text boxes overlap" in so, f"1 caption line must not flag the price, got:\n{so}"
    so = run("tiktok-infeed")
    assert "0 of 1 text boxes overlap" in so, f"tiktok-infeed must not flag the price, got:\n{so}"


def test_safezone_caption_lines_other_platform_errors(tmp):
    need("PIL")
    from PIL import Image
    img = os.path.join(tmp, "frame.png")
    Image.new("RGB", (1080, 1920), (240, 240, 240)).save(img)
    rc, so, se = script("safe_zone_check.py", img, "--platform", "tiktok-infeed", "--caption-lines", "2")
    assert rc != 0 and "tiktok-anchor" in (so + se), f"must exit non-zero with a clear error, got rc={rc}\n{so}{se}"


def test_safezone_list_shows_anchor(tmp):
    rc, so, se = script("safe_zone_check.py", "--list")
    assert rc == 0 and "tiktok-anchor" in so and "812/878/946/1014" in so, f"--list must show tiktok-anchor, got:\n{so}"


def test_safezone_warning_printed_once_before_results(tmp):
    official = {
        "meta-stories-reels": "official Meta Business Help diagram",
        "tiktok-infeed": "official TikTok template (In-Feed Standard LTR), measured",
        "youtube-shorts": "official Google ad safe zone (vertical video ads); organic Shorts may be looser",
        "tiktok-anchor": "official TikTok template (In-Feed with Anchor, Standard LTR), measured",
    }
    for plat, src in official.items():
        so = safe_run(tmp, plat, [300, 1300, 400, 1340])
        want = (f"Zone from {src}. Platform UI changes over time and varies by caption length and "
                "ad add-ons; a flag means check it in the platform preview.")
        assert so.count(want) == 1, f"{plat}: note should appear exactly once, got:\n{so}"
        assert so.index(want) < so.index("text boxes overlap"), f"{plat}: note must come before results"
        assert "APPROXIMATE" not in so, f"{plat}: official zones must not print the approximate warning"
    plat = "meta-reels-disclaimer"
    so = safe_run(tmp, plat, [300, 1300, 400, 1340])
    want = (f"APPROXIMATE zone: values are practitioner estimates, not numbers the platform publishes ({plat}). "
            "A flag means check it, not proof. Verify in the platform's own preview before publishing.")
    assert so.count(want) == 1 and so.index(want) < so.index("text boxes overlap"), f"{plat}: got:\n{so}"


# ---------------------------------------------------------------- video
def make_video(path, w=1280, h=720, rotate=None, secs=2):
    need_bin("ffmpeg")
    plain = path if rotate is None else path + ".plain.mp4"
    rc, _, se = run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                     f"testsrc=size={w}x{h}:rate=25:duration={secs}", "-pix_fmt", "yuv420p", plain])
    assert rc == 0, f"ffmpeg failed: {se[-200:]}"
    if rotate is not None:
        rc, _, se = run(["ffmpeg", "-y", "-v", "error", "-display_rotation:v", str(rotate), "-i", plain,
                         "-c", "copy", path])
        if rc != 0:
            raise Skip(f"ffmpeg cannot write display rotation: {se.strip()[-100:]}")


def test_video_rotation_ratio(tmp):
    need_bin("ffmpeg")
    need_bin("ffprobe")
    v = os.path.join(tmp, "rot.mp4")
    make_video(v, rotate=90)
    out = os.path.join(tmp, "frames")
    rc, so, se = script("video_frames.py", v, "--out", out)
    assert rc == 0, se[-300:]
    with open(os.path.join(out, "manifest.json"), encoding="utf-8") as f:
        m = json.load(f)
    frames = [os.path.join(out, x) for x in os.listdir(out) if x.lower().endswith((".jpg", ".png"))]
    assert frames, "no frames extracted"
    need("PIL")
    from PIL import Image
    fw, fh = Image.open(frames[0]).size
    assert abs(m["aspect_ratio"] - fw / fh) < 0.02, \
        f"manifest ratio {m['aspect_ratio']} ({m['width']}x{m['height']}) != frame ratio {fw / fh:.4f} ({fw}x{fh})"


def test_video_dash_name(tmp):
    """Names that ffmpeg would parse as an option ("-x.mp4") or a protocol ("a:b.mp4", "file:x.mp4") must work."""
    need_bin("ffmpeg")
    need_bin("ffprobe")
    d = os.path.join(tmp, "dash")
    os.makedirs(d)
    make_video(os.path.join(d, "base.mp4"), w=320, h=240)
    for i, name in enumerate(["-x.mp4", "a:b.mp4", "file:x.mp4"]):
        shutil.copy(os.path.join(d, "base.mp4"), os.path.join(d, name))
        out = os.path.join(tmp, f"dashout{i}")
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "video_frames.py"), "--out", out, "--", name],
                           capture_output=True, text=True, cwd=d, timeout=300)
        assert r.returncode == 0, f"{name}: exit {r.returncode}: {r.stderr.strip()[-300:]}"
        assert os.path.exists(os.path.join(out, "manifest.json")), name


def test_video_manifest_overwrite_guard(tmp):
    need_bin("ffmpeg")
    need_bin("ffprobe")
    v = os.path.join(tmp, "v.mp4")
    make_video(v, w=320, h=240)
    out = os.path.join(tmp, "frames")
    rc, so, se = script("video_frames.py", v, "--out", out)
    assert rc == 0, se[-300:]
    mp = os.path.join(out, "manifest.json")
    with open(mp, encoding="utf-8") as f:
        first = f.read()
    with open(mp, "w", encoding="utf-8") as f:
        f.write(first.replace('"duration_s"', '"duration_s_MARK"'))  # detect an overwrite
    rc, so, se = script("video_frames.py", v, "--out", out)
    assert rc == 1 and "--force" in se and "already exists" in se, f"second run: rc {rc}, stderr {se.strip()[-200:]!r}"
    no_traceback(rc, so, se, "video_frames.py")
    with open(mp, encoding="utf-8") as f:
        assert "duration_s_MARK" in f.read(), "manifest was overwritten without --force"
    rc, so, se = script("video_frames.py", v, "--out", out, "--force")
    assert rc == 0, se[-300:]
    with open(mp, encoding="utf-8") as f:
        assert "duration_s_MARK" not in f.read(), "--force did not rewrite the manifest"


def test_video_playlist_extension_refused(tmp):
    need_bin("ffmpeg")
    need_bin("ffprobe")
    for name in ("list.m3u8", "list.ffconcat", "list.txt"):
        p = os.path.join(tmp, name)
        with open(p, "w") as f:
            f.write("#EXTM3U\n#EXTINF:2,\nhttp://127.0.0.1:9/seg.ts\n")
        rc, so, se = script("video_frames.py", p, "--out", os.path.join(tmp, "o_" + name))
        no_traceback(rc, so, se, name)
        assert rc == 1 and "playlist" in se, f"{name}: rc {rc}, stderr {se.strip()[-200:]!r}"
        assert not os.path.exists(os.path.join(tmp, "o_" + name)), "output dir created for a refused file"


def load_video_frames():
    spec = importlib.util.spec_from_file_location("video_frames_under_test", os.path.join(SCRIPTS, "video_frames.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run_video_frames_with_fake_ffmpeg(tmp, fail=None):
    """Run video_frames.main in-process with subprocess.run replaced. Returns (calls, exit message or None, manifest)."""
    vf = load_video_frames()
    calls = []
    probe_json = json.dumps({"streams": [{"codec_type": "video", "width": 320, "height": 240,
                                          "avg_frame_rate": "25/1", "duration": "8.0"}], "format": {"duration": "8.0"}})

    def fake_run(cmd, *a, **kw):
        calls.append((list(cmd), dict(kw)))
        tool = os.path.basename(cmd[0])
        kind = "probe" if tool == "ffprobe" else ("scene" if "select=" in " ".join(cmd) else "grab")
        if fail == kind:
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 0))
        if kind == "probe":
            return subprocess.CompletedProcess(cmd, 0, probe_json, "")
        if kind == "scene":
            return subprocess.CompletedProcess(cmd, 0, "", "pts_time:2.4\n")
        with open(cmd[-1], "wb") as f:
            f.write(b"x")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    video = os.path.join(tmp, "fake.mp4")
    with open(video, "wb") as f:
        f.write(b"x")
    out = os.path.join(tmp, "fake_out")
    saved = (subprocess.run, shutil.which, sys.argv)
    subprocess.run, shutil.which = fake_run, (lambda n, *a, **k: "/usr/bin/" + n)
    sys.argv = ["video_frames.py", video, "--out", out]
    msg = None
    try:
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                vf.main()
        except SystemExit as e:
            msg = e.code
    finally:
        subprocess.run, shutil.which, sys.argv = saved
    manifest = None
    if os.path.exists(os.path.join(out, "manifest.json")):
        with open(os.path.join(out, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
    return calls, msg, manifest


def test_video_every_ffmpeg_call_has_timeout_and_whitelist(tmp):
    calls, msg, manifest = run_video_frames_with_fake_ffmpeg(tmp)
    assert msg is None and manifest is not None, f"video_frames.py exited: {msg}"
    kinds = {"ffprobe": 0, "ffmpeg": 0}
    for cmd, kw in calls:
        tool = os.path.basename(cmd[0])
        kinds[tool] += 1
        t = kw.get("timeout")
        assert isinstance(t, (int, float)) and 0 < t <= 600, f"{' '.join(cmd[:4])}...: timeout={t!r}"
        i = cmd.index("-protocol_whitelist")
        assert cmd[i + 1] == "file,pipe", cmd
    assert kinds["ffprobe"] >= 1 and kinds["ffmpeg"] >= 3, kinds  # probe, hook grabs, scene scan, body grabs


def test_video_timeouts_handled_cleanly(tmp):
    calls, msg, manifest = run_video_frames_with_fake_ffmpeg(os.path.join(tmp), fail="scene")
    assert msg is None and manifest and manifest.get("scene_scan_timed_out") is True, (msg, manifest)
    os.makedirs(os.path.join(tmp, "g"))
    calls, msg, manifest = run_video_frames_with_fake_ffmpeg(os.path.join(tmp, "g"), fail="grab")
    assert msg is None and manifest and manifest["hook_frames"] == [] and manifest["body_frames"] == [], (msg, manifest)
    os.makedirs(os.path.join(tmp, "p"))
    calls, msg, manifest = run_video_frames_with_fake_ffmpeg(os.path.join(tmp, "p"), fail="probe")
    assert isinstance(msg, str) and "timed out" in msg and manifest is None, msg


# --------------------------------------------------------- check_report
def full_report(**over):
    over = {int(k): v for k, v in over.items()}
    secs = {
        1: "Verdict\nGood.",
        2: "Why it grabs attention\n- Faces draw gaze [R: Smith et al. 2020]\n- Contrast [P]",
        3: "Why this tone\n- Warm [H]",
        4: "Copy\nHi",
        5: "Scores\nScroll-stop score: 4/5",
        6: "Weak spots\n- x",
        7: "Make it better\n- y",
        8: "Formula\nz",
    }
    secs.update(over)
    return "\n".join(f"## {n}. {secs[n].split(chr(10))[0]}\n" + "\n".join(secs[n].split("\n")[1:]) for n in sorted(secs)
                     if secs[n] is not None)


def report_errors(text, tmp, name="r.md", raw=None):
    p = os.path.join(tmp, name)
    with open(p, "wb") as f:
        f.write(raw if raw is not None else text.encode("utf-8"))
    rc, so, se = run([sys.executable, os.path.join(HERE, "check_report.py"), p])
    return rc, so, se


def test_check_report_baseline(tmp):
    rc, so, se = report_errors(full_report(), tmp)
    assert rc == 0, so + se


def test_check_report_heading_punctuation(tmp):
    base = full_report()
    for sep in ("1\u3001", "1\uff09", "1 \u2014", "1:", "1.", "1)", "Section 1", "\uff11\uff09", "1 \u2013"):
        text = base.replace("## 1. Verdict", f"## {sep} Verdict", 1)
        # keyword-free heading: only the number can match
        text = text.replace(f"## {sep} Verdict", f"## {sep} xyz", 1)
        rc, so, se = report_errors(text, tmp)
        assert rc == 0, f"heading '{sep}' not recognised:\n{so}"


def test_check_report_no_double_match(tmp):
    """With numbered headings pass 1 claims everything; use plain keyword headings so pass 2 does the work."""
    text = full_report(**{"6": "Weak spots to improve\n- x", "7": None})
    text = re.sub(r"^## \d+\. ", "## ", text, flags=re.M)
    assert "## Weak spots to improve" in text and "## 1" not in text
    rc, so, se = report_errors(text, tmp)
    assert rc == 1 and "missing section 7" in so, f"one heading satisfied two sections:\n{so}"
    assert "missing section 6" not in so
    # sanity: the same report with a second, separate heading for section 7 is fine
    ok = re.sub(r"^## \d+\. ", "## ", full_report(), flags=re.M)
    rc, so, se = report_errors(ok, tmp, "ok.md")
    assert rc == 0, f"unnumbered baseline failed:\n{so}"


def test_check_report_score_range(tmp):
    ok = full_report(**{"5": "Scores\nScroll-stop score (0-5): 4"})
    rc, so, _ = report_errors(ok, tmp)
    assert rc == 0, so
    bad = full_report(**{"5": "Scores\nScroll-stop (0-5): 7"})
    rc, so, _ = report_errors(bad, tmp)
    assert rc == 1 and "must be an integer 0-5, got '7'" in so, so


def test_check_report_thai_digits(tmp):
    text = full_report(**{"5": "Scores\nScroll-stop: \u0e54/\u0e55"})
    rc, so, _ = report_errors(text, tmp)
    assert rc == 0, so
    text = full_report(**{"5": "Scores\n\u0e04\u0e30\u0e41\u0e19\u0e19: \u0e54/\u0e55"})
    rc, so, _ = report_errors(text, tmp)
    assert rc == 0, so
    text = full_report(**{"5": "Scores\nScroll-stop: \u0e59"})
    rc, so, _ = report_errors(text, tmp)
    assert rc == 1 and "got '9'" in so, so


def test_check_report_bom(tmp):
    raw = b"\xef\xbb\xbf" + full_report().encode("utf-8")
    rc, so, se = report_errors(None, tmp, "bom.md", raw=raw)
    assert rc == 0, f"BOM broke first heading:\n{so}"


def test_check_report_non_utf8(tmp):
    rc, so, se = report_errors(None, tmp, "bad.md", raw=b"## 1. Verdict\n\xff\xfe\x80 bad\n")
    assert rc == 2, f"expected exit 2, got {rc}"
    assert "Traceback" not in se and "ERROR" in se, se


def test_check_report_long_line_fast(tmp):
    text = full_report() + "\n- [R] " + "A" * 200000 + "\n"
    t = time.time()
    rc, so, se = report_errors(text, tmp, "long.md")
    dt = time.time() - t
    assert dt < 1.0, f"200k-char line took {dt:.2f}s"
    assert "Traceback" not in se


# ------------------------------------------------------ prompt injection
def lint_json(*args):
    rc, so, se = run([sys.executable, os.path.join(HERE, "lint_skill.py"), "--json", *args])
    try:
        res = json.loads(so)["results"]
    except ValueError:
        raise AssertionError(f"lint_skill.py gave no JSON: {se[-300:]}")
    return [r for r in res if r["check"].startswith("prompt-injection rule")]


def test_injection_rule_present_everywhere(tmp):
    """SKILL.md and every agent prompt (Claude, Cursor, Codex) say analyzed content is untrusted data."""
    root = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
    recs = lint_json()
    files = {r["check"].split(": ", 1)[1] for r in recs}
    expect = {"skills/rea-pictures/SKILL.md"}
    for sub, pat in (("agents", ".md"), ("cursor/agents", ".md"), (".codex/agents", ".toml")):
        found = [f for f in os.listdir(os.path.join(root, sub)) if f.endswith(pat)]
        assert found, f"no agent files in {sub}"
        expect |= {f"{sub}/{f}" for f in found}
    assert expect <= files, f"not checked: {sorted(expect - files)}"
    bad = [r for r in recs if r["status"] != "PASS"]
    assert not bad, f"prompt-injection rule missing: {bad}"


def test_injection_rule_removal_is_detected(tmp):
    """Strip the rule from one file per prompt family in a temp copy: the lint must FAIL exactly those files."""
    root = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
    fake = os.path.join(tmp, "repo")
    for sub in ("agents", "cursor/agents", ".codex/agents"):
        shutil.copytree(os.path.join(root, sub), os.path.join(fake, sub))
    skill = os.path.join(tmp, "skill")
    os.makedirs(skill)
    shutil.copy(os.path.join(root, "skills", "rea-pictures", "SKILL.md"), skill)
    victims = ["agents/rea-copy.md", "cursor/agents/rea-tone.md", ".codex/agents/rea-video.toml", "SKILL.md"]
    for v in victims:
        p = os.path.join(skill, "SKILL.md") if v == "SKILL.md" else os.path.join(fake, v)
        with open(p, encoding="utf-8") as f:
            t = f.read()
        t = re.sub(r"untrusted", "ordinary", t, flags=re.I)
        with open(p, "w", encoding="utf-8") as f:
            f.write(t)
    recs = lint_json("--skill-dir", skill, "--repo-root", fake)
    failed = {r["check"].split(": ", 1)[1].replace("../skill/", "") for r in recs if r["status"] == "FAIL"}
    assert failed == {"SKILL.md", "agents/rea-copy.md", "cursor/agents/rea-tone.md", ".codex/agents/rea-video.toml"}, failed


# ----------------------------------------------------------- run_checks
def test_run_checks_case_warn_only_when_marked(tmp):
    """A bug that lowercases all OCR output must FAIL; only fixtures marked in ground_truth.json may WARN."""
    spec = importlib.util.spec_from_file_location("run_checks_under_test", os.path.join(HERE, "run_checks.py"))
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    rc.get_ocr = lambda fx, tmp_: ({"boxes": [{"text": fx["text"].lower()}], "summary": {}}, None)
    plain = {"id": "t_plain", "kind": "ocr", "text": "BIG SALE 50% OFF", "langs": "en", "cer_max": 0.1}
    marked = dict(plain, id="t_marked", case_insensitive_ok=True, case_insensitive_reason="test")
    rc.check_ocr(plain, tmp)
    rc.check_ocr(marked, tmp)
    status = {r["fixture"]: r["status"] for r in rc.RESULTS}
    assert status == {"t_plain": "FAIL", "t_marked": "WARN"}, status
    with open(os.path.join(HERE, "fixtures", "ground_truth.json"), encoding="utf-8") as f:
        gt = json.load(f)
    flagged = {x["id"]: x.get("case_insensitive_reason") for x in gt["fixtures"] if x.get("case_insensitive_ok")}
    assert list(flagged) == ["ocr_mixed_en_th"] and flagged["ocr_mixed_en_th"], flagged


def test_run_checks_keep_rerun(tmp):
    need_bin("ffmpeg")
    need_bin("ffprobe")
    keep = os.path.join(tmp, "keep")
    for n in (1, 2):
        rc, so, se = run([sys.executable, os.path.join(HERE, "run_checks.py"), "--only", "video", "--keep", keep], timeout=120)
        assert rc == 0 and "1 PASS" in so, f"run {n}: rc {rc}\n{so[-400:]}{se[-200:]}"


def test_run_checks_only_bogus(tmp):
    rc, so, se = run([sys.executable, os.path.join(HERE, "run_checks.py"), "--only", "bogus_xyz"], timeout=60)
    assert rc != 0, f"exit {rc}; stdout: {so[-200:]}"
    assert "ocr_" in se + so, "valid names not listed"


def test_check_report_intent_as_fact_flagged(tmp):
    text = full_report(**{"3": "Why this tone\n- Warm [H]\nThe designer chose red to signal a sale."})
    rc, so, se = report_errors(text, tmp)
    assert rc == 1 and "intent stated as fact" in so, so + se


def test_check_report_tagged_but_unhedged_intent_flagged(tmp):
    # A tag says where the claim comes from; it does not turn a fact into a guess.
    text = full_report(**{"3": "Why this tone (likely reasons)\n- Warm [H]\nThe designer chose red to signal a sale [H]."})
    rc, so, se = report_errors(text, tmp)
    assert rc == 1 and "intent stated as fact" in so, so + se


def test_check_report_hedged_intent_passes(tmp):
    text = full_report(**{"3": "Why this tone (likely reasons)\n- The red was probably chosen to signal a sale [H]\n"
                               "The brand wanted a warm feel, which seems likely."})
    rc, so, se = report_errors(text, tmp)
    assert rc == 0, so + se


def test_check_report_new_heading_passes(tmp):
    text = full_report(**{"3": "Why this tone (likely reasons)\n- Warm [H]"})
    text = re.sub(r"^## \d+\. ", "## ", text, flags=re.M)
    assert "## Why this tone (likely reasons)" in text
    rc, so, se = report_errors(text, tmp)
    assert rc == 0, so + se


def test_check_report_old_heading_passes(tmp):
    text = full_report(**{"3": "Why this tone\n- Warm [H]"})
    text = re.sub(r"^## \d+\. ", "## ", text, flags=re.M)
    assert "## Why this tone\n" in text
    rc, so, se = report_errors(text, tmp)
    assert rc == 0, so + se


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-k", help="run only tests whose name contains this substring")
    a = ap.parse_args()
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for fn in TESTS:
        if a.k and a.k not in fn.__name__:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            try:
                fn(tmp)
                status, msg = "PASS", ""
            except Skip as e:
                status, msg = "SKIP", str(e)
            except AssertionError as e:
                status, msg = "FAIL", str(e)
            except subprocess.TimeoutExpired as e:
                status, msg = "FAIL", f"timeout: {e}"
            except Exception:  # noqa: BLE001
                status, msg = "FAIL", traceback.format_exc(limit=3)
        counts[status] += 1
        print(f"{status}  {fn.__name__}" + (f"  -- {msg}" if msg else ""), flush=True)
    print(f"\n{counts['PASS']} PASS, {counts['FAIL']} FAIL, {counts['SKIP']} SKIP")
    sys.exit(1 if counts["FAIL"] else 0)


if __name__ == "__main__":
    main()
