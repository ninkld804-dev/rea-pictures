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
Exit code 2 if no OCR engine is available. --out writes the JSON that
safe_zone_check.py, thumb_sim.py and saliency.py read via --boxes.
"""
import argparse
import json
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit("ERROR: Pillow is not installed. Run: pip install pillow")
try:
    import numpy as np
except ImportError:
    sys.exit("ERROR: numpy is not installed. Run: pip install numpy")

CONF_MIN = 0.5
HEAVY_RATIO = 0.20
LANG_TESS = {
    "en": "eng", "th": "tha", "ja": "jpn", "ch_sim": "chi_sim", "zh": "chi_sim",
    "ch_tra": "chi_tra", "ko": "kor", "ar": "ara", "es": "spa", "fr": "fra",
    "de": "deu", "vi": "vie", "id": "ind", "pt": "por", "hi": "hin",
}


def run_easyocr(path, langs):
    try:
        import easyocr
    except ImportError:
        return None
    try:
        # easyocr uses its own codes for Chinese
        easy = [{"zh": "ch_sim", "zh-cn": "ch_sim", "zh-tw": "ch_tra"}.get(l.lower(), l) for l in langs]
        reader = easyocr.Reader(easy, gpu=False)
        res = reader.readtext(path)
    except Exception as e:
        sys.exit(f"ERROR: easyocr failed: {e}")
    boxes = []
    for pts, text, conf in res:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        boxes.append((str(text), float(conf), [min(xs), min(ys), max(xs), max(ys)]))
    return boxes


def run_tesseract(img, langs):
    try:
        import pytesseract
    except ImportError:
        return None
    lang = "+".join(LANG_TESS.get(l, l) for l in langs)
    try:
        d = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractNotFoundError:
        return None
    except Exception as e:
        sys.exit(f"ERROR: tesseract failed (language data for '{lang}' installed?): {e}")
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
        boxes.append((t, conf / 100.0, [x, y, x + w, y + h]))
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


def analyze(path, langs):
    try:
        img = Image.open(path).convert("RGB")
    except FileNotFoundError:
        sys.exit(f"ERROR: file not found: {path}")
    except Exception as e:
        sys.exit(f"ERROR: cannot open image {path}: {e}")
    W, H = img.size

    engine = "easyocr"
    raw = run_easyocr(path, langs)
    if raw is None:
        engine = "pytesseract"
        raw = run_tesseract(img, langs)
    if raw is None:
        _no_engine()

    gray = np.asarray(img.convert("L"), dtype=float)
    mask = np.zeros((H, W), dtype=bool)
    boxes = []
    low = 0
    for text, conf, bb in raw:
        x0, y0 = max(0, int(round(bb[0]))), max(0, int(round(bb[1])))
        x1, y1 = min(W, int(round(bb[2]))), min(H, int(round(bb[3])))
        if x1 <= x0 or y1 <= y0:
            continue
        for wx0, wy0, wx1, wy1 in ink_boxes(gray, x0, y0, x1, y1):
            mask[wy0:wy1, wx0:wx1] = True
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
    ratio = float(mask.sum()) / (W * H)
    summary = {
        "engine": engine,
        "word_count": sum(len(b["text"].split()) for b in boxes if b["text"] != "[unreadable]"),
        "text_area_ratio": round(ratio, 4),
        "smallest_text_height_pct": min((b["height_pct"] for b in boxes), default=None),
        "low_confidence_count": low,
        "flags": [],
    }
    if engine == "easyocr" and "th" in [l.lower() for l in langs] and len(langs) > 1:
        summary["flags"].append("latin_case_unreliable")
        summary["case_note"] = "EasyOCR's Thai model returns Latin letters in lowercase; check capitalization by eye"
    if ratio > HEAVY_RATIO:
        summary["flags"].append("heavy_text")
        summary["note"] = "Meta: images with less than 20% text perform better"
    return {"image": path, "size": f"{W}x{H}", "summary": summary, "boxes": boxes}


def _no_engine():
    sys.stderr.write("ERROR: no OCR engine available. Install one of:\n"
                     "  pip install easyocr\n"
                     "  apt install tesseract-ocr tesseract-ocr-<lang> && pip install pytesseract\n")
    sys.exit(2)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("image")
    p.add_argument("--langs", default="en", help="comma list of easyocr codes for the languages in the image, e.g. en,ja or th,en (default en)")
    p.add_argument("--json", action="store_true", help="print full JSON")
    p.add_argument("--out", help="write full JSON to this file")
    a = p.parse_args()
    langs = [l.strip() for l in a.langs.split(",") if l.strip()]
    if not langs:
        sys.exit("ERROR: --langs must not be empty")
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
    notes = {"heavy_text": s.get("note", ""), "latin_case_unreliable": s.get("case_note", "")}
    for f in s["flags"]:
        print(f"FLAG {f}: {notes.get(f, '')}")
    for b in r["boxes"]:
        print(f"  [{b['confidence']:.2f}] {b['text']}  {b['bbox']}  h={b['height_px']}px ({b['height_pct']}%)")
    if a.out:
        print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
