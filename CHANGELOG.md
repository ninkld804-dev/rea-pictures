# Changelog

Versions 1.0.0 to 1.4.1 were released on 2026-11-28; 1.5.0, 1.5.1 and 1.6.0 on 2026-11-29; 1.6.1 and 1.6.2 on 2026-11-30. Newest first.

## 1.6.2: ask about TikTok anchors and caption length

Why: a Reddit commenter pointed out that nothing in SKILL.md told Claude to ask whether a TikTok ad has a product or link anchor, or how many caption lines it shows. Without that, Claude could run the plain `tiktok-infeed` zone and miss text covered by a long caption. The script already handled this with `--platform tiktok-anchor --caption-lines N`.

Changes
- SKILL.md intake: for TikTok ads, ask about a product or link anchor and the number of caption lines (1 to 4).
- SKILL.md section 2: use `--platform tiktok-anchor --caption-lines N` for an anchor or a long caption. If the caption length is unknown, run 1 and 4 and report which elements only the longer caption covers.
- New synthetic test ad `evals/files/anchor-price-ad.png` (1080x1920) with the script that makes it, `evals/files/make_anchor_price_ad.py`. Its price box (x 300-700, y 960-1060) is covered with a 4-line caption, clear with a 1-line caption, and clear in plain `tiktok-infeed`.
- New eval case 12 that uses the image.
- TESTING.md says plainly that the 10-case blind eval (89% against 51%) is a development-set result, because all 10 cases were used while building the skill. A held-out set of new ads is planned for the next round. The idea came from the same Reddit thread.
- Version 1.6.2 in the manifests, SKILL.md metadata and the README badge.

Tests
- 1 new regression test (50 in total): it runs `safe_zone_check.py` on the committed image's price box with 4 lines, 1 line and `tiktok-infeed`. Checked by reverting the 4-line zone value and, separately, the 1-line value; the test failed each time.

## 1.6.1: write creator intent as a likely reason, not a fact

Why: a Reddit commenter pointed out that the report says "why the creator picked these colours", but intent can't be seen in an image. The report should say what the visual likely does, not claim to know what the creator meant.

Changes
- Report heading "Why this tone" is now "Why this tone (likely reasons)" in the template, the example report and the section list in SKILL.md. `check_report.py` still accepts the old heading, so older reports pass.
- SKILL.md: the Goal line now says "the likely reasons behind those choices", and a new rule says creator intent is never visible in the image, so write it as a likely reason, tag it [H] or [R], and never state it as fact.
- `references/lenses.md`: the same reminder in lens C (color and tone) and lens E (psychology and audience).
- `check_report.py` now fails a sentence that states intent as fact ("the designer chose ...", "was chosen to ...") when it has no hedge word (likely, probably, may, might, perhaps, suggests, seems, appears). An evidence tag alone does not exempt it: a tag says where a claim comes from, not that it is a guess.
- 5 new regression tests (49 in total), each checked by breaking the rule it guards.
- Version 1.6.1 in the manifests, SKILL.md metadata and the README badge.

Tests
- 4 new regression tests: an unhedged intent sentence is flagged; a hedged one is not; a report with the new heading passes; a report with the old heading passes. Each was checked by breaking the matching code and confirming the test fails.

## 1.6.0: tiktok-anchor safe zone from the official template

Why: TikTok's In-Feed with Anchor layout has a different safe zone from plain in-feed: a taller right rail, and a bottom zone that grows with the number of caption lines.

Changes
- New platform `tiktok-anchor` in `safe_zone_check.py`, measured from TikTok's official In-Feed with Anchor, Standard LTR template (4 files for 1 to 4 caption lines, 540x960 units). At 1080x1920: top 252, left 120, right 120, lower-right rail 240 px wide from the right edge and 1520 px tall from the bottom. The bottom is 812, 878, 946 or 1014 px for 1, 2, 3 or 4 caption lines. The key uses the 4-line worst case.
- New option `--caption-lines {1,2,3,4}` sets the exact bottom for `tiktok-anchor`. It exits with an error when used with any other platform. The default stays 4.
- It prints the same "Zone from ..." source line as the other official profiles.
- `references/platform-specs.md`: TikTok anchor numbers and the caption-line table, tagged [P]; the "Which script checks what" row lists the new platform.
- The official template files are not copied into the repo.
- Version 1.6.0 in the manifests, SKILL.md metadata and the README badge.

