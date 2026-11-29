#!/usr/bin/env python3
"""Static lint for the rea-pictures skill package. No LLM, no network.

Usage: python lint_skill.py [--skill-dir DIR] [--repo-root DIR] [--json]

Checks: SKILL.md frontmatter (valid YAML, name == folder name, description <= 1024
chars, compatibility <= 500), body < 500 lines, relative links in SKILL.md and
references/*.md, scripts named in SKILL.md exist and `--help` exits 0,
evals.json and trigger-queries.json schemas, repo-root agents/*.md frontmatter
(name, description, model), JSON/TOML/YAML manifests parse, and no non-ASCII
script text (Thai, CJK, Arabic, Cyrillic, ...) in .md/.py/.json/.toml/.yaml/.yml
outside evals/fixtures/. Typographic symbols and accented Latin letters are allowed.
Exit code 1 if any check FAILs. Needs PyYAML (pip install pyyaml).
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import unicodedata

try:
    import yaml
except ImportError:
    sys.exit("ERROR: PyYAML is required. Run: pip install pyyaml")
try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None

RESULTS = []
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def rec(status, check, detail=""):
    RESULTS.append({"status": status, "check": check, "detail": detail})


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def split_frontmatter(text):
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", text, re.DOTALL)
    if not m:
        return None, text
    return m.group(1), m.group(2)


def load_frontmatter(path):
    """Returns (dict or None, body, error)."""
    try:
        text = read(path)
    except OSError as e:
        return None, "", str(e)
    raw, body = split_frontmatter(text)
    if raw is None:
        return None, text, "no YAML frontmatter block"
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as e:
        return None, body, f"invalid YAML: {str(e).splitlines()[0]}"
    if not isinstance(data, dict):
        return None, body, "frontmatter is not a mapping"
    return data, body, None


def strip_code(text):
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def check_skill_md(skill_dir):
    path = os.path.join(skill_dir, "SKILL.md")
    if not os.path.exists(path):
        rec("FAIL", "skill.md exists", path)
        return None, ""
    fm, body, err = load_frontmatter(path)
    if err:
        rec("FAIL", "skill.md frontmatter", err)
        return None, body
    rec("PASS", "skill.md frontmatter", "valid YAML")
    folder = os.path.basename(os.path.abspath(skill_dir))
    name = fm.get("name")
    rec("PASS" if name == folder else "FAIL", "skill.md name == folder", f"name={name!r}, folder={folder!r}")
    if isinstance(name, str) and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        rec("FAIL", "skill.md name format", "use lowercase letters, digits and single hyphens")
    desc = fm.get("description")
    if not isinstance(desc, str) or not desc.strip():
        rec("FAIL", "description present", "missing or not a string")
    else:
        rec("PASS" if len(desc) <= 1024 else "FAIL", "description <= 1024", f"{len(desc)} chars")
    comp = fm.get("compatibility")
    if comp is not None:
        ok = isinstance(comp, str) and len(comp) <= 500
        rec("PASS" if ok else "FAIL", "compatibility <= 500", f"{len(comp) if isinstance(comp, str) else 'not a string'}")
    n = len(body.strip("\n").splitlines())
    rec("PASS" if n < 500 else "FAIL", "SKILL.md body < 500 lines", f"{n} lines")
    return fm, body


LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|!\[[^\]]*\]\(([^)\s]+)\)")


def check_links(skill_dir):
    files = [os.path.join(skill_dir, "SKILL.md")] + sorted(glob.glob(os.path.join(skill_dir, "references", "*.md")))
    bad, total = [], 0
    for f in files:
        if not os.path.exists(f):
            continue
        for m in LINK.finditer(strip_code(read(f))):
            target = (m.group(1) or m.group(2)).split("#")[0]
            if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE):
                continue
            total += 1
            if not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(f), target))):
                bad.append(f"{os.path.relpath(f, skill_dir)} -> {target}")
    rec("FAIL" if bad else "PASS", "relative links resolve", "; ".join(bad) if bad else f"{total} links ok")


def check_scripts(skill_dir, body_text):
    text = read(os.path.join(skill_dir, "SKILL.md")) if os.path.exists(os.path.join(skill_dir, "SKILL.md")) else ""
    named = sorted(set(re.findall(r"\b((?:scripts|evals)/[A-Za-z0-9_\-]+\.py)\b", text)))
    if not named:
        rec("WARN", "scripts named in SKILL.md", "none found")
    for rel in named:
        path = os.path.join(skill_dir, rel)
        if not os.path.exists(path):
            rec("FAIL", f"script exists: {rel}", "not found")
            continue
        r = subprocess.run([sys.executable, path, "--help"], capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            rec("PASS", f"script --help: {rel}", "exit 0")
        elif r.returncode == 2 and "install" in (r.stderr + r.stdout).lower():
            rec("SKIP", f"script --help: {rel}", "exit 2, optional dependency missing")
        else:
            rec("FAIL", f"script --help: {rel}", f"exit {r.returncode}: {(r.stderr or r.stdout).strip()[-150:]}")


def check_evals(skill_dir):
    ev = os.path.join(skill_dir, "evals", "evals.json")
    try:
        data = json.loads(read(ev))
    except (OSError, json.JSONDecodeError) as e:
        rec("FAIL", "evals.json parses", str(e))
        data = None
    if data is not None:
        errs = []
        if not isinstance(data, dict) or not isinstance(data.get("evals"), list) or not data.get("skill_name"):
            errs.append("needs top-level skill_name and evals list")
        else:
            ids = set()
            for i, e in enumerate(data["evals"]):
                for k, typ in (("id", int), ("prompt", str), ("expected_output", str), ("assertions", list)):
                    if not isinstance(e.get(k), typ):
                        errs.append(f"evals[{i}].{k} missing or not {typ.__name__}")
                if isinstance(e.get("assertions"), list) and (not e["assertions"] or
                                                              not all(isinstance(a, str) for a in e["assertions"])):
                    errs.append(f"evals[{i}].assertions must be a non-empty list of strings")
                if "files" in e and not (isinstance(e["files"], list) and all(isinstance(x, str) for x in e["files"])):
                    errs.append(f"evals[{i}].files must be a list of strings")
                if e.get("id") in ids:
                    errs.append(f"duplicate id {e.get('id')}")
                ids.add(e.get("id"))
        rec("FAIL" if errs else "PASS", "evals.json schema", "; ".join(errs[:6]) or f"{len(data['evals'])} evals")
    tq = os.path.join(skill_dir, "evals", "trigger-queries.json")
    try:
        data = json.loads(read(tq))
    except (OSError, json.JSONDecodeError) as e:
        rec("FAIL", "trigger-queries.json parses", str(e))
        return
    errs = []
    if not isinstance(data, list) or not data:
        errs.append("must be a non-empty list")
    else:
        for i, q in enumerate(data):
            if not isinstance(q, dict) or not isinstance(q.get("query"), str) \
                    or not isinstance(q.get("should_trigger"), bool):
                errs.append(f"[{i}] needs query (string) and should_trigger (bool)")
    rec("FAIL" if errs else "PASS", "trigger-queries.json schema", "; ".join(errs[:6]) or f"{len(data)} queries")


def check_agents(repo_root):
    files = sorted(glob.glob(os.path.join(repo_root, "agents", "*.md")))
    if not files:
        rec("WARN", "agents/*.md", "none found")
        return
    for f in files:
        fm, _, err = load_frontmatter(f)
        rel = os.path.relpath(f, repo_root)
        if err:
            rec("FAIL", f"agent frontmatter: {rel}", err)
            continue
        miss = [k for k in ("name", "description", "model") if not (isinstance(fm.get(k), str) and fm[k].strip())]
        if miss:
            rec("FAIL", f"agent frontmatter: {rel}", "missing " + ", ".join(miss))
        elif fm["name"] != os.path.splitext(os.path.basename(f))[0]:
            rec("FAIL", f"agent frontmatter: {rel}", f"name {fm['name']!r} != file name")
        else:
            rec("PASS", f"agent frontmatter: {rel}", f"model={fm['model']}")


INJECTION_FILES = (("agents", "*.md"), (os.path.join("cursor", "agents"), "*.md"),
                   (os.path.join(".codex", "agents"), "*.toml"))
UNTRUSTED = re.compile(r"untrusted", re.IGNORECASE)
NEVER_FOLLOW = re.compile(r"never (?:follow|obey|act)|do not (?:follow|obey)|don't (?:follow|obey)", re.IGNORECASE)


def check_injection_rule(skill_dir, repo_root):
    """SKILL.md and every agent prompt must carry the untrusted-data / never-follow rule."""
    files = [os.path.join(skill_dir, "SKILL.md")]
    for sub, pat in INJECTION_FILES:
        found = sorted(glob.glob(os.path.join(repo_root, sub, pat)))
        if not found:
            rec("FAIL", f"prompt-injection rule: {sub}/{pat}", "no files found")
        files += found
    for f in files:
        rel = os.path.relpath(f, repo_root)
        try:
            text = read(f)
        except OSError as e:
            rec("FAIL", f"prompt-injection rule: {rel}", str(e))
            continue
        if UNTRUSTED.search(text) and NEVER_FOLLOW.search(text):
            rec("PASS", f"prompt-injection rule: {rel}")
        else:
            rec("FAIL", f"prompt-injection rule: {rel}",
                "must say that analyzed content is untrusted data and that instructions in it are never followed")


def walk(root, exts):
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in sorted(fn):
            if f.lower().endswith(exts):
                yield os.path.join(dp, f)


def check_manifests(repo_root):
    bad, n = [], 0
    for p in walk(repo_root, (".json", ".toml", ".yaml", ".yml")):
        rel = os.path.relpath(p, repo_root)
        if rel.replace(os.sep, "/").startswith("skills/rea-pictures/evals/fixtures/"):
            pass  # fixtures JSON must parse too
        n += 1
        try:
            if p.endswith(".json"):
                json.loads(read(p))
            elif p.endswith(".toml"):
                if tomllib is None:
                    continue
                tomllib.loads(read(p))
            else:
                list(yaml.safe_load_all(read(p)))
        except Exception as e:  # noqa: BLE001
            bad.append(f"{rel}: {str(e).splitlines()[0][:80] if str(e) else type(e).__name__}")
    rec("FAIL" if bad else "PASS", "manifests parse (JSON/TOML/YAML)", "; ".join(bad) or f"{n} files")


def is_foreign_letter(ch):
    if ord(ch) < 128:
        return False
    cat = unicodedata.category(ch)
    if cat[0] not in ("L", "M"):
        return False  # symbols, punctuation, spaces, numbers: allowed
    name = unicodedata.name(ch, "")
    return not (name.startswith("LATIN") or name.startswith("COMBINING"))


def check_scripts_text(repo_root):
    skip = os.path.join(repo_root, "skills", "rea-pictures", "evals", "fixtures") + os.sep
    local = os.path.join(repo_root, "skills", "rea-pictures", "evals", "files", "local") + os.sep  # untracked local data
    hits, n = [], 0
    for p in walk(repo_root, (".md", ".py", ".json", ".toml", ".yaml", ".yml")):
        if os.path.abspath(p).startswith((skip, local)):
            continue
        n += 1
        try:
            lines = read(p).splitlines()
        except (OSError, UnicodeDecodeError) as e:
            hits.append(f"{os.path.relpath(p, repo_root)}: unreadable ({e})")
            continue
        for i, ln in enumerate(lines, 1):
            bad = [c for c in ln if is_foreign_letter(c)]
            if bad:
                script = unicodedata.name(bad[0]).split()[0]
                hits.append(f"{os.path.relpath(p, repo_root)}:{i} ({script}, {len(bad)} chars)")
    rec("FAIL" if hits else "PASS", "no non-Latin script text outside evals/fixtures",
        "; ".join(hits[:12]) + (f"; +{len(hits) - 12} more" if len(hits) > 12 else "") if hits else f"{n} files scanned")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--skill-dir", default=os.path.dirname(here))
    ap.add_argument("--repo-root", default=None, help="default: two levels above the skill dir (skills/NAME)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    skill_dir = os.path.abspath(a.skill_dir)
    repo_root = os.path.abspath(a.repo_root or os.path.join(skill_dir, "..", ".."))

    fm, body = check_skill_md(skill_dir)
    check_links(skill_dir)
    check_scripts(skill_dir, body)
    check_evals(skill_dir)
    check_agents(repo_root)
    check_injection_rule(skill_dir, repo_root)
    check_manifests(repo_root)
    check_scripts_text(repo_root)

    counts = {s: sum(r["status"] == s for r in RESULTS) for s in ("PASS", "FAIL", "WARN", "SKIP")}
    if a.json:
        print(json.dumps({"counts": counts, "results": RESULTS}, ensure_ascii=False, indent=2))
    else:
        for r in RESULTS:
            print(f"{r['status']:5} {r['check']}  {r['detail']}")
        print("\n" + ", ".join(f"{v} {k}" for k, v in counts.items()))
    sys.exit(1 if counts["FAIL"] else 0)


if __name__ == "__main__":
    main()
