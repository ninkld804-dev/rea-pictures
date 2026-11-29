#!/usr/bin/env python3
"""Run the rea-pictures scripts on synthetic fixtures and compare with ground truth.

Usage: python run_checks.py [--json] [--only SUBSTRING] [--keep DIR]

Prints a PASS/FAIL/SKIP table and exits 1 if any check FAILs. A check is SKIPped
(never failed) when an optional dependency or a tesseract language pack is
missing. Fixtures come from evals/fixtures (see make_fixtures.py). No LLM, no network.

Tolerances (all explicit, see TOL below):
  OCR character error rate  <= 0.10 Latin, <= 0.25 other scripts (from ground truth)
  palette color distance    <= 16 (Euclidean RGB), share within 0.05
  contrast ratio            within 10% of the exact WCAG value, verdict must agree
  text_area_ratio           within 0.03
  saliency top hotspot      within 10 percent of image width and height
  video cut time            within 0.3 s
"""
import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
FIX = os.path.join(HERE, "fixtures")

TOL = {"color_dist": 16.0, "share": 0.05, "contrast_rel": 0.10, "text_area": 0.03,
       "saliency_pct": 10.0, "cut_s": 0.3}
TESS = {"en": "eng", "th": "tha", "ja": "jpn", "ch_sim": "chi_sim", "zh": "chi_sim", "ar": "ara",
        "es": "spa", "vi": "vie", "fr": "fra", "de": "deu"}  # mirrors ocr_text.py LANG_TESS

RESULTS = []


def record(check, fixture, status, detail, actual=None, expected=None):
    RESULTS.append({"check": check, "fixture": fixture, "status": status, "detail": detail,
                    "actual": actual, "expected": expected})


def run(script, *args, timeout=180):
    cmd = [sys.executable, os.path.join(SCRIPTS, script), *map(str, args)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


class Skip(Exception):
    pass


def need_ok(rc, err, script):
    if rc == 2:
        raise Skip(f"{script} exit 2 (missing dependency): {err.strip().splitlines()[-1] if err.strip() else ''}")
    if rc != 0:
        raise RuntimeError(f"{script} exit {rc}: {err.strip()[-200:]}")


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def norm(s):
    return "".join(ch for ch in unicodedata.normalize("NFKC", s) if not ch.isspace())


def cer(ref, hyp):
    ref, hyp = norm(ref), norm(hyp)
    return lev(ref, hyp) / max(1, len(ref))


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def guarded(check, fixture):
    """Decorator-like runner: converts Skip/exceptions into SKIP/FAIL records."""
    def deco(fn):
        try:
            fn()
        except Skip as e:
            record(check, fixture, "SKIP", str(e))
        except Exception as e:  # noqa: BLE001 - harness must keep going
            record(check, fixture, "FAIL", f"{type(e).__name__}: {e}")
        return fn
    return deco


# ------------------------------------------------------------------ OCR
def ocr_engine_state():
    """Returns (engine or None, set of installed tesseract langs or None)."""
    if importlib.util.find_spec("easyocr"):
        return "easyocr", None
    if importlib.util.find_spec("pytesseract") and shutil.which("tesseract"):
        r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=30)
        langs = {l.strip() for l in (r.stdout + r.stderr).splitlines()[1:] if l.strip()}
        return "pytesseract", langs
    return None, None


OCR_CACHE = {}


def get_ocr(fx, tmp):
    """Run ocr_text.py once per fixture; raises Skip when the engine/language is missing."""
    if fx["id"] in OCR_CACHE:
        return OCR_CACHE[fx["id"]]
    engine, have = ocr_engine_state()
    if engine is None:
        raise Skip("no OCR engine (install pytesseract + tesseract-ocr, or easyocr)")
    if have is not None:
        need = [TESS.get(l, l) for l in fx["langs"].split(",")]
        missing = [n for n in need if n not in have]
        if missing:
            raise Skip(f"tesseract language pack missing: {', '.join(missing)} "
                       f"(apt install tesseract-ocr-{missing[0].replace('_', '-')})")
    out = os.path.join(tmp, fx["id"] + ".ocr.json")
    rc, so, se = run("ocr_text.py", os.path.join(FIX, fx["file"]), "--langs", fx["langs"], "--out", out)
    need_ok(rc, se, "ocr_text.py")
    with open(out, encoding="utf-8") as f:
        data = json.load(f)
    OCR_CACHE[fx["id"]] = (data, out)
    return OCR_CACHE[fx["id"]]