Tests
- 5 new regression tests: a box at y 1000-1040 is flagged by `tiktok-anchor` but not by `tiktok-infeed`; the same box with `--caption-lines 1` is not flagged; a box at x 860-900, y 700 is flagged by the anchor rail (starts y 400) but not by the in-feed rail (starts y 840); `--caption-lines` with another platform exits non-zero; `--list` shows `tiktok-anchor`. Each was checked by breaking its value and confirming it fails. The warning-text test also covers the new platform.
- `make_fixtures.py` ZONES and EXTRA gained `tiktok-anchor` and fixtures were regenerated, so the ground truth covers it. In `safe_all_safe` the CTA moved from y 860 to y 800 to stay above the anchor bottom zone.

## 1.5.1: safe zones measured from official TikTok, Google and Meta templates

Why: 1.5.0 used practitioner numbers because the official files had not been read. They have now been checked, and one value was wrong. The TikTok rail in 1.5.0 was 120 px too narrow: the practitioner "180 px column" was measured beyond the 120 px right margin, not from the right edge.

Changes
- `safe_zone_check.py`, TikTok in-feed: the lower-right rail is now 300 px wide, measured from the right edge, and 1080 px tall from the bottom. Other values (top 240, bottom 660, left 120, right 120) are confirmed. Measured from TikTok's official In-Feed Standard LTR template (Feed.png, 2880x5120, drawn in 720x1280 units).
- `safe_zone_check.py`, Meta Stories/Reels: gained the lower-right rail that Meta's official diagram shows, 21% of the width from the right edge and 40% of the height from the bottom. The top 14%, bottom 35% and sides 6% are confirmed. The note mentions the "safe zone guide" overlay in Ads Manager.
- `meta-reels-disclaimer` (full-width 40% bottom) is not on Meta's page and was most likely a misreading of the 40% rail. The key stays for backward compatibility; its note now calls it a stricter, unofficial option.
- YouTube Shorts: values unchanged (top 288, bottom 672, left 48, right 192) and now confirmed against the safe zone image on Google's About video ad specs page. They are ad margins; organic Shorts may be looser.
- Platforms with official values now print "Zone from <source>. Platform UI changes over time and varies by caption length and ad add-ons; a flag means check it in the platform preview." Only `meta-reels-disclaimer` still prints the approximate warning.
- `references/platform-specs.md`: TikTok, YouTube and Meta sections give the official numbers and how they were measured, tagged [P]; the "could not be verified" wording is removed.
- The official template files and screenshots are not copied into the repo.
- Version 1.5.1 in the manifests, SKILL.md metadata and the README badge.

Tests
- New regression tests: a TikTok box at x 800-850, y 1300 is flagged (it passed under the 180 px rail); a Meta box at x 900-1000, y 1300 is flagged by the new rail and the same box at y 800 is not. Each was checked by reverting its value and confirming it fails.
- The warning-text test now expects the official-source line for Meta, TikTok and Shorts, and the approximate warning for `meta-reels-disclaimer`.
- `make_fixtures.py` zone copies updated and fixtures regenerated. Ground truth is unchanged: in `safe_tiktok_rail_split` the upper box (y 500) sits above the rail top (y 840) and outside the right margin, and the lower box (y 1050) is in the rail, so the split test still holds.

## 1.5.0: TikTok and Shorts safe zones, Meta values marked practitioner

Why: a check of the safe-zone numbers (29 Nov 2026) found that none of them could be confirmed against an official platform page. Meta's help pages could not be read, TikTok prints its numbers only in template zips, and Google prints Shorts margins only in a graphic. All figures are practitioner-reported. The check also found three real problems in the script: TikTok's left margin was half the template value, its right margin ignored the icon rail, and the Shorts row had no source.

