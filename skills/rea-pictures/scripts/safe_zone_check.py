#!/usr/bin/env python3
"""Check text placement against platform UI safe zones for the rea-pictures skill.

Usage: python safe_zone_check.py IMAGE --platform NAME [--boxes ocr.json] [--overlay OUT.png]
                           [--caption-lines {1,2,3,4}]
       python safe_zone_check.py --list

Zones are fractions of width/height that platform UI may cover. Reads boxes from
the ocr_text.py JSON ("boxes" with "bbox" and "text") and reports every box that
overlaps a danger zone, with the share of the box inside the zone. Without
--boxes only the zones are drawn. Requires Pillow (pip install pillow).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("ERROR: Pillow is not installed. Run: pip install pillow")
from _common import load_boxes, load_image

# top/bottom/left/right = fraction of the dimension covered by UI.
# Optional "extra": extra rectangles anchored to the bottom-right corner, as fractions:
# x_from_right = width of the strip, y_from_bottom = height of the strip.
PLATFORMS = {
    "meta-stories-reels": {
        "top": 0.14, "bottom": 0.35, "left": 0.06, "right": 0.06,
        "extra": [{"name": "right_rail", "x_from_right": 0.21, "y_from_bottom": 0.40}],
        "source": "official Meta Business Help diagram",
        "official": True,
        "note": "Meta safe zones for 9:16 ads in Stories, Reels, Feed and Facebook in-stream Reels "
                "(Instagram 9:16 feed video uses the same): top 14%, bottom 35%, left 6%, right 6%, plus a "
                "lower-right area 21% of the width from the right edge and 40% of the height from the bottom. "
                "Ads Manager also has a \"safe zone guide\" overlay toggle.",
    },
    "meta-reels-disclaimer": {
        "top": 0.14, "bottom": 0.40, "left": 0.06, "right": 0.06,
        "source": "unofficial stricter option, not on Meta's page",
        "official": False,
        "note": "Stricter, unofficial option: full-width 40% bottom zone. Meta's page does not give this; it was "
                "most likely a misreading of the 40% lower-right area. Kept for backward compatibility; "
                "meta-stories-reels now matches Meta's diagram.",
    },
    "tiktok-infeed": {
        "top": 240 / 1920, "bottom": 660 / 1920, "left": 120 / 1080, "right": 120 / 1080,
        "extra": [{"name": "right_rail", "x_from_right": 300 / 1080, "y_from_bottom": 1080 / 1920}],
        "source": "official TikTok template (In-Feed Standard LTR), measured",
        "official": True,
        "note": "TikTok in-feed, from 1080x1920: top 240px, bottom 660px, left 120px, right 120px, "
                "plus a lower-right unsafe column 300px wide (measured from the right edge, margin included) "
                "covering the bottom 1080px. Measured from TikTok's official In-Feed Standard LTR template.",
    },
    "tiktok-anchor": {
        "top": 252 / 1920, "bottom": 1014 / 1920, "left": 120 / 1080, "right": 120 / 1080,
        "extra": [{"name": "right_rail", "x_from_right": 240 / 1080, "y_from_bottom": 1520 / 1920}],
        "source": "official TikTok template (In-Feed with Anchor, Standard LTR), measured",
        "official": True,
        "note": "official TikTok template (In-Feed with Anchor, Standard LTR), measured; bottom shrinks with "
                "fewer caption lines: 812/878/946/1014 px at 1080x1920 for 1-4 lines. Use for ads with a "
                "product/link anchor or long captions.",
        "caption_bottom_px": {1: 812, 2: 878, 3: 946, 4: 1014},
    },
    "youtube-shorts": {
        "top": 288 / 1920, "bottom": 672 / 1920, "left": 48 / 1080, "right": 192 / 1080,
        "source": "official Google ad safe zone (vertical video ads); organic Shorts may be looser",
        "official": True,
        "note": "YouTube vertical video ads, from 1080x1920: top 288px, bottom 672px, left 48px, right 192px. "
                "From the safe zone image on Google's About video ad specs page; "
                "organic Shorts may be looser.",
    },
}
FOOTER = "Confirm in the platform's own preview; UI layouts change."


def warning_text(name):
    p = PLATFORMS[name]
    if p.get("official"):
        return (f"Zone from {p['source']}. Platform UI changes over time and varies by caption length and "
                "ad add-ons; a flag means check it in the platform preview.")
    return (f"APPROXIMATE zone: values are practitioner estimates, not numbers the platform publishes ({name}). "
            "A flag means check it, not proof. Verify in the platform's own preview before publishing.")


def zones_px(p, W, H):
    """Danger zone rectangles [x0,y0,x1,y1] in pixels, keyed by name."""
    t, b, l, r = (round(p["top"] * H), round(p["bottom"] * H),
                  round(p["left"] * W), round(p["right"] * W))
    zones = {
        "top": [0, 0, W, t],
        "bottom": [0, H - b, W, H],
        "left": [0, 0, l, H],
        "right": [W - r, 0, W, H],
    }
    for e in p.get("extra", []):
        zones[e["name"]] = [W - round(e["x_from_right"] * W), H - round(e["y_from_bottom"] * H), W, H]
    return zones


def overlap_area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def print_list():
    for name, p in PLATFORMS.items():
        print(f"{name}  [{p['source']}]")
        print(f"  top {p['top']:.3f}  bottom {p['bottom']:.3f}  left {p['left']:.3f}  right {p['right']:.3f}")
        for e in p.get("extra", []):
            print(f"  extra zone {e['name']}: {e['x_from_right']:.3f} of width from the right edge, "
                  f"bottom {e['y_from_bottom']:.3f} of height")
        print(f"  {p['note']}")
        print(f"  {warning_text(name)}")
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
    p.add_argument("--caption-lines", type=int, choices=[1, 2, 3, 4],
                   help="caption lines (1-4); only for tiktok-anchor, whose bottom zone shrinks with "
                   "fewer lines (default 4, the worst case)")
    a = p.parse_args()
    if a.list:
        print_list()
        return
    if not a.image or not a.platform:
        p.error("IMAGE and --platform are required (or use --list)")
    if a.platform not in PLATFORMS:
        sys.exit(f"ERROR: unknown platform '{a.platform}'. Choose from: {', '.join(PLATFORMS)}")
    plat = PLATFORMS[a.platform]
    if a.caption_lines is not None:
        if "caption_bottom_px" not in plat:
            sys.exit(f"ERROR: --caption-lines only applies to tiktok-anchor, not {a.platform}")
        plat = dict(plat, bottom=plat["caption_bottom_px"][a.caption_lines] / 1920)
    if a.overlay and not os.path.isdir(os.path.dirname(os.path.abspath(a.overlay))):
        sys.exit(f"ERROR: overlay directory does not exist: {os.path.dirname(os.path.abspath(a.overlay))}")
    ld = load_image(a.image)
    W, H = ld.orig_w, ld.orig_h
    fx0, fy0, fx1, fy1 = 0, 0, W, H
    if a.frame:
        try:
            fx0, fy0, fx1, fy1 = (int(v) for v in a.frame.split(","))
            assert 0 <= fx0 < fx1 <= W and 0 <= fy0 < fy1 <= H
        except Exception:
            sys.exit(f"ERROR: --frame must be x0,y0,x1,y1 inside the {W}x{H} image")
    FW, FH = fx1 - fx0, fy1 - fy0

    print(warning_text(a.platform))
    print(f"Platform {a.platform} [{plat['source']}]  image {W}x{H}"
          + (f"  frame {fx0},{fy0},{fx1},{fy1} ({FW}x{FH})" if a.frame else ""))
    if abs((FW / FH) / (9 / 16) - 1) > 0.03:
        print(f"WARNING: aspect ratio {FW / FH:.3f} differs from 9:16 (0.5625) by more than 3%; zones may not match."
              + ("" if a.frame else " If this is a phone screenshot, pass --frame with the video area."))

    zones = {n: [z[0] + fx0, z[1] + fy0, z[2] + fx0, z[3] + fy0] for n, z in zones_px(plat, FW, FH).items()}
    boxes = load_boxes(a.boxes, W, H)[0] if a.boxes else []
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
        k = ld.scale  # overlay is drawn at analysis size (long side <= 4000 px)
        base = ld.img.convert("RGBA")
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for z in zones.values():
            d.rectangle([v * k for v in z], fill=(255, 0, 0, 90))
        out = Image.alpha_composite(base, layer)
        d = ImageDraw.Draw(out)
        hit_ids = {id(b) for b, _ in hits}
        for b in boxes:
            d.rectangle([v * k for v in b["bbox"]], outline=(255, 255, 0, 255) if id(b) in hit_ids else (0, 255, 0, 255),
                        width=max(2, base.size[0] // 400))
        try:
            out.convert("RGB").save(a.overlay)
        except Exception as e:
            sys.exit(f"ERROR: cannot save overlay {a.overlay}: {e}")
        print(f"Overlay saved to {a.overlay}")
    print(FOOTER)


if __name__ == "__main__":
    main()
