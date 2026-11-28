#!/usr/bin/env python3
"""Check the dependencies of the rea-pictures scripts (never installs anything).

Usage:
  python check_env.py                 # human-readable report
  python check_env.py --json          # machine-readable report
  python check_env.py --langs th,ja   # also check OCR language availability

Exit code: 0 if every required item is present, 1 otherwise. Optional items never fail.
"""
import argparse
import importlib
import json
import platform
import shutil
import subprocess
import sys

SCRIPTS = ["extract_palette", "ocr_text", "safe_zone_check", "thumb_sim", "saliency", "video_frames"]

# easyocr code -> tesseract code, for the languages most likely to be asked for
TESS_CODES = {"en": "eng", "th": "tha", "ja": "jpn", "ko": "kor", "ch_sim": "chi_sim", "ch_tra": "chi_tra",
              "zh": "chi_sim", "vi": "vie", "id": "ind", "ms": "msa", "es": "spa", "fr": "fra", "de": "deu",
              "pt": "por", "ru": "rus", "ar": "ara", "hi": "hin", "it": "ita", "tr": "tur"}

# easyocr language list (static fallback; the installed package is queried first)
EASYOCR_LANGS = {"en", "th", "ja", "ko", "ch_sim", "ch_tra", "vi", "id", "ms", "es", "fr", "de", "pt", "ru",
                 "ar", "hi", "it", "tr", "fa", "uk", "ne", "bn", "pl", "nl", "ro", "cs", "hu", "sv", "no", "da"}

OS = platform.system()  # Linux / Darwin / Windows


def install_hint(kind, name):
    """Install command for the detected OS."""
    pip = {"Pillow": "pip install pillow", "numpy": "pip install numpy", "easyocr": "pip install easyocr",
           "pytesseract": "pip install pytesseract",
           "opencv-contrib": "pip uninstall opencv-python opencv-python-headless && "
                             "pip install opencv-contrib-python-headless",
           "pyyaml": "pip install pyyaml"}
    sysmap = {
        "tesseract": {"Linux": "sudo apt install tesseract-ocr tesseract-ocr-tha tesseract-ocr-jpn",
                      "Darwin": "brew install tesseract tesseract-lang",
                      "Windows": "winget install UB-Mannheim.TesseractOCR   (or: choco install tesseract)"},
        "ffmpeg": {"Linux": "sudo apt install ffmpeg", "Darwin": "brew install ffmpeg",
                   "Windows": "winget install Gyan.FFmpeg   (or: choco install ffmpeg)"},
        "python": {"Linux": "sudo apt install python3", "Darwin": "brew install python@3.12",
                   "Windows": "winget install Python.Python.3.12   (or: choco install python)"},
    }
    if kind == "pip":
        return pip[name]
    key = "ffmpeg" if name in ("ffmpeg", "ffprobe") else name
    return sysmap[key].get(OS, sysmap[key]["Linux"])


def check_python():
    v = sys.version_info
    ver = "%d.%d.%d" % (v[0], v[1], v[2])
    ok = v >= (3, 10)
    return {"name": "python", "kind": "runtime", "required": True, "status": "OK" if ok else "MISSING",
            "version": ver, "path": sys.executable.replace("\\", "/"),
            "needed_by": SCRIPTS, "install": None if ok else install_hint("sys", "python"),
            "note": None if ok else "Python 3.10+ required"}


def check_pkg(label, module, pip_key, required, needed_by, extra=None):
    item = {"name": label, "kind": "package", "required": required, "needed_by": needed_by,
            "version": None, "note": None, "install": None}
    try:
        mod = importlib.import_module(module)
        item["version"] = str(getattr(mod, "__version__", getattr(mod, "VERSION", "unknown")))
        item["status"] = "OK"
        if extra:
            problem = extra(mod)
            if problem:
                item["status"] = "MISSING" if required else "OPTIONAL-MISSING"
                item["note"] = problem
                item["install"] = install_hint("pip", pip_key)
    except Exception as e:  # ImportError or a broken install
        item["status"] = "MISSING" if required else "OPTIONAL-MISSING"
        item["note"] = "%s: %s" % (type(e).__name__, e)
        item["install"] = install_hint("pip", pip_key)
    return item