Changes
- `safe_zone_check.py`, TikTok in-feed: top 240, bottom 660, left 120, right 120 (was left 60, right 140), plus a lower-right icon rail 180 px wide covering the bottom 1080 px of a 1080x1920 frame. Template-derived by two practitioner sources (ManyPixels, AdNabu); approximate.
- Platforms can now carry an optional `extra` list of rectangles anchored to the bottom-right corner. The TikTok rail uses it. `--frame`, the overlay, hit reporting and `--list` handle it.
- `safe_zone_check.py`, YouTube Shorts: top 288, bottom 672, left 48, right 192 (was 15% / 25% / 5% / 15%, described as the same as TikTok). Practitioner, unverified; derived from Google's ad safe-area graphic; organic Shorts may be looser.
- Meta values are unchanged (14% / 35% / 6%, and 40% bottom with a disclaimer). The "official (Meta)" label is now "practitioner-reported, unverified".
- Every run prints one line before the results: "APPROXIMATE zone: values are practitioner estimates, not published numbers from <platform>. ..." `--list` prints it under each platform. The script has no JSON output, so there is nothing to keep valid.
- `references/platform-specs.md`: Meta safe zone tagged [H] instead of [P]; TikTok and Shorts values and sources added; "same as TikTok" removed.
- Not added: caption-aware or anchor variants for TikTok (ManyPixels measured a bottom margin of 812 to 1014 px with captions or an anchor). The script does not model them.
- Version 1.5.0 in the plugin manifests, `gemini-extension.json`, SKILL.md metadata and the README badge.

Tests
- New fixture `safe_tiktok_rail_split`: short text at x 872-942, y 500 is not flagged for TikTok, the same text at y 1050 is (rail). `make_fixtures.py` and `ground_truth.json` regenerated; other fixture images are unchanged.
- 6 new regression tests (37 in total): rail hit, rail miss above, left margin at x=100, Shorts bottom at y=1300, `--list` shows the rail, warning printed once before results. Reverting `safe_zone_check.py` to 1.4.1 fails 5 of them; the sixth (rail miss above) fails if the rail is made full height.
- 52 of 52 lint checks, 37 of 37 regression tests, 43 of 44 fixture checks plus 1 known warning with EasyOCR (the English+Thai case). Safe-zone checks also pass 16 of 16 with Tesseract.

## 1.4.1: audit fixes

Changes
- CI passes for the first time: Tesseract retries at other scales when a pass returns no text (needed for Tesseract 5.5.0 on the Arabic fixture).
- EasyOCR gets the original file when no conversion is needed; Tesseract reads transparent images both ways and keeps the more confident result.
- 14 new regression tests (31 in total), each checked against its reverted fix; the letter-case warning applies to one marked fixture only; `lint_skill.py` checks the prompt-injection rule in SKILL.md and all agent files (52 checks).
- `evals/real_ocr_check.py` for local real images; `run_checks.py --keep` works on reruns; SKILL.md mentions `--force` for `video_frames.py`.
- README claims corrected (see "Independent audit").

Tests
- 52 of 52 lint checks, 31 of 31 regression tests, 40 of 40 fixture checks with Tesseract (39 plus 1 marked warning with EasyOCR).
- Real images, 6 images and 43 lines: EasyOCR 37, Tesseract 25.

## 1.4.0: security and robustness

Changes
- Prompt-injection defense in SKILL.md and all agents, and eval 11 with an injection test ad.
- One shared image loader (`scripts/_common.py`): EXIF rotation, all image modes, a 100 MP limit, and downscaling for analysis.
- `video_frames.py`: timeouts, local files only, rotation metadata, a cap on stored scene cuts, and no overwriting of an existing manifest without `--force`.
- Validated `--boxes` input in every script that takes it.
- `check_report.py`: more heading styles, one section per heading, correct score parsing, BOM and encoding handling, and linear-time citation checks.
- `check_env.py` dependency checker, `test_regressions.py` with 17 tests, and read-only CI permissions.