def check_ocr(fx, tmp):
    def body():
        data, _ = get_ocr(fx, tmp)
        hyp = " ".join(b["text"] for b in data["boxes"])
        c = cer(fx["text"], hyp)
        detail = f"CER {c:.3f} (max {fx['cer_max']}, langs {fx['langs']}); got {hyp!r}"
        status = "PASS" if c <= fx["cer_max"] else "FAIL"
        if (status == "FAIL" and fx.get("case_insensitive_ok") is True
                and cer(fx["text"].casefold(), hyp.casefold()) <= fx["cer_max"]):
            # Letters right, case wrong, and the fixture is explicitly marked in ground_truth.json
            # (a known EasyOCR limit: its Thai model has no uppercase Latin letters). Report it,
            # don't hide it, but don't fail CI on it. Every other fixture fails on case errors.
            status = "WARN"
            detail += f"; case-insensitive CER {cer(fx['text'].casefold(), hyp.casefold()):.3f} (engine lost letter case)"
        record("ocr_cer", fx["id"], status, detail, round(c, 3), f"<= {fx['cer_max']}")
    guarded("ocr_cer", fx["id"])(body)


def check_text_area(fx, tmp):
    def body():
        data, _ = get_ocr(fx, tmp)
        got = data["summary"]["text_area_ratio"]
        want = fx["text_area_ratio"]
        ok = abs(got - want) <= TOL["text_area"]
        record("text_area_ratio", fx["id"], "PASS" if ok else "FAIL",
               f"got {got:.4f}, expected {want:.4f} +/- {TOL['text_area']}", got, want)
    guarded("text_area_ratio", fx["id"])(body)


# ------------------------------------------------------------- palette
def check_palette(fx, tmp):
    def body():
        rc, so, se = run("extract_palette.py", os.path.join(FIX, fx["file"]), "--json")
        need_ok(rc, se, "extract_palette.py")
        got = json.loads(so)["dominant_colors"]
        problems, notes = [], []
        for want in fx["colors"]:
            wrgb = hex_rgb(want["hex"])
            best = min(got, key=lambda g: math.dist(wrgb, hex_rgb(g["hex"])), default=None)
            if best is None:
                problems.append(f"{want['hex']} not found")
                continue
            d = math.dist(wrgb, hex_rgb(best["hex"]))
            ds = abs(best["share"] - want["share"])
            notes.append(f"{want['hex']}->{best['hex']} d={d:.1f} share {best['share']:.3f} vs {want['share']:.3f}")
            if d > TOL["color_dist"] or ds > TOL["share"]:
                problems.append(f"{want['hex']}: matched {best['hex']} d={d:.1f} (max {TOL['color_dist']}), "
                                f"share {best['share']:.3f} vs {want['share']:.3f} (max diff {TOL['share']})")
        record("palette", fx["id"], "FAIL" if problems else "PASS", "; ".join(problems or notes))
    guarded("palette", fx["id"])(body)


# ----------------------------------------------------------- safe zone
LINE = re.compile(r"^\s+'(.*)' \[(\d+), (\d+), (\d+), (\d+)\]: (.*)$")


