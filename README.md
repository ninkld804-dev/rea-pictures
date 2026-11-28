# rea-pictures

An [Agent Skill](https://agentskills.io) that reverse-engineers pictures, ads, thumbnails, posters and social posts. Six parallel lens agents work out **why the picture grabs attention, why it uses its tone, colors and wording, and how to make a better version**. Every claim is tied to something visible in the image.

## How it works
| Lens | Model | Answers |
|---|---|---|
| A. Inventory | Haiku | What is in the picture (objective list) |
| B. Attention | Sonnet | Where the eye lands first and why |
| C. Tone | Sonnet | Why this palette and mood for this audience |
| D. Copy | Sonnet | Hook, CTA, persuasion levers |
| E. Psychology | Sonnet | Desire, emotion, identity, trust |
| F. Improve | Sonnet | Weak spots and concrete fixes |

The main model checks the reports against the inventory and writes the final teardown, using `assets/report-template.md`. `scripts/extract_palette.py` measures dominant colors, brightness, saturation and contrast so the workers start from hard numbers.

## Repository layout
```
.claude-plugin/        plugin.json + marketplace.json (install as a Claude Code plugin)
agents/                rea-* lens subagents with model tiers set
skills/rea-pictures/
├── SKILL.md           main instructions
├── references/        lens checklists, color & tone, persuasion levers
├── scripts/           extract_palette.py (needs Pillow)
├── assets/            report template
├── examples/          filled example report
└── evals/             evals.json + input files folder
```

## Install
**Claude Code (plugin, includes the agents):**
```
/plugin marketplace add ninkld804-dev/rea-pictures
/plugin install rea-pictures@rea-pictures
```

**Skill only (any Agent Skills client):** copy `skills/rea-pictures/` into one of:
- `~/.claude/skills/` or `.claude/skills/` (Claude Code)
- `.agents/skills/` (Codex CLI, GitHub Copilot)
- `.github/skills/` (GitHub Copilot, project level)

**Claude.ai:** zip the `skills/rea-pictures/` folder and upload it under Settings → Capabilities → Skills.

## Usage
Attach an image and ask, for example: "Why does this ad work, why this color tone, and how can I make it better?" Questions can be in any language; the answer comes back in the language you asked in.

Palette script on its own:
```
pip install pillow
python skills/rea-pictures/scripts/extract_palette.py my-ad.png --colors 6
```

## License
MIT
