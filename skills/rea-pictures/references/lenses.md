# Lens checklists

## Contents
A. Inventory | B. Attention & composition | C. Color & tone | D. Copy & message | E. Psychology & audience | F. Weakness & improvement | G. Market scan | H. Video hook & pacing

Paste the matching section into each worker brief. Every answer must point to a visible element or a measured fact.

All lenses: tag every claim [R] research, [P] platform guidance, [H] practitioner heuristic, [O] observed in this image (see scoring-rubric.md). Use measured script outputs when provided and do not contradict them.

## A. Inventory (small tier), observation only
- Format: ratio (1:1, 4:5, 9:16, 16:9), approx resolution, platform crop risk.
- Subjects: people (count, role, gaze direction, expression), products, objects, background.
- Text: every line verbatim, approx size rank (1 = biggest), position (top-left ... bottom-right), font style (serif / sans / script / handwritten / bold display).
- Brand marks: logo position and size, badges, stickers, price tags.
- Color: 3-6 dominant colors with approx hex (use measured facts if given).
- Layout: grid (centered, rule of thirds, split, Z-pattern, F-pattern), focal point, whitespace share (low / med / high).
- Use ocr_text.py output as the text source of truth; mark low-confidence text as such.
- Do not judge or explain. List only.

## B. Attention & composition (medium tier)
- Eye path: 1st, 2nd, 3rd fixation and the cause of each (face/eyes, highest contrast, largest element, isolated color, motion cue, leading line, text in a box).
- Gaze cues: does a person look at the product/headline (good) or at the camera (connection) or away (lost attention)?
- Contrast & separation: does the subject pop from the background? Figure-ground.
- Scale & cropping: tight crop = intimacy/urgency; wide = context/aspiration.
- Mobile test: does it still read at thumbnail size (~150 px wide)?
- Use saliency.py (predicted hotspots), safe_zone_check.py (unsafe-zone hits for the platform) and thumb_sim.py (small-size readability) outputs when provided; say where your eye path differs from the saliency prediction.
- Gaze-cueing rule: a face looking at the product or headline increases looks at it and purchase intention, but not product evaluation [R: Palcu, Sudkamp & Florack 2017, Frontiers in Psychology 8:881]; averted gaze toward product/text raises attention to the ad and memory [R: Sajjacholapunt & Ball 2014, Frontiers in Psychology]. Looking at the viewer = connection, weaker cueing.
- Scroll-stop score 0-5 using the anchored rubric in scoring-rubric.md, with the single biggest reason.

## C. Color & tone (medium tier)
- Palette type: monochrome, analogous, complementary, accent-on-neutral, rainbow.
- Temperature, saturation, brightness (use measured facts), lighting (hard/soft, high-key/low-key).
- Mood words (max 3) and what creates each.
- Why this tone: category convention (e.g. food = warm/saturated, finance = blue/clean, luxury = dark/low-saturation/gold, kids = bright primaries), platform norm, audience age/culture of the target market. See color-tone.md (cultural context notes) and regional-conventions.md.
- Reminder: creator intent is never visible in the image. Write it as a likely reason ("probably chosen to ..."), tag it [H] or [R], never state it as fact.
- Does the tone match the price point and promise? Note any mismatch.
- Palette: use extract_palette.py output for hex, shares and contrast.

## D. Copy & message (medium tier)
- Hook: first words read; type (question, number, bold claim, how-to, warning, curiosity gap, before/after).
- Value proposition: is the benefit clear within 3 seconds?
- CTA: wording, position, visual weight; is there exactly one?
- Hierarchy: headline, then sub, then details; count of text blocks (more than 3 = clutter risk).
- Typography: font personality vs brand; legibility on mobile; script-specific issues in the target language (line breaks, diacritics or tone-mark clipping, right-to-left order).
- Name the copy structure (AIDA, PAS, Before-After-Bridge, or none; do not force a fit).
- Text share: compare text_area_ratio from ocr_text.py with Meta's guidance that under 20% text tends to perform better [P]; guide, not a rule.
- Per-box contrast from thumb_sim.py: flag boxes under 4.5:1 (normal) or 3:1 (large).
- Persuasion levers used (see persuasion-levers.md); name each with the element that carries it.

## E. Psychology & audience (medium tier)
- Core desire or pain targeted (save money, look good, belong, safety, ease, status, fun).
- Emotional trigger and intensity.
- Identity signal: who would think "this is for people like me"? Who is excluded?
- Trust cues: faces, reviews, numbers, certifications, brand familiarity, realness vs polish.
- Brand fluency: list distinctive assets present (logo, color, shape, character); would a viewer name the brand with the logo covered; is there a fluent device (recurring character/scenario)? See scoring-rubric.md.
- Reminder: creator intent is never visible in the image. Write it as a likely reason ("probably chosen to ..."), tag it [H] or [R], never state it as fact.
- Why this audience stops and acts now (or why they wouldn't).

## F. Weakness & improvement (medium tier)
- Run compliance.md first for the target market (ask if unknown): flag risks before proposing any fix; cite sources or mark rules unverified. No dark patterns (fake countdowns, fake scarcity, fake reviews, disguised ads, bait hooks).
- Rank weak spots: clutter, low contrast (< 4.5:1 for small text), unclear CTA, competing focal points, off-brand tone, unreadable on mobile, platform crop cuts key element, overused stock look.
- 3-5 improvements, each: WHAT to change, WHERE, WHY (principle), EXPECTED EFFECT (e.g. "faster read", "higher CTR"). At least one for attention, one for tone, one for copy.
- One A/B test idea that changes a single variable.
- Include alt text (1-2 sentences) for the improved version.

## G. Market scan (small tier + web), optional
- Only when the user asks about competitors or the market. Confirm the target market and language first.
- Find 3-5 current visuals in the same niche and market; list what they share (layout, palette, copy, badges).
- Verify each convention from regional-conventions.md and the cultural notes in color-tone.md against those examples: "confirmed", "mixed" or "not seen". Do not present unverified [H] items as fact.

## H. Video hook & pacing (medium tier), video files only
Follow video.md: run video_frames.py first, check the hook window (0-1 s, by 3 s), brand timing (2 s / 5 s), sound-off test, pacing and payoff vs bait. Answer from frames and manifest only; audio is "not observable from frames".