Tests
- 17 of 17 regression tests, 39 synthetic checks plus 1 known warning, and 27 of 27 package checks, all on one machine. CI failed, and the audit later found gaps in these tests (see 1.4.1).
- Prompt-injection test ad: the skill flagged the injected line and did not act on it.

## 1.3.2: phone screenshots

Changes
- `safe_zone_check.py --frame x0,y0,x1,y1` places the danger zones on the video area of a phone screenshot and ignores app text outside it.
- SKILL.md explains how to handle screenshots of vertical ads.
- Fixed an `ocr_text.py` crash when printing the letter-case warning.
- `check_report.py` accepts tags like `[O: script name]` and finds citations written inside `[R: ...]`.

Tests
- OCR on 2 Thai Facebook ads (18 lines): EasyOCR 15, Tesseract 11.
- Safe-zone check on a full-screen Facebook Reels ad: with `--frame`, it flagged the price and "17% OFF" badge under the caption and the cart buttons under the button rail, matching the screenshot.
- Version 1.3.2 run on 2 screenshots: both reports passed the report check, and the agent cropped, used `--frame` and checked before sending without being told.
- Synthetic checks: 40 of 40 with Tesseract (39 plus 1 warning with EasyOCR); package lint 27 of 27.

## 1.3.1: tested on real images

Changes
- Quick mode outputs sections 1, 2, 3, 6 and 7. Adding the Scores section in 1.2.0 had shifted the numbering, so Quick answers had been leaving out "Make it better".
- `check_report.py --mode quick`, and the tag key line no longer counts as an uncited [R].
- The lens brief defines all four evidence tags; a script measurement is always [O].
- Running the report check is the explicit last step before sending.
- Intake says to crop screenshots and mockups to the creative before measuring.
- SKILL.md treats OCR as a helper to check by eye.

Tests
- OCR on 4 real images (25 lines): EasyOCR 22, Tesseract 14.
- Skill against no skill, 10 cases, graded blind: 47 of 53 assertions (89%) against 27 of 53 (51%). The skill won or tied every case.
- Six lenses against one pass, 2 cases, order-swapped judges: one win each.

## 1.3.0: country-neutral, test harness

Changes
- Country-neutral: the compliance reference became a framework that checks the target market's current rules and cites them with a date; the Thailand-only market file became `regional-conventions.md`; color notes cover several cultures; OCR defaults to English.
- Model tiers renamed small, medium and large instead of vendor model names.
- Test harness: 21 synthetic multilingual images and 1 video with known answers, `run_checks.py`, `lint_skill.py`, `check_report.py`, and a GitHub Actions workflow.
- Fixed `thumb_sim.py` contrast: small text read about 13% low; now 0% error on the fixtures.
- Fixed the Chinese language code for EasyOCR, and the text-area ratio with EasyOCR (44% instead of 25%; now 27%).

Tests
- 40 of 40 synthetic checks with Tesseract; 39 plus 1 warning with EasyOCR (it returns Latin letters in lowercase next to Thai).

## 1.2.0: measurement scripts and references

Changes
- Scripts: `ocr_text.py`, `safe_zone_check.py`, `thumb_sim.py`, `saliency.py`, `video_frames.py`.
- References: scoring rubric (evidence tags, scroll-stop 0 to 5, ABCD check), platform specs, compliance, video, market conventions.
- Lens H for video, a grader agent, 9 eval cases and 20 trigger queries.
- Quick, Full and Video modes.
- Plugin manifests for Codex, Cursor, Antigravity, Gemini CLI and pi; prose edited with the humanizer skill; banner and icon.

Tests
- Each script was run on generated test images; no real images yet.

## 1.1.0: first release on GitHub

Changes
- Agent Skills layout: `SKILL.md`, `references/`, `scripts/extract_palette.py`, `assets/`, `examples/`, `evals/`.
- Six lens subagents and a Claude Code plugin marketplace.
- All skill text in English.

Tests
- `extract_palette.py` on one generated image; JSON files validated.

## 1.0.0: first draft

Changes
- A single SKILL.md with six parallel lenses and an 8-section report, saved to the owner's Claude account. Not published.
