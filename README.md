# rea-pictures

![rea-pictures: pixel-art eye logo over a pale sky with clouds and pyramids](images/banner.png)

An [Agent Skill](https://agentskills.io) that reverse-engineers pictures, ads, thumbnails, posters and social posts. Parallel lens agents (six for images, an optional market scan, and one for video) work out why the picture grabs attention, why it uses its tone, colors and wording, and how to make a better version. Every claim is tied to something visible in the image. It works for any country, market and language: it asks for the target market, checks current local rules instead of hardcoding any one country's laws, and answers in the language you ask in.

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
| `ocr_text.py` | multilingual OCR text boxes, text-area ratio (EasyOCR or Tesseract) |
| `safe_zone_check.py` | text/CTA inside Meta, TikTok or YouTube Shorts UI zones |
| `thumb_sim.py` | readability at thumbnail sizes, per-box WCAG contrast |
| `saliency.py` | predicted attention hotspots (OpenCV) |
| `video_frames.py` | hook frames 0-3 s, scene cuts, manifest (ffmpeg) |

## Repository layout
```
images/                banner.png (README), icon.png (plugin logo)
.claude-plugin/        Claude Code plugin + marketplace
.codex-plugin/         Codex plugin (.agents/plugins/marketplace.json is its marketplace)
.cursor-plugin/        Cursor plugin + marketplace
.antigravity-plugin/   Antigravity plugin
gemini-extension.json  Gemini CLI extension
package.json           pi package
cursor/agents/         lens subagents for Cursor
.codex/agents/         lens subagents for Codex (TOML)
agents/                rea-* lens subagents, rea-video, rea-grader (model tiers set)
skills/rea-pictures/
├── SKILL.md           main instructions
├── references/        lenses, scoring rubric, platform specs, jurisdiction-neutral compliance, video, regional conventions, color and cultural notes, persuasion
├── scripts/           measurement scripts + requirements.txt
├── assets/            report template
├── examples/          filled example report
└── evals/             evals.json (10 cases), trigger-queries.json (23), input files folder
```

## Install
The skill follows the open [Agent Skills](https://agentskills.io) format, so any tool that reads `SKILL.md` can use it. The repo also ships plugin manifests for the tools below. The lens subagents are optional: without them, the skill spawns general agents with the same briefs.

### Any agent (skills CLI)
```
npx skills add ninkld804-dev/rea-pictures --global --agent '*'
```
Use `--agent codex`, `cursor`, `antigravity`, `gemini-cli`, `github-copilot`, `windsurf`, `opencode`, `amp`, `cline`, `roo`, `goose` or `kiro-cli` for a single tool. Drop `--global` to install into the current project only.

### Claude Code
```
/plugin marketplace add ninkld804-dev/rea-pictures
/plugin install rea-pictures@rea-pictures
```
Installs the skill and the `rea-*` lens subagents with their model tiers (Haiku and Sonnet).

### OpenAI Codex
```
codex plugin marketplace add ninkld804-dev/rea-pictures
```
Then install rea-pictures from the Plugins Directory. For the lens subagents, copy `.codex/agents/*.toml` into `~/.codex/agents/` or into your project's `.codex/agents/`.

### Cursor
Add this repo as a plugin marketplace in Cursor and install rea-pictures. The manifest is `.cursor-plugin/plugin.json`, and it loads the subagents from `cursor/agents/` (they inherit your chosen model). Skill only: copy `skills/rea-pictures/` into `.cursor/skills/` or `~/.cursor/skills/`.

### Google Antigravity
```
git clone https://github.com/ninkld804-dev/rea-pictures
agy plugin install ./rea-pictures
```
Skill only: copy `skills/rea-pictures/` into `.agents/skills/` (workspace) or `~/.gemini/config/skills/` (global).

### Gemini CLI
```
gemini extensions install https://github.com/ninkld804-dev/rea-pictures
```
Gemini support for extension subagents is a preview feature; the skill works without them.

### pi
```
pi install git:github.com/ninkld804-dev/rea-pictures
```

### Manual copy
Copy `skills/rea-pictures/` into the tool's skills folder:

| Tool | Project | User |
|---|---|---|
| Claude Code | `.claude/skills/` | `~/.claude/skills/` |
| Codex, Amp, Goose, Roo | `.agents/skills/` | `~/.agents/skills/` |
| GitHub Copilot | `.github/skills/` | `~/.copilot/skills/` |
| OpenCode | `.opencode/skills/` | `~/.config/opencode/skills/` |
| Kiro | `.kiro/skills/` | `~/.kiro/skills/` |
| Cline | `.cline/skills/` | `~/.cline/skills/` |

### Claude.ai
Zip the `skills/rea-pictures/` folder so the zip holds the `rea-pictures` folder with `SKILL.md` inside it, then upload the zip as a custom skill in Claude's settings. Menu names change between releases, so check the Claude Help Center if you can't find the skills page.

## Usage
Attach an image and ask, for example: "Why does this ad work, why this color tone, and how can I make it better?" Questions can be in any language; the answer comes back in the language you asked in.

To run the scripts on their own, start from the repo root. `requirements.txt` installs only Pillow and numpy. OCR also needs EasyOCR (`pip install easyocr`) or Tesseract with the language packs you need (for example `apt install tesseract-ocr tesseract-ocr-jpn` plus `pip install pytesseract`). Pass the languages in the image with `--langs`, for example `--langs en,ja` (default `en`). `saliency.py` needs `opencv-contrib-python`, and `video_frames.py` needs ffmpeg.
```
pip install -r skills/rea-pictures/scripts/requirements.txt
python skills/rea-pictures/scripts/ocr_text.py my-ad.png --out ocr.json
python skills/rea-pictures/scripts/safe_zone_check.py my-ad.png --platform meta-stories-reels --boxes ocr.json --overlay zones.png
```

## License
MIT
