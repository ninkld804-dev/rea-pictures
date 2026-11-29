#!/usr/bin/env python3
"""Extract text boxes from an image (OCR) for the rea-pictures skill.

Usage: python ocr_text.py IMAGE [--langs en] [--json] [--out FILE]

Pass the languages in the image, e.g. --langs en,ja or th,en (easyocr codes;
mapped to tesseract codes for the fallback engine; unknown codes pass through).

Per box: text, confidence (0-1), bbox [x0,y0,x1,y1], height_px, height_pct.
Text with confidence < 0.5 is reported as "[unreadable]" (never guessed).
Summary: engine, word_count, text_area_ratio, smallest_text_height_pct,
low_confidence_count and a "heavy_text" flag when text covers > 20% of the image.
Engines: easyocr (pip install easyocr), fallback pytesseract
(apt install tesseract-ocr tesseract-ocr-<lang> && pip install pytesseract).
Exit code 2 if no OCR engine is available. If EasyOCR is installed but fails at
runtime, pytesseract is used instead and the reason is stored in summary.fallback_reason.
NOTE: EasyOCR downloads its language models from the internet on the first run
(cached under ~/.EasyOCR afterwards). Images are auto-rotated by EXIF and, above
3000 px on the long side, downscaled for OCR; reported coordinates are always in
original pixels. --out writes the JSON that
safe_zone_check.py, thumb_sim.py and saliency.py read via --boxes.
"""
import argparse
import json
import os
import sys
import warnings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import numpy as np
except ImportError:
    sys.exit("ERROR: numpy is not installed. Run: pip install numpy")
from PIL import Image, ImageOps

from _common import load_image

OCR_MAX_SIDE = 3000  # larger images are downscaled for OCR; boxes are scaled back

CONF_MIN = 0.5
HEAVY_RATIO = 0.20
LANG_TESS = {
    "en": "eng", "th": "tha", "ja": "jpn", "ch_sim": "chi_sim", "zh": "chi_sim",
    "ch_tra": "chi_tra", "ko": "kor", "ar": "ara", "es": "spa", "fr": "fra",
    "de": "deu", "vi": "vie", "id": "ind", "pt": "por", "hi": "hin",
}


def run_easyocr(arr, langs):
    """Returns (boxes, None), (None, None) when easyocr is not installed, or (None, reason) on failure."""
    try:
        import easyocr
    except ImportError:
        return None, None
    try:
        # easyocr uses its own codes for Chinese
        easy = [{"zh": "ch_sim", "zh-cn": "ch_sim", "zh-tw": "ch_tra"}.get(l, l) for l in langs]
        reader = easyocr.Reader(easy, gpu=False)
        res = reader.readtext(arr)
    except Exception as e:
        return None, f"easyocr failed: {type(e).__name__}: {str(e).strip()[:200]}"
    boxes = []
    for pts, text, conf in res:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        boxes.append((str(text), float(conf), [min(xs), min(ys), max(xs), max(ys)]))
    return boxes, None