def check_safe(fx, tmp):
    def body():
        if not os.path.exists(os.path.join(SCRIPTS, "safe_zone_check.py")):
            raise Skip("safe_zone_check.py missing")
        data, ocr_json = get_ocr(dict(fx, langs="en"), tmp)
        platforms = list(fx["regions"][0]["flags"])
        for plat in platforms:
            rc, so, se = run("safe_zone_check.py", os.path.join(FIX, fx["file"]), "--platform", plat,
                             "--boxes", ocr_json)
            need_ok(rc, se, "safe_zone_check.py")
            flagged = []
            for line in so.splitlines():
                m = LINE.match(line)
                if m:
                    flagged.append([int(m.group(i)) for i in range(2, 6)])
            mism, seen_all = [], True
            for reg in fx["regions"]:
                bb = reg["bbox"]
                inside = [b for b in data["boxes"]
                          if bb[0] - 20 <= (b["bbox"][0] + b["bbox"][2]) / 2 <= bb[2] + 20
                          and bb[1] - 20 <= (b["bbox"][1] + b["bbox"][3]) / 2 <= bb[3] + 20]
                if not inside:
                    mism.append(f"{reg['label']}: text not detected by OCR")
                    continue
                got = any(list(b["bbox"]) in flagged for b in inside)
                if got != reg["flags"][plat]:
                    mism.append(f"{reg['label']}: flagged={got}, expected {reg['flags'][plat]}")
            record("safe_zone", f"{fx['id']}:{plat}", "FAIL" if mism else "PASS",
                   "; ".join(mism) or "flags match", None,
                   {r["label"]: r["flags"][plat] for r in fx["regions"]})
    try:
        body()
    except Skip as e:
        record("safe_zone", fx["id"], "SKIP", str(e))
    except Exception as e:  # noqa: BLE001
        record("safe_zone", fx["id"], "FAIL", f"{type(e).__name__}: {e}")