def _cv2_extra(mod):
    if not hasattr(mod, "saliency"):
        return "cv2 is installed but has no cv2.saliency (plain opencv-python lacks it; need the contrib build)"
    return None


def run_cmd(args, timeout=15):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return -1, "%s: %s" % (type(e).__name__, e)


def check_binary(name, required, needed_by):
    path = shutil.which(name)
    item = {"name": name, "kind": "binary", "required": required, "needed_by": needed_by,
            "version": None, "note": None, "install": None, "path": None}
    if not path:
        item["status"] = "MISSING" if required else "OPTIONAL-MISSING"
        item["install"] = install_hint("sys", name)
        return item
    item["status"] = "OK"
    item["path"] = path.replace("\\", "/")
    flag = ["-version"] if name in ("ffmpeg", "ffprobe") else ["--version"]
    code, out = run_cmd([path] + flag)
    if code == 0 and out.strip():
        first = out.strip().splitlines()[0]
        item["version"] = first[:80]
    if name == "tesseract":
        code, out = run_cmd([path, "--list-langs"])
        langs = []
        if code == 0:
            for line in out.splitlines():
                line = line.strip()
                if line and not line.lower().startswith("list of available"):
                    langs.append(line)
        item["languages"] = langs
    return item


def check_langs(wanted, items):
    """Check each wanted easyocr-style code against easyocr and tesseract."""
    by_name = {i["name"]: i for i in items}
    easy_ok = by_name["easyocr"]["status"] == "OK"
    easy_set = set(EASYOCR_LANGS)
    if easy_ok:
        try:
            from easyocr.config import all_lang_list  # type: ignore
            easy_set = set(all_lang_list) if isinstance(all_lang_list, (list, set, tuple)) else set(all_lang_list)
        except Exception:
            try:
                from easyocr.config import lang_list  # type: ignore
                easy_set = set(lang_list)
            except Exception:
                pass
    tess = by_name["tesseract"]
    tess_langs = set(tess.get("languages") or [])
    tess_ok = tess["status"] == "OK" and by_name["pytesseract"]["status"] == "OK"
    results = []
    for code in wanted:
        tcode = TESS_CODES.get(code)
        e = easy_ok and code in easy_set
        t = tess_ok and tcode is not None and tcode in tess_langs
        entry = {"lang": code, "easyocr": bool(e), "tesseract": bool(t), "tesseract_code": tcode,
                 "available": bool(e or t)}
        if not entry["available"]:
            if not easy_ok and not tess_ok:
                entry["note"] = "no OCR engine ready (install easyocr, or pytesseract plus tesseract)"
            elif code not in easy_set and tcode is None:
                entry["note"] = "unknown language code"
            elif tess["status"] == "OK" and tcode and tcode not in tess_langs:
                entry["note"] = "tesseract pack '%s' not installed (%s)" % (
                    tcode, "sudo apt install tesseract-ocr-" + tcode.replace("_", "-") if OS == "Linux"
                    else "brew install tesseract-lang" if OS == "Darwin" else "add the language during install")
            else:
                entry["note"] = "not supported by the available engines"
        results.append(entry)
    return results


def gather():
    items = [check_python()]
    items.append(check_pkg("Pillow", "PIL", "Pillow", True,
                           ["extract_palette", "ocr_text", "safe_zone_check", "thumb_sim"]))
    items.append(check_pkg("numpy", "numpy", "numpy", True, ["ocr_text", "thumb_sim", "saliency"]))
    items.append(check_pkg("easyocr", "easyocr", "easyocr", False, ["ocr_text (preferred engine)"]))
    items.append(check_pkg("pytesseract", "pytesseract", "pytesseract", False, ["ocr_text (fallback engine)"]))
    items.append(check_pkg("opencv-contrib (cv2.saliency)", "cv2", "opencv-contrib", False, ["saliency"],
                           extra=_cv2_extra))
    items.append(check_pkg("pyyaml", "yaml", "pyyaml", False, ["evals only"]))
    items.append(check_binary("tesseract", False, ["ocr_text (fallback engine)"]))
    items.append(check_binary("ffmpeg", False, ["video_frames"]))
    items.append(check_binary("ffprobe", False, ["video_frames"]))
    # easyocr/pytesseract/tesseract are optional individually; fix the item names used by check_langs
    for i in items:
        if i["name"].startswith("opencv"):
            i["alias"] = "cv2"
    return items