def _tesseract_pass(img, lang, scale=1.0):
    import pytesseract
    src = img if scale == 1.0 else img.resize(
        (max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    d = pytesseract.image_to_data(src, lang=lang, output_type=pytesseract.Output.DICT)
    boxes = []
    for i, t in enumerate(d["text"]):
        t = t.strip()
        try:
            conf = float(d["conf"][i])
        except (TypeError, ValueError):
            continue
        if not t or conf < 0:
            continue
        x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
        boxes.append((t, conf / 100.0, [x / scale, y / scale, (x + w) / scale, (y + h) / scale]))
    return boxes


# Tesseract 5.5 (Ubuntu 26.04) returns nothing at all for some images at their native
# size (the Arabic fixture) but reads the same image fine at 0.75x or 2x. An empty
# result is retried at these scales; boxes are mapped back to the analysis image.
RETRY_SCALES = (0.75, 2.0, 0.5)


def run_tesseract(img, langs):
    try:
        import pytesseract
    except ImportError:
        return None
    lang = "+".join(LANG_TESS.get(l, l) for l in langs)
    try:
        boxes = _tesseract_pass(img, lang)
        for s in RETRY_SCALES:
            if boxes:
                break
            boxes = _tesseract_pass(img, lang, s)
    except pytesseract.TesseractNotFoundError:
        return None
    except Exception as e:
        sys.exit(f"ERROR: tesseract failed (language data for '{lang}' installed?): {e}")
    return boxes


def ink_boxes(gray, x0, y0, x1, y1, ink_delta=40.0, gap_frac=0.25):
    """Split an OCR box into tight word boxes around the actual ink.

    Engines differ: Tesseract returns word boxes, EasyOCR returns padded line
    boxes that include the gaps between words, which inflated text_area_ratio
    (0.44 vs a true 0.25 on the fixtures). Background = median of the box
    border; ink = pixels that differ from it by more than ink_delta; a run of
    empty columns wider than gap_frac * box height splits words. Falls back to
    the original box when no ink is found.
    """
    crop = gray[y0:y1, x0:x1]
    h, w = crop.shape
    if h < 3 or w < 3:
        return [(x0, y0, x1, y1)]
    border = np.concatenate([crop[0], crop[-1], crop[:, 0], crop[:, -1]])
    ink = np.abs(crop - np.median(border)) > ink_delta
    cols = ink.any(axis=0)
    if not cols.any():
        return [(x0, y0, x1, y1)]
    gap = max(2, int(gap_frac * h))
    out, start, empty = [], None, 0
    for i, c in enumerate(list(cols) + [False] * (gap + 1)):
        if c:
            if start is None:
                start = i
            empty, last = 0, i
        elif start is not None:
            empty += 1
            if empty > gap:
                rows = np.where(ink[:, start:last + 1].any(axis=1))[0]
                out.append((x0 + start, y0 + rows[0], x0 + last + 1, y0 + rows[-1] + 1))
                start = None
    return out or [(x0, y0, x1, y1)]


def is_plain_file(path, ld):
    """True when the file on disk already matches the analysis image pixel for pixel."""
    try:
        with Image.open(path) as im:
            orientation = im.getexif().get(0x0112, 1)
            return (im.format in ("JPEG", "PNG", "BMP") and im.mode in ("RGB", "L")
                    and orientation in (0, 1) and ld.scale == 1.0 and ld.alpha is None)
    except Exception:
        return False


def _confident_chars(boxes):
    return sum(len(t) for t, conf, _ in boxes if conf >= CONF_MIN)


def _underlying_rgb(path, size):
    """The image with its alpha channel ignored (the colors stored under transparent pixels), or None."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        return im if im.size == size else im.resize(size, Image.LANCZOS)
    except Exception:
        return None


def analyze(path, langs):
    ld = load_image(path, max_side=OCR_MAX_SIDE)
    img = ld.img
    W, H = ld.orig_w, ld.orig_h
    aW, aH = img.size

    engine = "easyocr"
    fallback_reason = None
    alpha_pick = None
    # Hand EasyOCR the original file when it needs no conversion: EasyOCR decodes
    # files with OpenCV, and the slightly different pixels from a Pillow decode cost
    # accuracy on real ads ("DAY #97" read as "DAY #9J7" at confidence 0.43).
    # Rotated, unusual-mode, transparent or downscaled images go in as the normalized
    # array, which is what fixed the crashes on those inputs.
    plain = is_plain_file(path, ld)
    raw = None
    if plain:
        raw, fallback_reason = run_easyocr(path, langs)
    # Retry with the array if the file path failed at runtime; (None, None) means
    # easyocr is not installed, so go straight to the Tesseract fallback.
    if raw is None and (not plain or fallback_reason is not None):
        raw, fallback_reason = run_easyocr(np.asarray(img), langs)
    if raw is None:
        engine = "pytesseract"
        raw = run_tesseract(img, langs)
        if raw is None:
            _no_engine(fallback_reason)
        if ld.has_alpha:
            # Tesseract's page layout analysis is sensitive to what sits behind transparent
            # pixels (a poster cut-out on pure white lost 2 of 11 lines on a real image that
            # reads better on its stored colors). Read both and keep the one with more
            # confident text.
            alt_img = _underlying_rgb(path, img.size)
            alt = run_tesseract(alt_img, langs) if alt_img is not None else None
            if alt is not None and _confident_chars(alt) > _confident_chars(raw):
                raw = alt
                alpha_pick = "stored colors under transparent pixels"

    gray = np.asarray(img.convert("L"), dtype=np.float32)
    mask = np.zeros((aH, aW), dtype=bool)
    boxes = []
    low = 0
    for text, conf, bb in raw:
        ax0, ay0 = max(0, int(round(bb[0]))), max(0, int(round(bb[1])))
        ax1, ay1 = min(aW, int(round(bb[2]))), min(aH, int(round(bb[3])))
        if ax1 <= ax0 or ay1 <= ay0:
            continue
        for wx0, wy0, wx1, wy1 in ink_boxes(gray, ax0, ay0, ax1, ay1):
            mask[wy0:wy1, wx0:wx1] = True
        x0, y0, x1, y1 = ld.to_orig([ax0, ay0, ax1, ay1])
        if x1 <= x0 or y1 <= y0:
            continue
        hp = y1 - y0
        unreadable = conf < CONF_MIN
        low += unreadable
        boxes.append({
            "text": "[unreadable]" if unreadable else text,
            "confidence": round(conf, 3),
            "bbox": [x0, y0, x1, y1],
            "height_px": hp,
            "height_pct": round(100.0 * hp / H, 2),
        })
    ratio = float(mask.sum()) / (aW * aH)
    summary = {
        "engine": engine,
        "word_count": sum(len(b["text"].split()) for b in boxes if b["text"] != "[unreadable]"),
        "text_area_ratio": round(ratio, 4),
        "smallest_text_height_pct": min((b["height_pct"] for b in boxes), default=None),
        "low_confidence_count": low,
        "flags": [],
    }
    if fallback_reason:
        summary["fallback_reason"] = fallback_reason
        summary["flags"].append("easyocr_fallback")
    if ld.has_alpha:
        summary["note_alpha"] = "transparency composited on white before OCR"
        if alpha_pick:
            summary["note_alpha"] += f"; Tesseract read the {alpha_pick} instead (more confident text)"
    if engine == "easyocr" and "th" in [l.lower() for l in langs] and len(langs) > 1:
        summary["flags"].append("latin_case_unreliable")
        summary["case_note"] = "EasyOCR's Thai model returns Latin letters in lowercase; check capitalization by eye"
    if ratio > HEAVY_RATIO:
        summary["flags"].append("heavy_text")
        summary["note"] = "Meta: images with less than 20% text perform better"
    return {"image": path, "size": f"{W}x{H}", "analysis_scale": ld.analysis_scale, "summary": summary, "boxes": boxes}


def _no_engine(reason=None):
    sys.stderr.write("ERROR: no OCR engine available" + (f" ({reason})" if reason else "") + ". Install one of:\n"
                     "  pip install easyocr\n"
                     "  apt install tesseract-ocr tesseract-ocr-<lang> && pip install pytesseract\n")
    sys.exit(2)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                epilog="EasyOCR downloads its language models from the internet on first run "
                                       "(cached afterwards). Falls back to pytesseract if EasyOCR fails.")
    p.add_argument("image")
    p.add_argument("--langs", default="en", help="comma list of easyocr codes for the languages in the image, e.g. en,ja or th,en (default en)")
    p.add_argument("--json", action="store_true", help="print full JSON")
    p.add_argument("--out", help="write full JSON to this file")
    a = p.parse_args()
    langs = [l.strip().lower() for l in a.langs.split(",") if l.strip()]
    if not langs:
        sys.exit("ERROR: --langs must not be empty")
    if a.out:
        out_dir = os.path.dirname(os.path.abspath(a.out))
        if not os.path.isdir(out_dir):
            sys.exit(f"ERROR: output directory does not exist: {out_dir}")
    r = analyze(a.image, langs)
    if a.out:
        try:
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(r, f, ensure_ascii=False, indent=2)
        except OSError as e:
            sys.exit(f"ERROR: cannot write {a.out}: {e}")
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return
    s = r["summary"]
    print(f"Engine {s['engine']}  size {r['size']}  boxes {len(r['boxes'])}  words {s['word_count']}")
    print(f"Text area {s['text_area_ratio'] * 100:.1f}%  smallest text {s['smallest_text_height_pct']}% of height  "
          f"low-confidence {s['low_confidence_count']}")
    notes = {"easyocr_fallback": s.get("fallback_reason", ""), "heavy_text": s.get("note", ""), "latin_case_unreliable": s.get("case_note", "")}
    for f in s["flags"]:
        print(f"FLAG {f}: {notes.get(f, '')}")
    for b in r["boxes"]:
        print(f"  [{b['confidence']:.2f}] {b['text']}  {b['bbox']}  h={b['height_px']}px ({b['height_pct']}%)")
    if a.out:
        print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
