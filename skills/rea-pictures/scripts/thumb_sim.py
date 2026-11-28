#!/usr/bin/env python3
"""Simulate small thumbnail sizes and check text legibility for the rea-pictures skill.

Usage: python thumb_sim.py IMAGE [--sizes 1280x720,320x180,168x94] [--boxes ocr.json]
                           [--sheet OUT.png] [--json]

Downscales (Lanczos, aspect kept, fit inside each size) and saves a contact
sheet for visual review. With --boxes (ocr_text.py JSON) computes WCAG contrast
between text and background per box (2-cluster k-means; 3:1 for large text
>= 5% of image height, else 4.5:1) and flags boxes under 8 px tall at the
smallest size as likely unreadable. Requires Pillow and numpy.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from PIL import Image
except ImportError:
    sys.exit("ERROR: Pillow is not installed. Run: pip install pillow")
try:
    import numpy as np
except ImportError:
    sys.exit("ERROR: numpy is not installed. Run: pip install numpy")
from _common import load_boxes, load_image

MIN_PX = 8
LARGE_PCT = 5.0


def parse_sizes(s):
    out = []
    for part in s.split(","):
        try:
            w, h = part.lower().strip().split("x")
            w, h = int(w), int(h)
            if w <= 0 or h <= 0:
                raise ValueError
        except ValueError:
            sys.exit(f"ERROR: bad size '{part}', expected WxH like 320x180")
        out.append((w, h))
    return out


def lum(rgb):
    c = np.asarray(rgb, dtype=float) / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast_ratio(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def kmeans2(px, iters=10):
    """Simple k-means, k=2, on an (N,3) float array. Returns two centers."""
    if len(px) < 2:
        return px[0], px[0]
    lums = px @ np.array([0.2126, 0.7152, 0.0722])
    c = np.stack([px[lums.argmin()], px[lums.argmax()]])
    for _ in range(iters):
        d = ((px[:, None, :] - c[None, :, :]) ** 2).sum(axis=2)
        lab = d.argmin(axis=1)
        for k in range(2):
            if (lab == k).any():
                c[k] = px[lab == k].mean(axis=0)
    return c[0], c[1]


def pure_colors(px, c0, c1):
    """Text and background colors without anti-aliasing blur.

    Cluster means mix in blended edge pixels, which pulls the two colors
    together and understates contrast on small text. The larger cluster is the
    background (median color); the text color is the mean of the 20% of text
    pixels farthest from the background.
    """
    d0 = ((px - c0) ** 2).sum(axis=1)
    d1 = ((px - c1) ** 2).sum(axis=1)
    lab = d1 < d0
    if lab.all() or (~lab).all():
        return c0, c1
    bg_mask = lab if lab.sum() > (~lab).sum() else ~lab
    bg = np.median(px[bg_mask], axis=0)
    fg_px = px[~bg_mask]
    dist = ((fg_px - bg) ** 2).sum(axis=1)
    cut = np.quantile(dist, 0.8)
    fg = fg_px[dist >= cut].mean(axis=0)
    return fg, bg


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("image")
    p.add_argument("--sizes", default="1280x720,320x180,168x94")
    p.add_argument("--boxes", help="JSON from ocr_text.py --out")
    p.add_argument("--sheet", help="save contact sheet PNG")
    p.add_argument("--json", action="store_true", help="print JSON summary")
    a = p.parse_args()
    sizes = parse_sizes(a.sizes)
    if a.sheet and not os.path.isdir(os.path.dirname(os.path.abspath(a.sheet))):
        sys.exit(f"ERROR: sheet directory does not exist: {os.path.dirname(os.path.abspath(a.sheet))}")
    ld = load_image(a.image)
    img = ld.img
    W, H = ld.orig_w, ld.orig_h

    thumbs = []
    for w, h in sizes:
        s = min(w / W, h / H)
        tw, th = max(1, round(W * s)), max(1, round(H * s))
        thumbs.append(((w, h), s, img.resize((tw, th), Image.LANCZOS)))

    if a.sheet:
        pad = 16
        sheet_w = sum(t.width for _, _, t in thumbs) + pad * (len(thumbs) + 1)
        sheet_h = max(t.height for _, _, t in thumbs) + 2 * pad
        sheet = Image.new("RGB", (sheet_w, sheet_h), (128, 128, 128))
        x = pad
        for _, _, t in thumbs:
            sheet.paste(t, (x, pad))
            x += t.width + pad
        try:
            sheet.save(a.sheet)
        except Exception as e:
            sys.exit(f"ERROR: cannot save sheet {a.sheet}: {e}")

    smallest_scale = min(s for _, s, _ in thumbs)
    result = {"image": a.image, "size": f"{W}x{H}", "analysis_scale": ld.analysis_scale,
              "sizes": [f"{w}x{h}" for (w, h), _, _ in thumbs], "boxes": []}
    if a.sheet:
        result["sheet"] = a.sheet

    if not a.boxes:
        result["note"] = "no text boxes given: contrast not checked (run ocr_text.py --out and pass --boxes)"
    else:
        boxes, skipped, total = load_boxes(a.boxes, W, H)
        if skipped:
            result["skipped_boxes"] = skipped
        if not boxes:
            result["note"] = (f"no valid text boxes in {a.boxes} ({skipped} of {total} skipped): "
                              "contrast not checked")
        arr = np.asarray(img, dtype=float)
        for b in boxes:
            x0, y0, x1, y1 = b["bbox"]
            ax0, ay0, ax1, ay1 = ld.to_analysis(b["bbox"])
            if ax1 <= ax0 or ay1 <= ay0:
                ax0, ay0, ax1, ay1 = max(0, ax0), max(0, ay0), ax0 + 1, ay0 + 1
            crop = arr[ay0:ay1, ax0:ax1].reshape(-1, 3)
            if len(crop) > 20000:
                crop = crop[np.random.default_rng(0).choice(len(crop), 20000, replace=False)]
            c0, c1 = kmeans2(crop)
            cr = contrast_ratio(*pure_colors(crop, c0, c1))
            hp = b["height_pct"]
            thr = 3.0 if hp >= LARGE_PCT else 4.5
            px_small = (y1 - y0) * smallest_scale
            result["boxes"].append({
                "text": b.get("text", ""),
                "contrast": round(float(cr), 2),
                "threshold": thr,
                "pass": bool(cr >= thr),
                "min_px_at_smallest": round(px_small, 1),
                "readable_at_smallest": bool(px_small >= MIN_PX),
            })

    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print(f"Image {W}x{H}; sizes: {', '.join(result['sizes'])}")
    if "note" in result:
        print(f"NOTE: {result['note']}")
    if a.sheet:
        print(f"Contact sheet saved to {a.sheet} (review it visually)")
    for b in result["boxes"]:
        flags = []
        if not b["pass"]:
            flags.append("LOW CONTRAST")
        if not b["readable_at_smallest"]:
            flags.append("likely unreadable")
        print(f"  '{b['text']}': contrast {b['contrast']}:1 (need {b['threshold']}), "
              f"{b['min_px_at_smallest']}px at smallest {' '.join(flags)}".rstrip())
    if a.boxes:
        print("Contrast is estimated from 2-color clustering; gradients/photos may skew it.")


if __name__ == "__main__":
    main()
