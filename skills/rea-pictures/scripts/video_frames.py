#!/usr/bin/env python3
"""Extract hook frames, scene cuts and body frames from a video for rea-pictures.

Usage: python video_frames.py VIDEO --out DIR [--max-frames 20]

Needs ffmpeg and ffprobe on PATH (apt install ffmpeg); exit code 2 if missing.
Reports duration, fps, size, aspect ratio, audio presence, scene cuts
(threshold 0.3), first_cut_time and cuts_per_10s. Saves hook frames at
0, 0.5, 1, 1.5, 2, 3 s and one body frame every 2 s after 3 s (capped by
--max-frames, which limits body frames) and writes DIR/manifest.json.
Send subagents the manifest and selected frames, never the raw video.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HOOK_TIMES = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0]
SCENE_THRESHOLD = 0.3


def need_tools():
    missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    if missing:
        sys.stderr.write(f"ERROR: missing {' and '.join(missing)} on PATH. Run: apt install ffmpeg\n")
        sys.exit(2)


def probe(video):
    cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", video]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"ERROR: ffprobe failed for {video}: {r.stderr.strip()}")
    try:
        info = json.loads(r.stdout)
    except json.JSONDecodeError:
        sys.exit("ERROR: cannot parse ffprobe output")
    vs = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if not vs:
        sys.exit(f"ERROR: no video stream in {video}")
    has_audio = any(s.get("codec_type") == "audio" for s in info["streams"])
    num, _, den = (vs.get("avg_frame_rate") or "0/1").partition("/")
    try:
        fps = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        fps = 0.0
    dur = vs.get("duration") or info.get("format", {}).get("duration")
    try:
        duration = float(dur)
    except (TypeError, ValueError):
        sys.exit("ERROR: cannot determine video duration")
    w, h = int(vs["width"]), int(vs["height"])
    return {"duration_s": round(duration, 3), "fps": round(fps, 3), "width": w, "height": h,
            "aspect_ratio": round(w / h, 4), "has_audio": has_audio}


def grab(video, t, path):
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{t}", "-i", video, "-frames:v", "1", "-q:v", "2", path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0 and os.path.exists(path)


def scene_cuts(video):
    cmd = ["ffmpeg", "-hide_banner", "-i", video, "-vf",
           f"select='gt(scene,{SCENE_THRESHOLD})',showinfo", "-an", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"ERROR: ffmpeg scene detection failed: {r.stderr.strip()[-300:]}")
    return [round(float(m), 3) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("video")
    p.add_argument("--out", required=True, help="output directory for frames + manifest.json")
    p.add_argument("--max-frames", type=int, default=20, help="cap on body frames (default 20)")
    a = p.parse_args()
    if a.max_frames < 0:
        sys.exit("ERROR: --max-frames must be >= 0")
    need_tools()
    if not os.path.isfile(a.video):
        sys.exit(f"ERROR: file not found: {a.video}")
    try:
        os.makedirs(a.out, exist_ok=True)
    except OSError as e:
        sys.exit(f"ERROR: cannot create output dir {a.out}: {e}")

    meta = probe(a.video)
    dur = meta["duration_s"]

    hooks = []
    for t in HOOK_TIMES:
        if t >= dur and t != 0.0:
            continue
        path = os.path.join(a.out, f"hook_{t:.1f}.jpg")
        if grab(a.video, t, path):
            hooks.append({"time_s": t, "path": path})

    cuts = scene_cuts(a.video)
    meta.update({
        "scene_cuts_s": cuts,
        "first_cut_time": cuts[0] if cuts else None,
        "cuts_per_10s": round(len(cuts) / dur * 10, 2) if dur > 0 else 0,
    })

    body = []
    t = 5.0  # one body frame every 2 s after the 3 s hook window
    while t < dur and len(body) < a.max_frames:
        path = os.path.join(a.out, f"body_{t:.1f}.jpg")
        if grab(a.video, t, path):
            body.append({"time_s": t, "path": path})
        t += 2.0

    manifest = {"video": os.path.abspath(a.video), **meta, "hook_frames": hooks, "body_frames": body,
                "note": "Send subagents this manifest and selected frames, never the raw video."}
    mpath = os.path.join(a.out, "manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"{meta['width']}x{meta['height']} (ratio {meta['aspect_ratio']}), {dur}s, {meta['fps']} fps, "
          f"audio: {'yes' if meta['has_audio'] else 'no'}")
    print(f"Scene cuts: {len(cuts)} {cuts}; first cut {meta['first_cut_time']}; {meta['cuts_per_10s']} per 10 s")
    print(f"Frames: {len(hooks)} hook, {len(body)} body. Manifest: {mpath}")


if __name__ == "__main__":
    main()