def runnable(items):
    st = {i["name"]: i["status"] == "OK" for i in items}
    py = st["python"]
    pil, np = st["Pillow"], st["numpy"]
    ocr_engine = st["easyocr"] or (st["pytesseract"] and st["tesseract"])
    cv = st["opencv-contrib (cv2.saliency)"]
    ff = st["ffmpeg"] and st["ffprobe"]
    out = {
        "extract_palette": py and pil,
        "ocr_text": py and pil and np and ocr_engine,
        "safe_zone_check": py and pil,
        "thumb_sim": py and pil and np,
        "saliency": py and np and cv,
        "video_frames": py and ff,
    }
    reasons = {}
    if not (py and pil):
        reasons["extract_palette"] = reasons["safe_zone_check"] = "needs Pillow"
    if not (pil and np):
        reasons["thumb_sim"] = "needs Pillow and numpy"
    if not (pil and np and ocr_engine):
        reasons["ocr_text"] = "needs Pillow, numpy and easyocr (or pytesseract + tesseract binary)"
    if not (np and cv):
        reasons["saliency"] = "needs numpy and opencv-contrib (cv2.saliency)"
    if not ff:
        reasons["video_frames"] = "needs ffmpeg and ffprobe on PATH"
    return out, reasons


def main():
    p = argparse.ArgumentParser(description="Check rea-pictures script dependencies (read-only)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--langs", help="comma list of OCR language codes to check, e.g. th,ja")
    args = p.parse_args()

    items = gather()
    can, reasons = runnable(items)
    required_missing = [i["name"] for i in items if i["required"] and i["status"] != "OK"]
    langs = None
    if args.langs:
        wanted = [c.strip() for c in args.langs.split(",") if c.strip()]
        langs = check_langs(wanted, items)
    code = 1 if required_missing else 0

    if args.json:
        print(json.dumps({"os": OS, "python": sys.version.split()[0], "items": items,
                          "scripts": {k: {"runnable": v, "reason": reasons.get(k)} for k, v in can.items()},
                          "languages": langs, "required_missing": required_missing, "exit_code": code},
                         indent=2, ensure_ascii=False))
        return code

    print("rea-pictures environment check  (OS: %s, Python %s)" % (OS, sys.version.split()[0]))
    print("-" * 64)
    for i in items:
        tag = "[%s]" % i["status"]
        req = "required" if i["required"] else "optional"
        ver = (" " + i["version"]) if i.get("version") else ""
        print("%-17s %-26s %s%s" % (tag, i["name"], req, ver))
        print("    needed by: %s" % ", ".join(i["needed_by"]))
        if i.get("path"):
            print("    path: %s" % i["path"])
        if i.get("note"):
            print("    note: %s" % i["note"])
        if i.get("languages") is not None:
            print("    tesseract languages: %s" % (", ".join(i["languages"]) or "(none listed)"))
        if i["status"] != "OK" and i.get("install"):
            print("    install: %s" % i["install"])
    if langs is not None:
        print("-" * 64)
        print("OCR languages requested:")
        for l in langs:
            tag = "OK" if l["available"] else "MISSING"
            via = [n for n in ("easyocr", "tesseract") if l[n]]
            print("  [%s] %s%s%s" % (tag, l["lang"], " via " + "+".join(via) if via else "",
                                    "  - " + l["note"] if l.get("note") else ""))
    print("-" * 64)
    yes = [k for k in SCRIPTS if can[k]]
    no = ["%s (%s)" % (k, reasons.get(k, "missing dependency")) for k in SCRIPTS if not can[k]]
    print("Can run now : %s" % (", ".join(yes) or "none"))
    print("Cannot run  : %s" % ("; ".join(no) or "none"))
    if required_missing:
        print("RESULT: required item(s) missing: %s" % ", ".join(required_missing))
    else:
        print("RESULT: all required items present")
    return code


if __name__ == "__main__":
    sys.exit(main())
