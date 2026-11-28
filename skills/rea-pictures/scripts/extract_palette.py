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

try:
    from PIL import Image
except ImportError:
    sys.exit("ERROR: Pillow is not installed. Run: pip install pillow")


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
    try:
        img = Image.open(path).convert("RGB")
    except FileNotFoundError:
        sys.exit(f"ERROR: file not found: {path}")
    except Exception as e:  # unreadable / not an image
        sys.exit(f"ERROR: cannot open image {path}: {e}")

    width, height = img.size
    small = img.copy()
    small.thumbnail((200, 200))
    getter = getattr(small, "get_flattened_data", small.getdata)
    pixels = list(getter())
    total = len(pixels)

    q = small.quantize(colors=n_colors, method=Image.Quantize.FASTOCTREE)
    pal = q.getpalette()
    counts = sorted(q.getcolors(), reverse=True)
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
        "dominant_colors": [{k: v for k, v in c.items() if k != "rgb"} for c in colors],
        "mean_brightness": round(bright / total, 3),
        "mean_saturation": round(sat / total, 3),
        "warm_share_of_chromatic": round(warm / chromatic, 3) if chromatic else None,
        "best_contrast": {"ratio": round(best[0], 2), "pair": [best[1], best[2]]},
        "note": "brightness/saturation 0-1; contrast >=4.5 small text, >=3 large text (WCAG)",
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
    print(f"Brightness {r['mean_brightness']}  Saturation {r['mean_saturation']}  "
          f"Warm share {r['warm_share_of_chromatic']}")
    bc = r["best_contrast"]
    print(f"Best contrast {bc['ratio']}:1 ({bc['pair'][0]} on {bc['pair'][1]})")


if __name__ == "__main__":
    main()
