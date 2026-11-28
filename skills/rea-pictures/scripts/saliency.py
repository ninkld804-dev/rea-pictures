#!/usr/bin/env python3
"""Predict visual attention hotspots for the rea-pictures skill.

Usage: python saliency.py IMAGE [--model spectral|finegrained] [--boxes ocr.json]
                          [--overlay OUT.png] [--json]

Computes a saliency map with OpenCV (default spectral residual), reports the
top-3 hotspots (centroid in % of width/height and share of total saliency,
from the top 10% values) and, with --boxes (ocr_text.py JSON), the share of
saliency mass inside text boxes. --overlay writes a JET heatmap at 40% alpha.
Requires opencv-contrib-python (pip install opencv-contrib-python-headless),
numpy and Pillow. Exit code 2 if OpenCV saliency is missing.
Predicted attention (spectral model), not measured eye-tracking.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import numpy as np
except ImportError:
    sys.exit("ERROR: numpy is not installed. Run: pip install numpy")
try:
    import cv2
    _ = cv2.saliency
except (ImportError, AttributeError):
    sys.stderr.write("ERROR: OpenCV with the saliency module is missing. "
                     "Run: pip install opencv-contrib-python-headless\n")
    sys.exit(2)

from _common import load_boxes, load_image

CAVEAT = "Predicted attention (spectral model), not measured eye-tracking."


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("image")
    p.add_argument("--model", choices=["spectral", "finegrained"], default="spectral")
    p.add_argument("--boxes", help="JSON from ocr_text.py --out")
    p.add_argument("--overlay", help="save heatmap overlay image")
    p.add_argument("--json", action="store_true", help="print JSON")
    a = p.parse_args()

    if a.overlay and not os.path.isdir(os.path.dirname(os.path.abspath(a.overlay))):
        sys.exit(f"ERROR: overlay directory does not exist: {os.path.dirname(os.path.abspath(a.overlay))}")
    ld = load_image(a.image)  # same loader as the other scripts: EXIF-oriented, alpha on white
    rgb = np.asarray(ld.img)
    img = np.ascontiguousarray(rgb[:, :, ::-1])  # BGR for OpenCV
    H, W = img.shape[:2]
    flat_input = float(rgb.std()) < 1.0 or min(H, W) < 8

    m = np.zeros((H, W), dtype=np.float64)
    if not flat_input:
        if a.model == "spectral":
            sal = cv2.saliency.StaticSaliencySpectralResidual_create()
        else:
            sal = cv2.saliency.StaticSaliencyFineGrained_create()
        ok, m = sal.computeSaliency(img)
        if not ok:
            sys.exit("ERROR: saliency computation failed")
        m = m.astype(np.float64)
        m = m - m.min()
    total = m.sum()
    # A near-flat saliency map has no meaningful peaks (only border artefacts).
    no_hotspot = flat_input or total <= 0 or float(m.std() / (m.max() + 1e-12)) < 0.05

    comps = []
    if not no_hotspot:
        thr = np.percentile(m, 90)
        binary = (m >= thr).astype(np.uint8)
        n, labels, stats, cents = cv2.connectedComponentsWithStats(binary, connectivity=8)
        for i in range(1, n):
            mass = m[labels == i].sum()
            comps.append((mass, cents[i]))
        comps.sort(key=lambda t: -t[0])
    hotspots = [{"x_pct": round(100 * c[0] / W, 1), "y_pct": round(100 * c[1] / H, 1),
                 "saliency_share": round(float(mass / total), 4)} for mass, c in comps[:3]]

    caveat = CAVEAT if a.model == "spectral" else CAVEAT.replace("spectral", a.model)
    result = {"image": a.image, "model": a.model, "size": ld.size_str,
              "analysis_scale": ld.analysis_scale, "hotspots": hotspots, "caveat": caveat}
    if no_hotspot:
        result["note"] = "no clear hotspot (flat or near-uniform image)"

    if a.boxes:
        boxes, skipped, _ = load_boxes(a.boxes, ld.orig_w, ld.orig_h)
        if skipped:
            result["skipped_boxes"] = skipped
        mask = np.zeros((H, W), dtype=bool)
        for b in boxes:
            x0, y0, x1, y1 = ld.to_analysis(b["bbox"])
            mask[y0:y1, x0:x1] = True
        result["text_saliency_share"] = round(float(m[mask].sum() / total), 4) if total > 0 else 0.0
        result["text_area_share"] = round(float(mask.mean()), 4)

    if a.overlay:
        norm = (cv2.normalize(m, None, 0, 255, cv2.NORM_MINMAX) if not no_hotspot else np.zeros((H, W))).astype(np.uint8)
        heat = cv2.applyColorMap(norm, cv2.COLORMAP_JET)
        out = cv2.addWeighted(heat, 0.4, img, 0.6, 0)
        if not cv2.imwrite(a.overlay, out):
            sys.exit(f"ERROR: cannot write overlay {a.overlay}")
        result["overlay"] = a.overlay

    if a.json:
        print(json.dumps(result, indent=2))
        return
    print(f"Model {a.model}; top hotspots (x%, y%, share of saliency):")
    if no_hotspot:
        print("  no clear hotspot (flat or near-uniform image)")
    for i, h in enumerate(hotspots, 1):
        print(f"  {i}. ({h['x_pct']}%, {h['y_pct']}%)  {h['saliency_share'] * 100:.1f}%")
    if "text_saliency_share" in result:
        print(f"Saliency inside text boxes: {result['text_saliency_share'] * 100:.1f}% "
              f"(text covers {result['text_area_share'] * 100:.1f}% of the image)")
    if a.overlay:
        print(f"Overlay saved to {a.overlay}")
    print(caveat)


if __name__ == "__main__":
    main()
