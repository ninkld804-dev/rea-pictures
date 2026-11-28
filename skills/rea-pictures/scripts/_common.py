"""Shared helpers for the rea-pictures scripts: one image loader and one --boxes loader.

Not a CLI. Imported by extract_palette.py, ocr_text.py, safe_zone_check.py,
thumb_sim.py and saliency.py.
"""
import json
import math
import sys
import warnings

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("ERROR: Pillow is not installed. Run: pip install pillow")
import numpy as np

MAX_PIXELS = 100_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
DEFAULT_MAX_SIDE = 4000


class Loaded:
    """Normalized image: upright, 8-bit RGB, alpha composited on white.

    img            PIL RGB image at analysis size (long side <= max_side)
    orig_w/orig_h  size of the upright original image
    scale          analysis_size / original_size (1.0 when not downscaled)
    alpha          uint8 array (analysis size) when the source had transparency, else None
    """

    def __init__(self, img, orig_w, orig_h, scale, alpha, mode):
        self.img, self.orig_w, self.orig_h = img, orig_w, orig_h
        self.scale, self.alpha, self.source_mode = scale, alpha, mode

    @property
    def size_str(self):
        return f"{self.orig_w}x{self.orig_h}"

    @property
    def analysis_scale(self):
        return round(self.scale, 5)

    @property
    def has_alpha(self):
        return self.alpha is not None

    def to_orig(self, bbox):
        """bbox in analysis pixels -> original pixels (ints, clipped)."""
        s = self.scale
        x0, y0, x1, y1 = (v / s for v in bbox)
        return [max(0, min(self.orig_w, int(round(x0)))), max(0, min(self.orig_h, int(round(y0)))),
                max(0, min(self.orig_w, int(round(x1)))), max(0, min(self.orig_h, int(round(y1))))]

    def to_analysis(self, bbox):
        """bbox in original pixels -> analysis pixels (ints, clipped)."""
        s = self.scale
        w, h = self.img.size
        x0, y0, x1, y1 = (v * s for v in bbox)
        x0, y0 = max(0, int(math.floor(x0))), max(0, int(math.floor(y0)))
        x1, y1 = min(w, int(math.ceil(x1))), min(h, int(math.ceil(y1)))
        return [x0, y0, x1, y1]


def _to_uint8(img):
    """16-bit / int / float single-channel PIL image -> 8-bit L."""
    arr = np.asarray(img)
    if img.mode.startswith("I;16"):
        out = arr.astype(np.float32) / 257.0
    else:
        a = arr.astype(np.float32)
        lo, hi = float(np.nanmin(a)), float(np.nanmax(a))
        if lo >= 0 and hi <= 1.0:
            out = a * 255.0
        elif lo >= 0 and hi <= 255.0:
            out = a
        elif lo >= 0 and hi <= 65535.0:
            out = a / 257.0
        else:
            out = (a - lo) * (255.0 / (hi - lo)) if hi > lo else np.zeros_like(a)
    out = np.nan_to_num(out, nan=0.0)
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "L")


def load_image(path, max_side=DEFAULT_MAX_SIDE):
    """Open, orient (EXIF), normalize mode, composite alpha on white, downscale. Exits cleanly on error."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(path)
            w0, h0 = img.size
            if w0 * h0 > MAX_PIXELS:
                sys.exit(f"ERROR: image {path} is {w0}x{h0} ({w0 * h0 / 1e6:.0f} MP), above the "
                         f"{MAX_PIXELS // 1_000_000} MP safety limit; downscale it first")
            img.load()
    except SystemExit:
        raise
    except FileNotFoundError:
        sys.exit(f"ERROR: file not found: {path}")
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        sys.exit(f"ERROR: image {path} exceeds the {MAX_PIXELS // 1_000_000} MP safety limit; downscale it first")
    except Exception as e:
        sys.exit(f"ERROR: cannot open image {path}: {e}")

    try:
        mode0 = img.mode
        try:
            img = ImageOps.exif_transpose(img)
        except Exception:
            pass
        mode = img.mode
        alpha = None
        if mode in ("I;16", "I;16L", "I;16B", "I;16N", "I", "F"):
            img = _to_uint8(img).convert("RGB")
        elif mode in ("RGBA", "LA", "PA", "RGBa", "La") or (mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            a = rgba.getchannel("A")
            alpha = np.asarray(a)
            if alpha.min() == 255:
                alpha = None
                img = rgba.convert("RGB")
            else:
                bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                img = Image.alpha_composite(bg, rgba).convert("RGB")
        else:
            img = img.convert("RGB")
        orig_w, orig_h = img.size
        scale = 1.0
        if max_side and max(orig_w, orig_h) > max_side:
            scale = max_side / max(orig_w, orig_h)
            nw, nh = max(1, round(orig_w * scale)), max(1, round(orig_h * scale))
            img = img.resize((nw, nh), Image.LANCZOS)
            if alpha is not None:
                alpha = np.asarray(Image.fromarray(alpha).resize((nw, nh), Image.BILINEAR))
            scale = nw / orig_w if orig_w >= orig_h else nh / orig_h
        return Loaded(img, orig_w, orig_h, scale, alpha, mode0)
    except MemoryError:
        sys.exit(f"ERROR: not enough memory to process {path}")
    except Exception as e:
        sys.exit(f"ERROR: cannot process image {path}: {e}")


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def load_boxes(path, W, H):
    """Read an ocr_text.py JSON and return (boxes, skipped, total).

    Each kept box is a dict with a normalized "bbox" [x0,y0,x1,y1] (ints, x0<x1, y0<y1,
    clipped to the W x H original image) and a valid numeric "height_pct". Entries that are
    not dicts, lack 4 finite numbers, or lie fully outside the image are skipped and counted.
    Prints a one-line warning to stderr when anything was skipped. Never raises.
    """
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except FileNotFoundError:
        sys.exit(f"ERROR: boxes file not found: {path}")
    except (OSError, ValueError) as e:
        sys.exit(f"ERROR: cannot read boxes JSON {path}: {e}")
    raw = data.get("boxes") if isinstance(data, dict) else data if isinstance(data, list) else None
    if not isinstance(raw, list):
        sys.exit('ERROR: boxes JSON must have a "boxes" list (output of ocr_text.py)')
    out, skipped = [], 0
    for b in raw:
        bb = b.get("bbox") if isinstance(b, dict) else None
        if not isinstance(bb, (list, tuple)) or len(bb) != 4 or not all(_num(v) for v in bb):
            skipped += 1
            continue
        x0, x1 = sorted((bb[0], bb[2]))
        y0, y1 = sorted((bb[1], bb[3]))
        x0, x1 = max(0, min(W, x0)), max(0, min(W, x1))
        y0, y1 = max(0, min(H, y0)), max(0, min(H, y1))
        if x1 <= x0 or y1 <= y0:
            skipped += 1
            continue
        nb = dict(b)
        nb["bbox"] = [int(math.floor(x0)), int(math.floor(y0)), int(math.ceil(x1)), int(math.ceil(y1))]
        hp = b.get("height_pct")
        if not _num(hp) or hp <= 0:
            hp = round(100.0 * (nb["bbox"][3] - nb["bbox"][1]) / H, 2)
        nb["height_pct"] = hp
        if not isinstance(nb.get("text"), str):
            nb["text"] = "" if nb.get("text") is None else str(nb["text"])
        out.append(nb)
    if skipped:
        sys.stderr.write(f"WARNING: skipped {skipped} of {len(raw)} boxes in {path} "
                         f"(malformed bbox or fully outside the {W}x{H} image)\n")
    return out, skipped, len(raw)
