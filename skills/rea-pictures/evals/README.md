# rea-pictures evals

Two kinds of evals live here.

1. Deterministic checks (no LLM, no network): `lint_skill.py`, `run_checks.py`, `check_report.py`. They run in CI (`.github/workflows/rea-checks.yml`).
2. Behavior evals (`evals.json`, `trigger-queries.json`): run each prompt with and without the skill and grade with `agents/rea-grader.md`.

## Setup

```
apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa tesseract-ocr-vie \
  tesseract-ocr-jpn tesseract-ocr-chi-sim tesseract-ocr-ara tesseract-ocr-tha \
  ffmpeg fonts-noto-core fonts-noto-cjk fonts-thai-tlwg
pip install -r skills/rea-pictures/scripts/requirements.txt pytesseract opencv-contrib-python-headless pyyaml
```

Everything is optional: a check whose dependency or language pack is missing is reported as SKIP with the reason, never as FAIL.

## Run

```
python skills/rea-pictures/evals/lint_skill.py                 # static package checks
python skills/rea-pictures/evals/run_checks.py [--json] [--only ocr_ja]
python skills/rea-pictures/evals/check_report.py REPORT.md     # validate a teardown report
python skills/rea-pictures/evals/fixtures/make_fixtures.py     # regenerate fixtures (only after changing them)
```

`run_checks.py` and `lint_skill.py` exit 1 on any FAIL. `run_checks.py` always passes `--langs` per fixture.

## What each check means

| Check | Compares | Tolerance |
|---|---|---|
| ocr_cer | character error rate of `ocr_text.py` text vs ground truth (whitespace removed, NFKC) | Latin <= 0.10, other scripts <= 0.25 |
| palette | `extract_palette.py` colors vs known flat colors and area shares | RGB distance <= 16, share within 5 points |
| safe_zone | which text regions `safe_zone_check.py` flags, per platform, vs expected | exact match |
| contrast | `thumb_sim.py` per-box contrast vs exact WCAG ratio (ground-truth boxes are passed in) | within 10%, pass/fail verdict must agree |
| text_area_ratio | `ocr_text.py` text_area_ratio vs union of word boxes / image area | within 3 points |
| thumb_readability | `thumb_sim.py` readable-at-168x94 flag per box | exact match |
| saliency | top hotspot of `saliency.py` vs the object center | within 10% of width and height |
| video_cut | `video_frames.py` scene cuts vs the cut time | within 0.3 s, cut count must match |

Fixtures are drawn with Pillow from fixed parameters and seed (`make_fixtures.py`), so ground truth is exact by construction. Non-Latin strings are stored in `fixtures/texts.json` and copied into `fixtures/ground_truth.json`; they are the only non-Latin text allowed in the repo besides the generated images, and `lint_skill.py` ignores `evals/fixtures/` for that reason. Keep the fixtures folder under 3 MB.

Thresholds are never loosened to make a check pass. If a script is wrong, record it as a finding; change a tolerance only with a written reason.

`check_report.py` requires the 8 sections (English keyword or numbers 1-8), an evidence tag on every bullet in sections 2 and 3, a citation on every line with [R], and an integer 0-5 scroll-stop score.

## Adding real ads later

Only use images you own or have a license to commit. No scraped ads, no images of identifiable people without a release.

1. Put the file in `evals/fixtures/real/` (keep it small, under 300 KB).
2. Add a ground-truth entry by hand in a separate file (for example `fixtures/real_ground_truth.json`) with the same shape as the synthetic entries: `kind`, `file`, `size`, and for OCR the exact `text`, `bbox`, `lang`, `langs`, `script`, `cer_max`.
3. Record the license or ownership in the entry (`"source"`, `"license"`).
4. Measure ground truth from the original design file or by hand, not from the script under test.
5. Extend `run_checks.py` to load the extra file, then run it and review any new FAIL as either a script finding or a bad ground truth.
