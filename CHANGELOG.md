# Changelog

All versions were released on 2026-11-28. Newest first.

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
