#!/usr/bin/env python3
"""Measure OCR on real images (optional, local only). Never part of CI or lint.

Usage: python evals/real_ocr_check.py [--engine auto|tesseract|both] [--dir DIR] [--json]

Reads DIR/ocr_gt.json (default evals/files/local/, untracked) which maps an image file
name to {"langs": "en,ja", "lines": ["text line 1", ...]}. Runs scripts/ocr_text.py on each
image and reports how many ground-truth lines were found. A line counts as found when some
window of the OCR text (same length as the line) has a difflib SequenceMatcher ratio >= 0.8
after NFKC normalization, case folding and whitespace removal.

--engine auto       whatever ocr_text.py picks (EasyOCR when installed, else Tesseract)
--engine tesseract  hide EasyOCR so ocr_text.py uses pytesseract
--engine both       run both and print totals for each
Prints SKIP and exits 0 when the folder or ocr_gt.json is absent. Exits 0 otherwise too:
the numbers are for the README and for spotting regressions by eye, not a pass/fail gate.
"""
import argparse
import difflib
import json
import os
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
OCR = os.path.join(os.path.dirname(HERE), "scripts", "ocr_text.py")
THRESHOLD = 0.8


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s).casefold() if not c.isspace())


def line_score(line, hyp):
    """Best SequenceMatcher ratio of the normalized line against any equal-length window of hyp."""
    t = norm(line)
    if not t:
        return 1.0
    if len(hyp) <= len(t):
        return difflib.SequenceMatcher(None, t, hyp).ratio()
    best = 0.0
    sm = difflib.SequenceMatcher(None)
    sm.set_seq2(t)
    for i in range(len(hyp) - len(t) + 1):
        sm.set_seq1(hyp[i:i + len(t)])
        if sm.real_quick_ratio() <= best or sm.quick_ratio() <= best:
            continue
        best = max(best, sm.ratio())
        if best == 1.0:
            break
    return best


def run_ocr(image, langs, env):
    r = subprocess.run([sys.executable, OCR, image, "--langs", langs, "--json"],
                       capture_output=True, text=True, env=env, timeout=900)
    if r.returncode != 0:
        return None, r.stderr.strip()[-200:]
    return json.loads(r.stdout), None


def evaluate(gt, folder, env):
    rows = []
    for name, spec in gt.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            rows.append({"image": name, "error": "image file missing"})
            continue
        data, err = run_ocr(path, spec["langs"], env)
        if data is None:
            rows.append({"image": name, "error": err})
            continue
        hyp = norm(" ".join(b["text"] for b in data["boxes"]))
        scores = [line_score(l, hyp) for l in spec["lines"]]
        rows.append({"image": name, "engine": data["summary"]["engine"], "found": sum(s >= THRESHOLD for s in scores),
                     "total": len(scores), "missed": [l for l, s in zip(spec["lines"], scores) if s < THRESHOLD],
                     "scores": [round(s, 2) for s in scores]})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--engine", choices=["auto", "tesseract", "both"], default="auto")
    ap.add_argument("--dir", default=os.path.join(HERE, "files", "local"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    gt_path = os.path.join(a.dir, "ocr_gt.json")
    if not os.path.exists(gt_path):
        print(f"SKIP real_ocr_check: {gt_path} not found (local-only data, see evals/files/README.md)")
        return
    with open(gt_path, encoding="utf-8") as f:
        gt = json.load(f)
    runs = ["tesseract"] if a.engine == "tesseract" else ["auto", "tesseract"] if a.engine == "both" else ["auto"]
    results = {}
    with tempfile.TemporaryDirectory() as hide:
        with open(os.path.join(hide, "easyocr.py"), "w") as f:
            f.write('raise ImportError("hidden by real_ocr_check.py --engine tesseract")\n')
        for mode in runs:
            env = dict(os.environ)
            if mode == "tesseract":
                env["PYTHONPATH"] = hide + os.pathsep + env.get("PYTHONPATH", "")
            results[mode] = evaluate(gt, a.dir, env)
    if a.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return
    for mode, rows in results.items():
        print(f"== {mode} ==")
        found = total = 0
        for r in rows:
            if "error" in r:
                print(f"  {r['image']:26} ERROR {r['error']}")
                continue
            found += r["found"]
            total += r["total"]
            print(f"  {r['engine']:11} {r['image']:26} {r['found']}/{r['total']}  missed: {r['missed']}")
        engines = sorted({r["engine"] for r in rows if "engine" in r})
        print(f"  TOTAL ({', '.join(engines) or 'no engine'}): {found}/{total} lines found (ratio >= {THRESHOLD})")


if __name__ == "__main__":
    main()
