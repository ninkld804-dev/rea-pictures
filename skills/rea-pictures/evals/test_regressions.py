#!/usr/bin/env python3
"""Regression tests for bugs found by the rea-pictures robustness and security bug hunts.

Usage: python evals/test_regressions.py [-k SUBSTRING]

Stdlib-only runner (no pytest). Prints PASS / FAIL / SKIP per test and exits 1 if
any test FAILs. A test is skipped (never failed) when an optional dependency
(easyocr, ffmpeg, cv2, PIL, numpy) is missing. Everything is generated in a temp dir.
"""
import argparse
import importlib.util
import json
import os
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


def ocr(path, tmp):
    need("easyocr")
    out = os.path.join(tmp, "o.json")
    rc, so, se = script("ocr_text.py", path, "--out", out)
    assert rc == 0, f"ocr_text.py exit {rc}: {se.strip()[-300:]}"
    with open(out, encoding="utf-8") as f:
        return json.load(f)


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
    assert "HELLO" in texts(ocr(p, tmp)) or "BOTTOM" in texts(ocr(p, tmp))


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
    need_bin("ffmpeg")
    need_bin("ffprobe")
    d = os.path.join(tmp, "dash")
    os.makedirs(d)
    make_video(os.path.join(d, "-x.mp4"), w=320, h=240)
    out = os.path.join(tmp, "dashout")
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "video_frames.py"), "--out", out, "--", "-x.mp4"],
                       capture_output=True, text=True, cwd=d, timeout=300)
    assert r.returncode == 0, f"exit {r.returncode}: {r.stderr.strip()[-300:]}"
    assert os.path.exists(os.path.join(out, "manifest.json"))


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
    text = full_report(**{"6": "Weak spots to improve\n- x", "7": None})
    rc, so, se = report_errors(text, tmp)
    assert rc == 1 and "missing section 7" in so, f"one heading satisfied two sections:\n{so}"
    assert "missing section 6" not in so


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


# ----------------------------------------------------------- run_checks
def test_run_checks_only_bogus(tmp):
    rc, so, se = run([sys.executable, os.path.join(HERE, "run_checks.py"), "--only", "bogus_xyz"], timeout=60)
    assert rc != 0, f"exit {rc}; stdout: {so[-200:]}"
    assert "ocr_" in se + so, "valid names not listed"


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
