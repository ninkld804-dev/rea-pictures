#!/usr/bin/env python3
"""Measure objective color facts of an image for the rea-pictures skill.

Usage: python extract_palette.py IMAGE [--colors N] [--json]

Prints dominant colors (hex + share), mean brightness, mean saturation,
warm/cool balance and the best text/background contrast ratio in the palette.
Requires Pillow (pip install pillow).
"""
import argparse
import colorsys
import json
import sys

import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from PIL import Image
    import numpy as np
except ImportError:
    sys.exit("ERROR: Pillow and numpy are required. Run: pip install pillow numpy")
from _common import load_image


def rel_luminance(rgb):
    def ch(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((rel_luminance(a), rel_luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def analyze(path, n_colors):
    ld = load_image(path)
    small = ld.img.copy()
    small.thumbnail((200, 200))
    visible = None
    if ld.has_alpha:
        al = Image.fromarray(ld.alpha).resize(small.size, Image.BILINEAR)
        visible = np.asarray(al) > 0  # fully transparent pixels are excluded
        if not visible.any():
            return {"size": ld.size_str, "aspect_ratio": round(ld.orig_w / ld.orig_h, 3),
                    "analysis_scale": ld.analysis_scale, "dominant_colors": [],
                    "mean_brightness": None, "mean_saturation": None, "warm_share_of_chromatic": None,
                    "best_contrast": {"ratio": 0.0, "pair": [None, None]},
                    "note": "image is fully transparent; no colors to report"}
        arr = np.asarray(small).copy()
        arr[~visible] = arr[visible].mean(axis=0).astype(np.uint8)
        small = Image.fromarray(arr)
    width, height = ld.orig_w, ld.orig_h
    flat = np.asarray(small).reshape(-1, 3)
    vis_flat = visible.reshape(-1) if visible is not None else np.ones(len(flat), dtype=bool)
    pixels = [tuple(int(c) for c in p) for p in flat[vis_flat]]
    total = len(pixels)

    q = small.quantize(colors=n_colors, method=Image.Quantize.FASTOCTREE)
    pal = q.getpalette()
    idx_arr = np.asarray(q).reshape(-1)[vis_flat]
    cnt = np.bincount(idx_arr, minlength=len(pal) // 3)
    counts = sorted(((int(c), i) for i, c in enumerate(cnt) if c > 0), reverse=True)
    colors = []
    for count, idx in counts:
        rgb = tuple(pal[idx * 3: idx * 3 + 3])
        colors.append({"hex": "#%02X%02X%02X" % rgb, "share": round(count / total, 3), "rgb": rgb})

    bright = sat = 0.0
    warm = cool = 0
    for r, g, b in pixels:
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        bright += v
        sat += s
        if s > 0.15 and v > 0.15:
            deg = h * 360
            if deg < 70 or deg > 300:
                warm += 1
            elif 150 < deg < 270:
                cool += 1
    chromatic = warm + cool

    best = (0.0, None, None)
    for a in colors:
        for b in colors:
            if a is not b:
                c = contrast(a["rgb"], b["rgb"])
                if c > best[0]:
                    best = (c, a["hex"], b["hex"])

    return {
        "size": f"{width}x{height}",
        "aspect_ratio": round(width / height, 3),
        "analysis_scale": ld.analysis_scale,
        "dominant_colors": [{k: v for k, v in c.items() if k != "rgb"} for c in colors],
        "mean_brightness": round(bright / total, 3),
        "mean_saturation": round(sat / total, 3),
        "warm_share_of_chromatic": round(warm / chromatic, 3) if chromatic else None,
        "best_contrast": {"ratio": round(best[0], 2), "pair": [best[1], best[2]]},
        "note": "brightness/saturation 0-1; contrast >=4.5 small text, >=3 large text (WCAG)"
                + ("; transparent pixels excluded from counts, semi-transparent ones composited on white"
                   if ld.has_alpha else ""),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("image")
    p.add_argument("--colors", type=int, default=6)
    p.add_argument("--json", action="store_true", help="print raw JSON")
    a = p.parse_args()
    if not 2 <= a.colors <= 16:
        sys.exit("ERROR: --colors must be between 2 and 16")
    r = analyze(a.image, a.colors)
    if a.json:
        print(json.dumps(r, indent=2))
        return
    print(f"Size {r['size']} (ratio {r['aspect_ratio']})")
    for c in r["dominant_colors"]:
        print(f"  {c['hex']}  {c['share'] * 100:5.1f}%")
    if r.get("mean_brightness") is not None:
        print(f"Brightness {r['mean_brightness']}  Saturation {r['mean_saturation']}  "
              f"Warm share {r['warm_share_of_chromatic']}")
    bc = r["best_contrast"]
    if r.get("mean_brightness") is None:
        print(r.get("note", ""))
    elif bc["pair"][0] is None:
        print("Best contrast n/a (single color)")
    else:
        print(f"Best contrast {bc['ratio']}:1 ({bc['pair'][0]} on {bc['pair'][1]})")
    if r["analysis_scale"] != 1.0:
        print(f"(analyzed at {r['analysis_scale']}x scale)")


if __name__ == "__main__":
    main()
