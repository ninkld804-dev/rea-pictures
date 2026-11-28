# rea-pictures

![rea-pictures: pixel-art eye logo over a pale sky with clouds and pyramids](images/banner.png)

An [Agent Skill](https://agentskills.io) that reverse-engineers pictures, ads, thumbnails, posters and social posts. Parallel lens agents (six for images, an optional market scan, and one for video) work out why the picture grabs attention, why it uses its tone, colors and wording, and how to make a better version. Every claim is tied to something visible in the image.

## How it works
| Lens | Model | Answers |
|---|---|---|
| A. Inventory | Haiku | What is in the picture (objective list) |
| B. Attention | Sonnet | Where the eye lands first and why |
| C. Tone | Sonnet | Why this palette and mood for this audience |
| D. Copy | Sonnet | Hook, CTA, persuasion levers |
| E. Psychology | Sonnet | Desire, emotion, identity, trust |
| F. Improve | Sonnet | Weak spots and concrete fixes (after a compliance check) |
| G. Market scan (optional) | Haiku + web search | Shared pattern across 3 to 5 competitor visuals |
| H. Video | Sonnet | Hook in the first 3 seconds, branding, pacing, sound-off test |

Quick mode does one pass without subagents. Full mode runs the lenses in parallel, and video mode adds lens H. The main model checks every report against the inventory and the measured facts. It then writes the teardown with a scroll-stop score and an ABCD check, and every claim carries an evidence tag: [R] research, [P] platform guidance, [H] heuristic, [O] observed.

Measurement scripts (all optional) give the lenses hard numbers:
| Script | Measures |
|---|---|
| `extract_palette.py` | dominant colors, brightness, saturation, best contrast |
| `ocr_text.py` | Thai + English text boxes, text-area ratio (EasyOCR or Tesseract) |
| `safe_zone_check.py` | text/CTA inside Meta, TikTok or YouTube Shorts UI zones |
| `thumb_sim.py` | readability at thumbnail sizes, per-box WCAG contrast |
| `saliency.py` | predicted attention hotspots (OpenCV) |
| `video_frames.py` | hook frames 0-3 s, scene cuts, manifest (ffmpeg) |

## Repository layout
```
images/                banner.png (README logo)
.claude-plugin/        plugin.json + marketplace.json (install as a Claude Code plugin)
agents/                rea-* lens subagents, rea-video, rea-grader (model tiers set)
skills/rea-pictures/
├── SKILL.md           main instructions
├── references/        lenses, scoring rubric, platform specs, compliance, video, Thai market, color, persuasion
├── scripts/           measurement scripts + requirements.txt
├── assets/            report template
├── examples/          filled example report
└── evals/             evals.json (9 cases), trigger-queries.json (20), input files folder
```

## Install
Claude Code (plugin, includes the agents):
```
/plugin marketplace add ninkld804-dev/rea-pictures
/plugin install rea-pictures@rea-pictures
```

Skill only (any Agent Skills client): copy `skills/rea-pictures/` into one of:
- `~/.claude/skills/` or `.claude/skills/` (Claude Code)
- `.agents/skills/` (Codex CLI, GitHub Copilot)
- `.github/skills/` (GitHub Copilot, project level)

Claude.ai: zip the `skills/rea-pictures/` folder so the zip holds the `rea-pictures` folder with `SKILL.md` inside it, then upload the zip as a custom skill in Claude's settings. Menu names change between releases, so check the Claude Help Center if you can't find the skills page.

## Usage
Attach an image and ask, for example: "Why does this ad work, why this color tone, and how can I make it better?" Questions can be in any language; the answer comes back in the language you asked in.

To run the scripts on their own, start from the repo root. `requirements.txt` installs only Pillow and numpy. OCR also needs EasyOCR (`pip install easyocr`) or Tesseract with Thai data (`apt install tesseract-ocr tesseract-ocr-tha` plus `pip install pytesseract`). `saliency.py` needs `opencv-contrib-python`, and `video_frames.py` needs ffmpeg.
```
pip install -r skills/rea-pictures/scripts/requirements.txt
python skills/rea-pictures/scripts/ocr_text.py my-ad.png --out ocr.json
python skills/rea-pictures/scripts/safe_zone_check.py my-ad.png --platform meta-stories-reels --boxes ocr.json --overlay zones.png
```

## License
MIT
