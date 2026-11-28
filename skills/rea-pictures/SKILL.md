---
name: rea-pictures
description: Reverse-engineer a picture, ad, thumbnail, poster, post or video frame with several parallel agents - why it grabs attention, why it uses this tone, colors and wording, and how to make a better version. Use when asked why a visual attracts people, why it uses a certain tone, to analyze or reverse-engineer an image or ad, or to improve it (request may be in any language).
license: MIT
compatibility: Works in any Agent Skills client. Parallel lens agents need a subagent tool (Claude Code Agent/Task). scripts/ needs Python 3.9+ and Pillow.
metadata:
  author: ninkld804-dev
  version: "1.1.0"
---

# rea-pictures - Reverse-Engineer Pictures (multi-agent)

Goal: take one or more visuals (image, ad, thumbnail, banner, social post, packaging, landing-page screenshot, video frame) and explain **what makes it work, why the creator chose it, and how to beat it** - with evidence from the picture itself, not generic design advice.

All instructions, worker briefs and worker reports are in English. Only the final answer to the user is written in the user's language.

## 0. Intake (coordinator, short)
1. Collect the input: attached images, URLs, or a description. If only a URL, fetch the page / image first. If there is no image at all, ask for one - never analyze an imagined picture.
2. Capture context in one line each (ask only what is missing and matters): platform (FB, IG, TikTok, YouTube, LINE, print...), target audience, goal (click, buy, follow, brand recall), the user's own product if they want to adapt it.
3. If several pictures are given, treat the set as a comparison: what they share = the pattern that works.
4. If the image file is on disk and Python is available, run the measurement script first and pass its output to every worker as hard facts:
   `python scripts/extract_palette.py IMAGE --colors 6`
   It returns dominant colors (hex + share), brightness, saturation, warm/cool balance and the best text contrast ratio. Its output is a few lines, so the coordinator can read it directly.

## 1. Fan-out: parallel lens agents
Spawn these workers **in one turn, in parallel**, each with the image(s) + context + script output + its own lens. Set `model` explicitly (unset = inherits the expensive parent). If the plugin's agents (`agents/rea-*.md`) are installed, call them by name; otherwise spawn a general agent with the same model and brief.

| Agent | Model | Lens |
|---|---|---|
| A. `rea-inventory` | haiku | Objective list of every element. No opinions. |
| B. `rea-attention` | sonnet | Eye path in the first 0.5s, scroll-stop score. |
| C. `rea-tone` | sonnet | Palette, mood, **why this tone** for this audience. |
| D. `rea-copy` | sonnet | Hook, CTA, typography, persuasion levers. |
| E. `rea-psychology` | sonnet | Desire/pain, emotion, identity, trust cues. |
| F. `rea-improve` | sonnet | Weak spots + 3-5 concrete improvements. |
| G. market scan (optional) | haiku + web | 3-5 reference visuals in the niche and their shared pattern. Only if web access exists and the user wants benchmarking. |

The full checklist for each lens is in [references/lenses.md](references/lenses.md) - paste the relevant section into each brief. Supporting material: [references/color-tone.md](references/color-tone.md) (color meaning incl. Thai context) and [references/persuasion-levers.md](references/persuasion-levers.md).

Brief template for every worker:
```
Objective: [lens + its checklist from references/lenses.md]
Image(s): [attached/paths]. Context: platform, audience, goal.
Measured facts: [extract_palette.py output, if any]
Rules: cite what you see (position/element) for every claim - no generic advice.
Output: bullet list, max 250 words, end with 'Confidence: high/med/low'.
```

## 2. Check (coordinator)
- Read only the capped reports. Cross-check: claims in B-F must match the Inventory (A) and the measured facts. Drop any claim about an element A did not see.
- Where two agents disagree (e.g. tone reads "luxury" vs "cheap"), keep both and say which signal drives each reading.
- If a report is thin or low-confidence, re-dispatch that lens one tier up (haiku -> sonnet -> opus). Don't redo it yourself.

## 3. Synthesize (coordinator, strong model)
Fill [assets/report-template.md](assets/report-template.md). Sections:

1. **One-line verdict** - why this picture works (or doesn't).
2. **Why it grabs attention** - top 3 reasons, each tied to a visible element.
3. **Why this tone** - palette + mood + who it speaks to + category convention.
4. **Copy & persuasion** - hook, CTA, levers used.
5. **Weak spots** - ranked.
6. **Make it better** - 3-5 concrete changes (what, where, why, expected effect); at least one each for attention, tone, copy.
7. **Reusable formula** - the pattern as a checklist.
8. Optional: **Brief for a new version** - short creative brief or image-generation prompt.

Translate the section headings into the user's language when answering.

A filled example is in [examples/example-report.md](examples/example-report.md).

## 4. Optional follow-ups (offer one, don't do unasked)
- Produce the improved design (Design artifact type or image tool if available).
- A/B test plan: 2-3 variants that each change one variable.
- Score the user's own picture against the extracted formula.

## Rules
- Evidence over taste: every claim points to something in the image.
- Separate **observation** -> **interpretation** -> **recommendation**.
- Respect IP: analyze and describe; improvements must be original, never a copy of someone else's artwork, logo or character.
- Don't identify real people by face; describe them by role ("smiling woman holding product").
- Small task (one simple image, quick take wanted): skip the fan-out and answer directly with sections 1, 2, 3, 6.
