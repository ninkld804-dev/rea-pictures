#!/usr/bin/env python3
"""Make the synthetic TikTok test ad anchor-price-ad.png (1080x1920, no third-party content).

Layout (pixels): headline "SUMMER SALE" at y 320-420, a simple shape as the product,
and the price "$19.99" in a box at x 300-700, y 960-1060. That box sits inside the
tiktok-anchor bottom zone for 4 caption lines (starts y 906), above the 1-line zone
(starts y 1108), left of the 240 px rail (starts x 840) and above the plain
tiktok-infeed bottom zone (starts y 1260).

Usage: python make_anchor_price_ad.py [OUT.png]   (default: anchor-price-ad.png next to this script)
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
HEADLINE_BOX = (100, 320, 800, 420)
PRICE_BOX = (300, 960, 700, 1060)
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"]


def font(size):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)  # Pillow >= 10.1: scalable default font


def centered(d, box, text, size, fill):
    f = font(size)
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    x = box[0] + (box[2] - box[0] - (r - l)) // 2 - l
    y = box[1] + (box[3] - box[1] - (b - t)) // 2 - t
    d.text((x, y), text, font=f, fill=fill)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "anchor-price-ad.png")
    img = Image.new("RGB", (W, H), (255, 214, 102))
    d = ImageDraw.Draw(img)
    centered(d, HEADLINE_BOX, "SUMMER SALE", 80, (200, 30, 60))
    d.ellipse((290, 500, 790, 900), fill=(40, 90, 200), outline=(20, 40, 110), width=8)  # the "product"
    d.rectangle(PRICE_BOX, fill=(255, 255, 255), outline=(200, 30, 60), width=6)
    centered(d, PRICE_BOX, "$19.99", 72, (20, 20, 20))
    img.save(out)
    print(out)


if __name__ == "__main__":
    main()
