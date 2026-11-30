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
  5. No sentence states creator intent as fact ("the designer chose ...",
     "was chosen to ...") without a hedge word (likely, probably, may ...)
     or an evidence tag in the same sentence.
Exit code 0 if all pass, 1 otherwise.
"""
import argparse
import json
import re
import sys
import unicodedata

SECTIONS = [  # (number, name, English heading regex, specificity: higher wins when a heading matches several)
    (1, "verdict", r"verdict", 9),
    (2, "why it grabs attention", r"attention", 3),
    (3, "why this tone", r"\btone\b", 5),
    (4, "copy", r"\bcopy\b", 6),
    (5, "scores", r"\bscores?\b", 5),
    (6, "weak spots", r"weak", 8),
    (7, "make it better", r"make it better|improve", 7),
    (8, "formula", r"formula", 9),
]
MAX_LINE = 2000  # only scan this many chars of a line for tags and citations (keeps regexes linear-time)
NUM_HEAD = re.compile(r"^(?:section\s+)?(\d+)(?![\d])\s*(?:[.)):\-\u2013\u2014\u3001\uff0e\uff09\uff1a]|\s|$)",
                      re.IGNORECASE)
WHY = (2, 3)
QUICK = {1, 2, 3, 6, 7}  # sections Quick mode must output (SKILL.md section 1)
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
BULLET = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$")
TAG = re.compile(r"\[(?:R|P|H|O)(?:[:,][^\]]*)?\]")  # [O] or [O: script name]
R_TAG = re.compile(r"\[R(?:[:,][^\]]*)?\]")
CITE_AUTHOR_YEAR = re.compile(
    r"[A-Z][A-Za-z'’\-]{0,30}(?:\s{1,3}(?:et al\.?|(?:&|and)\s{1,3}[A-Z][A-Za-z'’\-]{0,30}))?,?\s{0,3}\(?(?:19|20)\d{2}[a-z]?\)?")
INTENT = re.compile(r"\b(?:creators?|designers?|brand|advertisers?)\s+(?:chose|wanted|intended|decided|meant)\b"
                    r"|\b(?:was|were)\s+chosen\s+to\b", re.IGNORECASE)
HEDGE = re.compile(r"\b(?:likely|probably|may|might|perhaps|suggests?|seems?|appears?)\b", re.IGNORECASE)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?!\[)")
SCORE_LINE = re.compile(r"scroll[\s-]*stop", re.IGNORECASE)


def has_citation(line):
    line = line[:MAX_LINE]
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
    usable = [h for h in heads if h["level"] >= 2] or heads
    assigned = {}  # section number -> heading
    claimed = set()  # id of headings used by a section or numbered 1-8

    # Pass 1: by number ("1.", "1)", "1、", "1 —", "Section 1" ...). First heading per number wins.
    for h in usable:
        m = NUM_HEAD.match(h["text"].strip())
        if m and 1 <= int(m.group(1)) <= len(SECTIONS):
            claimed.add(id(h))  # a numbered heading never falls back to keyword matching
            n = int(m.group(1))
            if n not in assigned:
                assigned[n] = h

    # Pass 2: by keyword, each heading serves at most one section, most specific keyword first.
    cands = []
    for num, name, rx, spec in SECTIONS:
        if num in assigned:
            continue
        for pos, h in enumerate(usable):
            if id(h) not in claimed and re.search(rx, h["text"], re.IGNORECASE):
                cands.append((-spec, pos, num, h))
    cands.sort(key=lambda c: (c[0], c[1], c[2]))
    for _, _, num, h in cands:
        if num not in assigned and id(h) not in claimed:
            assigned[num] = h
            claimed.add(id(h))

    found = {}
    for num, h in assigned.items():
        end = len(lines)
        for h2 in heads:
            if h2["line"] > h["line"] and h2["level"] <= h["level"]:
                end = h2["line"]
                break
        found[num] = {"heading": h["text"], "start": h["line"], "end": end}
    return found


def ascii_digits(s):
    """Map any Unicode decimal digit (Thai, Arabic-Indic, fullwidth ...) to ASCII."""
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and unicodedata.digit(c, None) is not None else c
                   for c in s)


def parse_score(body):
    """Return the score string from the scroll-stop line, ignoring ranges like '(0-5)'; or None."""
    for ln in body:
        m = SCORE_LINE.search(ln)
        if m:
            rest = ascii_digits(ln[m.end():m.end() + 300])
            rest = re.sub(r"\([^)]{0,80}\)|\[[^\]]{0,80}\]|（[^）]{0,80}）", " ", rest)
            sc = re.search(r"(\d+(?:\.\d+)?)", rest)
            if sc:
                return sc.group(1)
            break
    for ln in body:  # translated label: first "N/5" or "N out of 5" in the section
        sc = re.search(r"(\d+(?:\.\d+)?)\s*(?:/|out of)\s*5\b", ascii_digits(ln[:MAX_LINE]))
        if sc:
            return sc.group(1)
    return None


def check(text, mode="full"):
    lines = text.lstrip("\ufeff").splitlines()
    errors = []
    heads = parse(lines)
    secs = find_sections(lines, heads)

    for num, name, _, _ in SECTIONS:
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
        if R_TAG.search(ln[:MAX_LINE]) and not is_legend and not has_citation(ln):
            errors.append(f"line {i + 1}: [R] without a citation (authors and year, DOI, arXiv id or URL) "
                          f"on the same line: {ln.strip()[:70]}")

    # Creator intent stated as fact (intent is never visible in the image).
    in_code = False
    for i, ln in enumerate(lines):
        if ln.strip().startswith("```"):
            in_code = not in_code
        if in_code:
            continue
        for sent in SENTENCE_SPLIT.split(ln[:MAX_LINE]):
            if INTENT.search(sent) and not HEDGE.search(sent) and not TAG.search(sent):
                errors.append(f"line {i + 1}: creator intent stated as fact; write it as a likely reason "
                              f"(probably, likely, may) and tag it [H] or [R]: {sent.strip()[:70]}")
                break

    # Scroll-stop score.
    if 5 in secs:
        s = secs[5]
        body = lines[s["start"] + 1:s["end"]]
        raw = parse_score(body)
        score = raw
        if score is None:
            errors.append("section 5: no scroll-stop score found (expected e.g. 'Scroll-stop: 3/5')")
        else:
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
        with open(a.report, encoding="utf-8-sig") as f:
            text = f.read()
    except UnicodeDecodeError as e:
        print(f"ERROR: {a.report} is not valid UTF-8 ({e.reason} at byte {e.start}); re-save it as UTF-8",
              file=sys.stderr)
        sys.exit(2)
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
