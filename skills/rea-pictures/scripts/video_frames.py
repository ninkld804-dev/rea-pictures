#!/usr/bin/env python3
"""Extract hook frames, scene cuts and body frames from a video for rea-pictures.

Usage: python video_frames.py VIDEO --out DIR [--max-frames 20] [--max-scan-seconds 120] [--force]

Needs ffmpeg and ffprobe on PATH (apt install ffmpeg); exit code 2 if missing.
Reports duration, fps, size, aspect ratio, audio presence, scene cuts
(threshold 0.3), first_cut_time and cuts_per_10s. Saves hook frames at
0, 0.5, 1, 1.5, 2, 3 s and one body frame every 2 s after 3 s (capped by
--max-frames, which limits body frames) and writes DIR/manifest.json.
Scene detection scans only the first --max-scan-seconds (default 120) of video
and the stored scene_cuts_s list is capped at 200 entries (scene_cut_count has the
total). Every ffmpeg/ffprobe call has a timeout and only the file/pipe protocols
are allowed, so playlists cannot fetch URLs. Rotation metadata is honored (the
reported size/ratio match the extracted frames). Refuses to overwrite an existing
DIR/manifest.json unless --force. Send subagents the manifest and selected frames, never the raw video.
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
MAX_CUTS_STORED = 200
PROBE_TIMEOUT = 60
GRAB_TIMEOUT = 60
WHITELIST = ["-protocol_whitelist", "file,pipe"]
PLAYLIST_EXT = {".m3u8", ".m3u", ".ffconcat", ".concat", ".sdp", ".pls", ".xspf", ".txt"}


def run(cmd, timeout, what):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        sys.exit(f"ERROR: {what} timed out after {timeout:.0f}s")


def need_tools():
    missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    if missing:
        sys.stderr.write(f"ERROR: missing {' and '.join(missing)} on PATH. Run: apt install ffmpeg\n")
        sys.exit(2)


def probe(video):
    cmd = ["ffprobe", "-v", "error", *WHITELIST, "-print_format", "json", "-show_format", "-show_streams", "-i", video]
    r = run(cmd, PROBE_TIMEOUT, "ffprobe")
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
        sys.exit("ERROR: cannot determine video duration (still image or not a real video file?)")
    try:
        w, h = int(vs["width"]), int(vs["height"])
    except (KeyError, TypeError, ValueError):
        sys.exit("ERROR: video stream has no usable width/height")
    if w <= 0 or h <= 0:
        sys.exit("ERROR: video stream has no usable width/height")
    rot = 0
    try:
        rot = float(vs.get("tags", {}).get("rotate", 0) or 0)
    except (TypeError, ValueError):
        pass
    for sd in vs.get("side_data_list", []) or []:
        if isinstance(sd, dict) and "rotation" in sd:
            try:
                rot = float(sd["rotation"])
            except (TypeError, ValueError):
                pass
    rot = int(round(rot)) % 360
    if rot in (90, 270):  # ffmpeg auto-rotates, so the extracted frames are h x w
        w, h = h, w
    meta = {"duration_s": round(duration, 3), "fps": round(fps, 3), "width": w, "height": h,
            "aspect_ratio": round(w / h, 4), "has_audio": has_audio}
    if rot:
        meta["rotation_deg"] = rot
    return meta


def grab(video, t, path):
    cmd = ["ffmpeg", "-v", "error", "-y", *WHITELIST, "-ss", f"{t}", "-i", video, "-frames:v", "1", "-q:v", "2", path]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=GRAB_TIMEOUT)
    except subprocess.TimeoutExpired:
        sys.stderr.write(f"WARNING: frame grab at {t}s timed out; skipped\n")
        return False
    return r.returncode == 0 and os.path.exists(path)


def scene_cuts(video, scan_s):
    """Scene-cut times within the first scan_s seconds. Returns (cuts, timed_out)."""
    cmd = ["ffmpeg", "-hide_banner", *WHITELIST, "-t", f"{scan_s:.3f}", "-i", video, "-vf",
           f"select='gt(scene,{SCENE_THRESHOLD})',showinfo", "-an", "-f", "null", "-"]
    timeout = min(600.0, max(60.0, scan_s * 3))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        sys.stderr.write(f"WARNING: scene detection timed out after {timeout:.0f}s; scene cuts unavailable\n")
        return [], True
    if r.returncode != 0:
        sys.exit(f"ERROR: ffmpeg scene detection failed: {r.stderr.strip()[-300:]}")
    return [round(float(m), 3) for m in re.findall(r"pts_time:(-?[0-9.]+)", r.stderr)], False


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("video")
    p.add_argument("--out", required=True, help="output directory for frames + manifest.json")
    p.add_argument("--max-frames", type=int, default=20, help="cap on body frames (default 20)")
    p.add_argument("--max-scan-seconds", type=float, default=120.0,
                   help="scan at most this many seconds of video for scene cuts (default 120)")
    p.add_argument("--force", action="store_true", help="overwrite an existing manifest.json in --out")
    a = p.parse_args()
    if a.max_frames < 0:
        sys.exit("ERROR: --max-frames must be >= 0")
    if not a.max_scan_seconds > 0:
        sys.exit("ERROR: --max-scan-seconds must be > 0")
    need_tools()
    if not os.path.isfile(a.video):
        sys.exit(f"ERROR: file not found: {a.video}")
    if os.path.splitext(a.video)[1].lower() in PLAYLIST_EXT:
        sys.exit(f"ERROR: {a.video} looks like a playlist/script file, not a video; refusing to parse it")
    if os.path.exists(os.path.join(a.out, "manifest.json")) and not a.force:
        sys.exit(f"ERROR: {a.out}/manifest.json already exists; use --force to overwrite or choose another --out")
    video_in = os.path.abspath(a.video)  # absolute: never parsed as an option or a URL scheme
    try:
        os.makedirs(a.out, exist_ok=True)
    except OSError as e:
        sys.exit(f"ERROR: cannot create output dir {a.out}: {e}")

    meta = probe(video_in)
    dur = meta["duration_s"]

    hooks = []
    for t in HOOK_TIMES:
        if t >= dur and t != 0.0:
            continue
        path = os.path.join(a.out, f"hook_{t:.1f}.jpg")
        if grab(video_in, t, path):
            hooks.append({"time_s": t, "path": path})

    scan_s = min(dur, a.max_scan_seconds) if dur > 0 else a.max_scan_seconds
    cuts, timed_out = scene_cuts(video_in, scan_s)
    meta.update({
        "scene_cuts_s": cuts[:MAX_CUTS_STORED],
        "scene_cut_count": len(cuts),
        "scene_scan_seconds": round(scan_s, 3),
        "first_cut_time": cuts[0] if cuts else None,
        "cuts_per_10s": round(len(cuts) / scan_s * 10, 2) if scan_s > 0 else 0,
    })
    if len(cuts) > MAX_CUTS_STORED:
        meta["scene_cuts_truncated"] = True
    if scan_s < dur:
        meta["scene_scan_truncated"] = True
    if timed_out:
        meta["scene_scan_timed_out"] = True

    body = []
    t = 5.0  # one body frame every 2 s after the 3 s hook window
    while t < dur and len(body) < a.max_frames:
        path = os.path.join(a.out, f"body_{t:.1f}.jpg")
        if grab(video_in, t, path):
            body.append({"time_s": t, "path": path})
        t += 2.0

    manifest = {"video": video_in, **meta, "hook_frames": hooks, "body_frames": body,
                "note": "Send subagents this manifest and selected frames, never the raw video."}
    mpath = os.path.join(a.out, "manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"{meta['width']}x{meta['height']} (ratio {meta['aspect_ratio']}), {dur}s, {meta['fps']} fps, "
          f"audio: {'yes' if meta['has_audio'] else 'no'}")
    shown = cuts[:MAX_CUTS_STORED]
    extra = f" (first {MAX_CUTS_STORED} of {len(cuts)} listed)" if len(cuts) > MAX_CUTS_STORED else ""
    scan_note = f" (scanned first {scan_s:g}s of {dur}s)" if meta.get("scene_scan_truncated") else ""
    print(f"Scene cuts: {len(cuts)} {shown}{extra}{scan_note}; first cut {meta['first_cut_time']}; {meta['cuts_per_10s']} per 10 s")
    print(f"Frames: {len(hooks)} hook, {len(body)} body. Manifest: {mpath}")


if __name__ == "__main__":
    main()
