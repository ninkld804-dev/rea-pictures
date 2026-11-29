<p align="center">
  <img src="images/banner-wide.png" alt="rea-pictures: pixel-art eye logo" width="720">
</p>

<h3 align="center">Tear down any ad, thumbnail or short video.<br>Find out why it grabs attention, and how to make it better.</h3>

<p align="center">
  <a href="https://github.com/ninkld804-dev/rea-pictures/actions/workflows/rea-checks.yml"><img src="https://github.com/ninkld804-dev/rea-pictures/actions/workflows/rea-checks.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/version-1.4.1-informational" alt="version 1.4.1">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license">
  <a href="https://agentskills.io"><img src="https://img.shields.io/badge/format-Agent%20Skill-blueviolet" alt="Agent Skill"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#what-you-get">What you get</a> ·
  <a href="#install">Install</a> ·
  <a href="docs/TESTING.md">How it was tested</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![A made-up sale ad, the safe-zone and attention overlays the scripts produce, and the resulting teardown card](images/demo.png)

rea-pictures is an [Agent Skill](https://agentskills.io) for Claude Code, Codex, Cursor, Gemini CLI and other agents. Give it an ad, thumbnail, poster, product image or short video. It measures the visual first (text, colors, contrast, readability at small sizes, platform safe zones), then explains what works, what doesn't and what to change. Every claim says where it comes from.

## Quick start

```
npx skills add ninkld804-dev/rea-pictures --global --agent '*'
```

Then attach an image and ask, in any language:

> Why does this ad work, why this color tone, and how can I make it better?

Other ways to install are [below](#install). For the measurement scripts, run `python skills/rea-pictures/scripts/check_env.py` to see what is missing.

## What you get

- A one-line verdict, then why it grabs attention, tied to things you can see in the image.
- Why it uses its colors and tone, for its audience and market.
- How the copy persuades: hook, call to action, structure.
- A scroll-stop score and Google's ABCD check.
- Weak spots, including text hidden by Reels or TikTok buttons and text too small to read in a feed.
- 3 to 5 concrete fixes, a reusable checklist, and a brief for a better version.
- Risk flags for ad claims in your target market, without pretending to be legal advice.
- An evidence tag on every claim: [O] observed or measured, [R] research with a citation, [P] platform guidance, [H] heuristic.

## How it works
| Lens | Model tier | Answers |
|---|---|---|
| A. Inventory | Small | What is in the picture (objective list) |
| B. Attention | Medium | Where the eye lands first and why |
| C. Tone | Medium | Why this palette and mood for this audience |
| D. Copy | Medium | Hook, CTA, persuasion levers |
| E. Psychology | Medium | Desire, emotion, identity, trust |
| F. Improve | Medium | Weak spots and concrete fixes (after a compliance check) |
| G. Market scan (optional) | Small + web search | Shared pattern across 3 to 5 competitor visuals |
| H. Video | Medium | Hook in the first 3 seconds, branding, pacing, sound-off test |

### Model tiers

The skill names tiers, not vendors, so it runs on whatever models your tool offers. Use the cheapest tier that does the job well:

| Tier | Use it for | Example families (check your provider's current lineup) |
|---|---|---|
| Small (fast, cheap) | Listing what is in an image, reading script output, simple lookups | Claude Haiku, OpenAI mini models, Gemini Flash-Lite or Flash, small open-weight models such as gpt-oss-20b |
| Medium (balanced) | The analysis lenses, drafting, review | Claude Sonnet, OpenAI's main GPT models, Gemini Flash or Pro, large open-weight models such as gpt-oss-120b |
| Large (strongest reasoning) | The coordinator: checking reports against each other and writing the final teardown; a lens that came back weak | Claude Opus, OpenAI's top reasoning or Pro models, Gemini Pro |

If your tool cannot pick a model per subagent, every lens uses the main model (Cursor calls this `inherit`), and the skill still works. Quick mode uses no subagents at all.

Quick mode does one pass without subagents. Full mode runs the lenses in parallel, and video mode adds lens H. The main model checks every report against the inventory and the measured facts. It then writes the teardown with a scroll-stop score and an ABCD check, and every claim carries an evidence tag: [R] research, [P] platform guidance, [H] heuristic, [O] observed.

Measurement scripts (all optional) give the lenses hard numbers:
| Script | Measures |
|---|---|
| `check_env.py` | which dependencies are installed, what is missing, and the install command for your OS |
| `extract_palette.py` | dominant colors, brightness, saturation, best contrast |
| `ocr_text.py` | multilingual OCR text boxes, text-area ratio (EasyOCR or Tesseract) |
| `safe_zone_check.py` | text/CTA inside Meta, TikTok or YouTube Shorts UI zones |
| `thumb_sim.py` | readability at thumbnail sizes, per-box WCAG contrast |
| `saliency.py` | predicted attention hotspots (OpenCV) |
| `video_frames.py` | hook frames 0-3 s, scene cuts, manifest (ffmpeg) |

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
Installs the skill and the `rea-*` lens subagents. Claude Code agent files need a concrete model, so they use `haiku` for the small tier and `sonnet` for the medium tier; edit the `model:` line to change it.

<details>
<summary>OpenAI Codex</summary>

```
codex plugin marketplace add ninkld804-dev/rea-pictures
```
Then install rea-pictures from the Plugins Directory. For the lens subagents, copy `.codex/agents/*.toml` into `~/.codex/agents/` or into your project's `.codex/agents/`.

</details>

<details>
<summary>Cursor</summary>

Add this repo as a plugin marketplace in Cursor and install rea-pictures. The manifest is `.cursor-plugin/plugin.json`, and it loads the subagents from `cursor/agents/` (they inherit your chosen model). Skill only: copy `skills/rea-pictures/` into `.cursor/skills/` or `~/.cursor/skills/`.

</details>

<details>
<summary>Google Antigravity</summary>

```
git clone https://github.com/ninkld804-dev/rea-pictures
agy plugin install ./rea-pictures
```
Skill only: copy `skills/rea-pictures/` into `.agents/skills/` (workspace) or `~/.gemini/config/skills/` (global).

</details>

<details>
<summary>Gemini CLI</summary>

```
gemini extensions install https://github.com/ninkld804-dev/rea-pictures
```
Gemini support for extension subagents is a preview feature; the skill works without them.

</details>

<details>
<summary>pi</summary>

```
pi install git:github.com/ninkld804-dev/rea-pictures
```

</details>

<details>
<summary>Manual copy</summary>

Copy `skills/rea-pictures/` into the tool's skills folder:

| Tool | Project | User |
|---|---|---|
| Claude Code | `.claude/skills/` | `~/.claude/skills/` |
| Codex, Amp, Goose, Roo | `.agents/skills/` | `~/.agents/skills/` |
| GitHub Copilot | `.github/skills/` | `~/.copilot/skills/` |
| OpenCode | `.opencode/skills/` | `~/.config/opencode/skills/` |
| Kiro | `.kiro/skills/` | `~/.kiro/skills/` |
| Cline | `.cline/skills/` | `~/.cline/skills/` |

</details>

<details>
<summary>Claude.ai</summary>

Zip the `skills/rea-pictures/` folder so the zip holds the `rea-pictures` folder with `SKILL.md` inside it, then upload the zip as a custom skill in Claude's settings. Menu names change between releases, so check the Claude Help Center if you can't find the skills page.

</details>

## Usage
Attach an image and ask, for example: "Why does this ad work, why this color tone, and how can I make it better?" Questions can be in any language; the answer comes back in the language you asked in.

To run the scripts on their own, start from the repo root. `requirements.txt` installs only Pillow and numpy. OCR also needs EasyOCR (`pip install easyocr`) or Tesseract with the language packs you need (for example `apt install tesseract-ocr tesseract-ocr-jpn` plus `pip install pytesseract`). Pass the languages in the image with `--langs`, for example `--langs en,ja` (default `en`). `saliency.py` needs `opencv-contrib-python`, and `video_frames.py` needs ffmpeg. EasyOCR downloads its models from the internet the first time it runs. Run `check_env.py` to see what is installed.
```
pip install -r skills/rea-pictures/scripts/requirements.txt
python skills/rea-pictures/scripts/check_env.py --langs en,ja    # see what is still missing
python skills/rea-pictures/scripts/ocr_text.py my-ad.png --out ocr.json
python skills/rea-pictures/scripts/safe_zone_check.py my-ad.png --platform meta-stories-reels --boxes ocr.json --overlay zones.png
```

## Tested

- Blind test on 10 real cases: 47 of 53 checks passed with the skill and 27 without (88% vs 66% when only content checks count).
- OCR on real ads in English, Thai and Japanese: EasyOCR found 37 of 43 text lines, Tesseract 25.
- 40 script checks on images with known answers, 31 regression tests and 52 package checks run in CI on every push.
- Two bug hunts and an independent audit; every finding is listed with its fix.
- Known limits: six parallel agents were not more accurate than one pass, and the report checker checks format, not truth.

Details: [docs/TESTING.md](docs/TESTING.md). Changes per version: [CHANGELOG.md](CHANGELOG.md).

## Repository layout
```
images/                banner, demo, social preview and plugin icon
docs/TESTING.md        full test methods and results
CHANGELOG.md           changes and results per version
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
└── evals/             evals.json (11 cases), trigger-queries.json (23), fixtures, test scripts
```

## License
MIT