# ------------------------------------------------- contrast / thumbnail
def thumb_run(fx, tmp):
    boxes = [{"text": b["text"], "bbox": b["bbox"], "height_pct": b["height_pct"]} for b in fx["boxes"]]
    path = os.path.join(tmp, fx["id"] + ".gtboxes.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"boxes": boxes}, f, ensure_ascii=False)
    rc, so, se = run("thumb_sim.py", os.path.join(FIX, fx["file"]), "--boxes", path, "--json")
    need_ok(rc, se, "thumb_sim.py")
    got = json.loads(so)["boxes"]
    if len(got) != len(fx["boxes"]):
        raise RuntimeError(f"expected {len(fx['boxes'])} boxes, script returned {len(got)}")
    return got


def check_contrast(fx, tmp):
    def body():
        got = thumb_run(fx, tmp)
        for i, (want, g) in enumerate(zip(fx["boxes"], got)):
            rel = abs(g["contrast"] - want["ratio"]) / want["ratio"]
            verdict_ok = g["pass"] == want["pass"]
            ok = rel <= TOL["contrast_rel"] and verdict_ok
            record("contrast", f"{fx['id']}#{i}", "PASS" if ok else "FAIL",
                   f"{want['fg']} on {want['bg']} ({want['size_class']}): got {g['contrast']}, expected "
                   f"{want['ratio']} (err {rel * 100:.1f}%, max 10%); pass={g['pass']} expected {want['pass']} "
                   f"(threshold {want['threshold']}, got {g['threshold']})", g["contrast"], want["ratio"])
    try:
        body()
    except Skip as e:
        record("contrast", fx["id"], "SKIP", str(e))
    except Exception as e:  # noqa: BLE001
        record("contrast", fx["id"], "FAIL", f"{type(e).__name__}: {e}")


def check_thumb(fx, tmp):
    def body():
        got = thumb_run(fx, tmp)
        for i, (want, g) in enumerate(zip(fx["boxes"], got)):
            ok = g["readable_at_smallest"] == want["readable_at_168x94"]
            record("thumb_readability", f"{fx['id']}#{i}", "PASS" if ok else "FAIL",
                   f"{want['text']!r}: readable={g['readable_at_smallest']} ({g['min_px_at_smallest']} px), "
                   f"expected {want['readable_at_168x94']} ({want['px_at_168x94']} px)")
    try:
        body()
    except Skip as e:
        record("thumb_readability", fx["id"], "SKIP", str(e))
    except Exception as e:  # noqa: BLE001
        record("thumb_readability", fx["id"], "FAIL", f"{type(e).__name__}: {e}")


# ------------------------------------------------------------ saliency
def check_saliency(fx, tmp):
    def body():
        rc, so, se = run("saliency.py", os.path.join(FIX, fx["file"]), "--json")
        need_ok(rc, se, "saliency.py")
        hs = json.loads(so)["hotspots"]
        if not hs:
            raise RuntimeError("no hotspots returned")
        wx, wy = fx["object"]["center_pct"]
        dx, dy = abs(hs[0]["x_pct"] - wx), abs(hs[0]["y_pct"] - wy)
        ok = dx <= TOL["saliency_pct"] and dy <= TOL["saliency_pct"]
        record("saliency", fx["id"], "PASS" if ok else "FAIL",
               f"top hotspot ({hs[0]['x_pct']}%, {hs[0]['y_pct']}%) vs object ({wx}%, {wy}%): "
               f"dx {dx:.1f}, dy {dy:.1f} (max {TOL['saliency_pct']})", [hs[0]["x_pct"], hs[0]["y_pct"]], [wx, wy])
    guarded("saliency", fx["id"])(body)


# --------------------------------------------------------------- video
def check_video(fx, tmp):
    def body():
        out = os.path.join(tmp, "frames")
        # --force: with --keep the folder (and its manifest.json) survives to the next run
        rc, so, se = run("video_frames.py", os.path.join(FIX, fx["file"]), "--out", out, "--force")
        need_ok(rc, se, "video_frames.py")
        with open(os.path.join(out, "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
        cuts, want = m["scene_cuts_s"], fx["cuts_s"]
        errs = [min(abs(c - w) for c in cuts) if cuts else None for w in want]
        ok = (len(cuts) == len(want) and all(e is not None and e <= TOL["cut_s"] for e in errs))
        record("video_cut", fx["id"], "PASS" if ok else "FAIL",
               f"cuts {cuts} vs expected {want} (max err {TOL['cut_s']} s, count must match)", cuts, want)
    guarded("video_cut", fx["id"])(body)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", help="print machine-readable results")
    ap.add_argument("--only", help="run only fixtures whose id contains this substring")
    ap.add_argument("--keep", help="keep temporary files in this directory")
    a = ap.parse_args()

    gt_path = os.path.join(FIX, "ground_truth.json")
    if not os.path.exists(gt_path):
        sys.exit("ERROR: ground_truth.json missing. Run: python evals/fixtures/make_fixtures.py")
    with open(gt_path, encoding="utf-8") as f:
        gt = json.load(f)

    if a.only and not any(a.only in fx["id"] for fx in gt["fixtures"]):
        valid = ", ".join(sorted({fx["id"] for fx in gt["fixtures"]}))
        sys.stderr.write(f"ERROR: unknown check '{a.only}' matches no fixture id. Valid names: {valid}\n")
        sys.exit(2)

    tmp_ctx = None
    if a.keep:
        os.makedirs(a.keep, exist_ok=True)
        tmp = a.keep
    else:
        tmp_ctx = tempfile.TemporaryDirectory()
        tmp = tmp_ctx.name

    handlers = {"ocr": check_ocr, "palette": check_palette, "safe_zone": check_safe,
                "contrast": check_contrast, "text_area": None, "thumbnail": check_thumb,
                "saliency": check_saliency, "video": check_video}
    for fx in gt["fixtures"]:
        if a.only and a.only not in fx["id"]:
            continue
        k = fx["kind"]
        if k == "text_area":
            check_text_area(fx, tmp)
        elif k in handlers:
            handlers[k](fx, tmp)
    if not any(f["kind"] == "video" for f in gt["fixtures"]) and not a.only:
        record("video_cut", "video_cut", "SKIP", "video fixture not generated (ffmpeg was missing)")

    counts = {s: sum(r["status"] == s for r in RESULTS) for s in ("PASS", "WARN", "FAIL", "SKIP")}
    if a.json:
        print(json.dumps({"counts": counts, "results": RESULTS}, ensure_ascii=False, indent=2))
    else:
        w = max((len(r["fixture"]) for r in RESULTS), default=10)
        print(f"{'STATUS':6} {'CHECK':18} {'FIXTURE':{w}}  DETAIL")
        for r in RESULTS:
            print(f"{r['status']:6} {r['check']:18} {r['fixture']:{w}}  {r['detail']}")
        print(f"\n{counts['PASS']} PASS, {counts['WARN']} WARN, {counts['FAIL']} FAIL, {counts['SKIP']} SKIP")
    if tmp_ctx:
        tmp_ctx.cleanup()
    sys.exit(1 if counts["FAIL"] else 0)


if __name__ == "__main__":
    main()
