#!/usr/bin/env python3
"""Validate a rea-pictures teardown report (Markdown). No LLM, no network.

Usage: python check_report.py REPORT.md [--json]

Checks:
  1. The 8 required sections exist: verdict, why it grabs attention, why this
     tone, copy, scores, weak spots, make it better, formula. A section matches
     by an English heading keyword (case-insensitive) OR by its number 1-8 at the
     start of the heading, so reports in any language pass with numbered headings.
  2. Every list item in the two "why" sections (2 and 3) carries an evidence tag
     [R] [P] [H] or [O].
  3. Every line containing [R] also has a citation: authors and year, a DOI,
     an arXiv id or a URL.
  4. The scroll-stop score (section 5) is an integer 0-5.
Exit code 0 if all pass, 1 otherwise.
"""
import argparse
import json
import re
import sys

SECTIONS = [  # (number, name, English heading regex)
    (1, "verdict", r"verdict"),
    (2, "why it grabs attention", r"attention"),
    (3, "why this tone", r"\btone\b"),
    (4, "copy", r"\bcopy\b"),
    (5, "scores", r"\bscores?\b"),
    (6, "weak spots", r"weak"),
    (7, "make it better", r"make it better|improve"),
    (8, "formula", r"formula"),
]
WHY = (2, 3)
QUICK = {1, 2, 3, 6, 7}  # sections Quick mode must output (SKILL.md section 1)
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
BULLET = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$")
TAG = re.compile(r"\[(?:R|P|H|O)(?:[:,][^\]]*)?\]")  # [O] or [O: script name]
R_TAG = re.compile(r"\[R(?:[:,][^\]]*)?\]")
CITE_AUTHOR_YEAR = re.compile(
    r"[A-Z][A-Za-z'’\-]+(?:\s+(?:et al\.?|(?:&|and)\s+[A-Z][A-Za-z'’\-]+))?,?\s*\(?(?:19|20)\d{2}[a-z]?\)?")
SCORE_LINE = re.compile(r"scroll[\s-]*stop", re.IGNORECASE)


def has_citation(line):
    clean = re.sub(r"\[(?:R|P|H|O)\b[:,]?", " ", line)  # drop tag markers, keep any citation inside a tag
    return bool(re.search(r"https?://\S+", clean) or re.search(r"\b10\.\d{4,9}/\S+", clean)
                or re.search(r"arxiv[:\s]*\d{4}\.\d{4,5}", clean, re.IGNORECASE)
                or CITE_AUTHOR_YEAR.search(clean))


def parse(lines):
    heads = []
    in_code = False
    for i, ln in enumerate(lines):
        if ln.strip().startswith("```"):
            in_code = not in_code
        if in_code:
            continue
        m = HEADING.match(ln)
        if m:
            heads.append({"line": i, "level": len(m.group(1)), "text": m.group(2)})
    return heads


def find_sections(lines, heads):
    found = {}
    usable = [h for h in heads if h["level"] >= 2] or heads
    for num, name, rx in SECTIONS:
        for h in usable:
            mnum = re.match(r"^(?:section\s+)?(\d+)\s*[.):\-]", h["text"], re.IGNORECASE)
            by_num = bool(mnum) and int(mnum.group(1)) == num
            by_name = re.search(rx, h["text"], re.IGNORECASE) is not None
            if by_num or by_name:
                end = len(lines)
                for h2 in heads:
                    if h2["line"] > h["line"] and h2["level"] <= h["level"]:
                        end = h2["line"]
                        break
                found[num] = {"heading": h["text"], "start": h["line"], "end": end}
                break
    return found


def check(text, mode="full"):
    lines = text.splitlines()
    errors = []
    heads = parse(lines)
    secs = find_sections(lines, heads)

    for num, name, _ in SECTIONS:
        if mode == "quick" and num not in QUICK:
            continue
        if num not in secs:
            errors.append(f"missing section {num} ({name}): no heading with that keyword or number")

    # Evidence tags in the "why" sections.
    for num in WHY:
        if num not in secs:
            continue
        s = secs[num]
        i = s["start"] + 1
        while i < s["end"]:
            m = BULLET.match(lines[i])
            if m:
                indent = len(m.group(1))
                j, item = i + 1, [lines[i]]
                while j < s["end"] and lines[j].strip() and not BULLET.match(lines[j]) \
                        and (len(lines[j]) - len(lines[j].lstrip())) > indent:
                    item.append(lines[j])
                    j += 1
                if not TAG.search(" ".join(item)):
                    errors.append(f"line {i + 1}: bullet in section {num} has no [R]/[P]/[H]/[O] tag: "
                                  f"{lines[i].strip()[:70]}")
                i = j
            else:
                i += 1

    # Every [R] needs a citation on the same line.
    for i, ln in enumerate(lines):
        is_legend = all(t in ln for t in ("[R]", "[P]", "[H]", "[O]"))  # the tag key line
        if R_TAG.search(ln) and not is_legend and not has_citation(ln):
            errors.append(f"line {i + 1}: [R] without a citation (authors and year, DOI, arXiv id or URL) "
                          f"on the same line: {ln.strip()[:70]}")

    # Scroll-stop score.
    if 5 in secs:
        s = secs[5]
        body = lines[s["start"] + 1:s["end"]]
        score = None
        for ln in body:
            m = SCORE_LINE.search(ln)
            if m:
                score = re.search(r"(\d+(?:\.\d+)?)\s*(?:/\s*5)?", ln[m.end():])
                break
        if score is None:  # translated label: first "N/5" in the section
            for ln in body:
                score = re.search(r"(\d+(?:\.\d+)?)\s*/\s*5", ln)
                if score:
                    break
        if score is None:
            errors.append("section 5: no scroll-stop score found (expected e.g. 'Scroll-stop: 3/5')")
        else:
            raw = score.group(1)
            if not re.fullmatch(r"\d+", raw) or not 0 <= int(raw) <= 5:
                errors.append(f"section 5: scroll-stop score must be an integer 0-5, got '{raw}'")
    return errors, {n: s["heading"] for n, s in secs.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("report")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--mode", choices=("full", "quick"), default="full",
                    help="quick: require only sections 1, 2, 3, 6 and 7 (Quick mode output)")
    a = ap.parse_args()
    try:
        with open(a.report, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        sys.exit(f"ERROR: cannot read {a.report}: {e}")
    errors, secs = check(text, a.mode)
    if a.json:
        print(json.dumps({"ok": not errors, "sections": secs, "errors": errors}, ensure_ascii=False, indent=2))
    else:
        for e in errors:
            print("FAIL:", e)
        print("OK: report passes all checks" if not errors else f"{len(errors)} problem(s) found")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
