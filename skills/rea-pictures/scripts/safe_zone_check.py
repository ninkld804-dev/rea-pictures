#!/usr/bin/env python3
"""Check text placement against platform UI safe zones for the rea-pictures skill.

Usage: python safe_zone_check.py IMAGE --platform NAME [--boxes ocr.json] [--overlay OUT.png]
       python safe_zone_check.py --list

Zones are fractions of width/height that platform UI may cover. Reads boxes from
the ocr_text.py JSON ("boxes" with "bbox" and "text") and reports every box that
overlaps a danger zone, with the share of the box inside the zone. Without
--boxes only the zones are drawn. Requires Pillow (pip install pillow).
"""
import argparse
import json
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("ERROR: Pillow is not installed. Run: pip install pillow")

# top/bottom/left/right = fraction of the dimension covered by UI.
PLATFORMS = {
    "meta-stories-reels": {
        "top": 0.14, "bottom": 0.35, "left": 0.06, "right": 0.06,
        "source": "official (Meta)",
        "note": "Meta Stories/Reels: keep ~14% top, ~35% bottom, ~6% sides free.",
    },
    "meta-reels-disclaimer": {
        "top": 0.14, "bottom": 0.40, "left": 0.06, "right": 0.06,
        "source": "official (Meta)",
        "note": "Meta Reels with disclaimer/long caption: bottom zone grows to ~40%.",
    },
    "tiktok-infeed": {
        "top": 240 / 1920, "bottom": 660 / 1920, "left": 60 / 1080, "right": 140 / 1080,
        "source": "approximate (conservative)",
        "note": "TikTok in-feed, from 1080x1920: top 240px, bottom 660px, left 60px, right 140px.",
    },
    "youtube-shorts": {
        "top": 0.15, "bottom": 0.25, "left": 0.05, "right": 0.15,
        "source": "approximate",
        "note": "YouTube Shorts: APPROXIMATE values, right side holds the action buttons.",
    },
}
FOOTER = "Confirm in the platform's own preview; UI layouts change."


def zones_px(p, W, H):
    """Danger zone rectangles [x0,y0,x1,y1] in pixels."""
    t, b, l, r = (round(p["top"] * H), round(p["bottom"] * H),
                  round(p["left"] * W), round(p["right"] * W))
    return {
        "top": [0, 0, W, t],
        "bottom": [0, H - b, W, H],
        "left": [0, 0, l, H],
        "right": [W - r, 0, W, H],
    }


def overlap_area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def load_boxes(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        sys.exit(f"ERROR: boxes file not found: {path}")
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"ERROR: cannot read boxes JSON {path}: {e}")
    boxes = data.get("boxes") if isinstance(data, dict) else None
    if not isinstance(boxes, list) or any("bbox" not in b for b in boxes):
        sys.exit('ERROR: boxes JSON must have a "boxes" list with "bbox" entries (output of ocr_text.py)')
    return boxes


def print_list():
    for name, p in PLATFORMS.items():
        print(f"{name}  [{p['source']}]")
        print(f"  top {p['top']:.3f}  bottom {p['bottom']:.3f}  left {p['left']:.3f}  right {p['right']:.3f}")
        print(f"  {p['note']}")
    print(FOOTER)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("image", nargs="?")
    p.add_argument("--platform", help="one of: " + ", ".join(PLATFORMS))
    p.add_argument("--boxes", help="JSON from ocr_text.py --out")
    p.add_argument("--overlay", help="save image with danger zones (PNG)")
    p.add_argument("--list", action="store_true", help="list platforms and notes")
    p.add_argument("--frame", help="x0,y0,x1,y1 of the video frame inside a phone screenshot; zones are "
                   "placed on this frame and boxes outside it (status bar, comment bar) are ignored")
    a = p.parse_args()
    if a.list:
        print_list()
        return
    if not a.image or not a.platform:
        p.error("IMAGE and --platform are required (or use --list)")
    if a.platform not in PLATFORMS:
        sys.exit(f"ERROR: unknown platform '{a.platform}'. Choose from: {', '.join(PLATFORMS)}")
    plat = PLATFORMS[a.platform]
    try:
        img = Image.open(a.image).convert("RGB")
    except FileNotFoundError:
        sys.exit(f"ERROR: file not found: {a.image}")
    except Exception as e:
        sys.exit(f"ERROR: cannot open image {a.image}: {e}")
    W, H = img.size
    fx0, fy0, fx1, fy1 = 0, 0, W, H
    if a.frame:
        try:
            fx0, fy0, fx1, fy1 = (int(v) for v in a.frame.split(","))
            assert 0 <= fx0 < fx1 <= W and 0 <= fy0 < fy1 <= H
        except Exception:
            sys.exit(f"ERROR: --frame must be x0,y0,x1,y1 inside the {W}x{H} image")
    FW, FH = fx1 - fx0, fy1 - fy0

    print(f"Platform {a.platform} [{plat['source']}]  image {W}x{H}"
          + (f"  frame {fx0},{fy0},{fx1},{fy1} ({FW}x{FH})" if a.frame else ""))
    if abs((FW / FH) / (9 / 16) - 1) > 0.03:
        print(f"WARNING: aspect ratio {FW / FH:.3f} differs from 9:16 (0.5625) by more than 3%; zones may not match."
              + ("" if a.frame else " If this is a phone screenshot, pass --frame with the video area."))

    zones = {n: [z[0] + fx0, z[1] + fy0, z[2] + fx0, z[3] + fy0] for n, z in zones_px(plat, FW, FH).items()}
    boxes = load_boxes(a.boxes) if a.boxes else []
    if a.frame:
        inside = [b for b in boxes if overlap_area(b["bbox"], [fx0, fy0, fx1, fy1]) > 0]
        if len(inside) < len(boxes):
            print(f"Ignored {len(boxes) - len(inside)} text boxes outside the frame (app UI)")
        boxes = inside
    hits = []
    for b in boxes:
        bb = b["bbox"]
        area = max(1, (bb[2] - bb[0]) * (bb[3] - bb[1]))
        found = {}
        for name, z in zones.items():
            share = overlap_area(bb, z) / area
            if share > 0:
                found[name] = round(share, 3)
        if found:
            hits.append((b, found))
    if a.boxes:
        print(f"{len(hits)} of {len(boxes)} text boxes overlap a danger zone")
        for b, found in hits:
            zs = ", ".join(f"{n} {s * 100:.0f}%" for n, s in found.items())
            print(f"  '{b.get('text', '')}' {b['bbox']}: {zs}")

    if a.overlay:
        base = img.convert("RGBA")
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for z in zones.values():
            d.rectangle(z, fill=(255, 0, 0, 90))
        out = Image.alpha_composite(base, layer)
        d = ImageDraw.Draw(out)
        hit_ids = {id(b) for b, _ in hits}
        for b in boxes:
            d.rectangle(b["bbox"], outline=(255, 255, 0, 255) if id(b) in hit_ids else (0, 255, 0, 255),
                        width=max(2, W // 400))
        try:
            out.convert("RGB").save(a.overlay)
        except Exception as e:
            sys.exit(f"ERROR: cannot save overlay {a.overlay}: {e}")
        print(f"Overlay saved to {a.overlay}")
    print(FOOTER)


if __name__ == "__main__":
    main()
