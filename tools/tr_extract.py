#!/usr/bin/env python3
"""Extract only what needs translating after English content changes.

Translated pages keep the same line structure as the English page, so a line diff
between the English page at a git ref (default HEAD) and the current English page
tells exactly which lines changed. Only those lines are sent for translation,
instead of whole pages.

Usage:
  python tools/tr_extract.py WORKDIR [--base HEAD] [--pages a.html,b.html]

Writes to WORKDIR:
  plan.json            positions per page (applied later by tr_apply.py)
  segments.json        {id: English text} - only lines with translatable text
  todo-<lang>.json     {id: English text} still missing for that language
                       (segments already in the translation memory are skipped)

Also picks up keys missing from i18n/<lang>/ui.json and entries in
data/updates.json without a translation. New pages are out of scope: create them
first (copy the English page into the language folder) and translate them whole.
"""
from __future__ import annotations

import difflib
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGS = ["de", "fr", "es", "it", "pl", "nl"]
TM_PATH = ROOT / "tools" / "translation-memory.json"
# English version each page's translations were last synced to (outside git history).
# Lets you translate twice before committing; dropped once it equals HEAD.
SNAP_DIR = ROOT / ".git" / "tr-base"

CITE = re.compile(r'<a class="cite" href="sources\.html#src-([a-z0-9-]+)"[^>]*>\d+</a>')
ATTR_TEXT = re.compile(r'\s(?:alt|title|aria-label|placeholder)="([^"]*)"')


def git_show(ref: str, rel: str) -> str | None:
    r = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=ROOT, capture_output=True)
    return r.stdout.decode("utf-8") if r.returncode == 0 else None


COUNT = re.compile(r"(<!-- COUNT:\w+ -->)\d*(<!-- /COUNT -->)")


def norm(line: str) -> str:
    """Citations become [[id]] and counters are emptied: the build fills in both."""
    return COUNT.sub(r"\1\2", CITE.sub(lambda m: f"[[{m.group(1)}]]", line.rstrip()))


def region(text: str) -> tuple[list[str], list[tuple[str, int]]]:
    """Hand-written content between the header and footer blocks.

    Returns all lines plus a list of (normalised line, line index); injected
    BEGIN/END blocks inside the region collapse into one entry, since the build
    rewrites them anyway."""
    lines = text.split("\n")
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == "<!-- END:header -->") + 1
        end = next(i for i, l in enumerate(lines) if l.strip() == "<!-- BEGIN:footer -->")
    except StopIteration:
        raise SystemExit("page without header/footer markers")
    out, i = [], start
    while i < end:
        m = re.match(r"\s*<!-- BEGIN:([\w-]+) -->", lines[i])
        if m:
            j = i
            while j < end and lines[j].strip() != f"<!-- END:{m.group(1)} -->":
                j += 1
            out.append((f"<!--BLOCK:{m.group(1)}-->", i))
            i = j + 1
            continue
        if lines[i].strip():  # blank lines carry no content and drift between languages
            out.append((norm(lines[i]), i))
        i += 1
    return lines, out


def skeleton(line: str) -> str:
    """Structure of a line without its text, to check that a translation is aligned."""
    tags = re.findall(r"</?([a-zA-Z0-9]+)", CITE.sub("", line))
    return " ".join(tags) + "|" + ",".join(re.findall(r"\[\[([a-z0-9-]+)\]\]", line))


def translatable(line: str) -> bool:
    visible = re.sub(r"<[^>]+>", " ", re.sub(r"\[\[[a-z0-9-]+\]\]", " ", line))
    visible = html.unescape(visible) + " " + " ".join(ATTR_TEXT.findall(line))
    return bool(re.search(r"[A-Za-z]{2,}", visible))


def seg_id(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        elif isinstance(v, str):
            out[key] = v
    return out


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 1
    work = Path(args[0])
    work.mkdir(parents=True, exist_ok=True)
    explicit = "--base" in args
    base = args[args.index("--base") + 1] if explicit else "HEAD"
    if "--pages" in args:
        pages = args[args.index("--pages") + 1].split(",")
    else:
        r = subprocess.run(["git", "diff", "--name-only", base, "--", "*.html"], cwd=ROOT, capture_output=True, text=True)
        pages = [p for p in r.stdout.split() if "/" not in p]
        if not explicit and SNAP_DIR.exists():
            pages += [f.name for f in SNAP_DIR.glob("*.html") if f.name not in pages]

    tm = json.loads(TM_PATH.read_text(encoding="utf-8")) if TM_PATH.exists() else {}
    plan = {"base": base, "pages": {}, "json": []}
    segments: dict[str, str] = {}
    problems = []

    for page in pages:
        old_text = git_show(base, page)
        snap = SNAP_DIR / page
        if not explicit and snap.exists():
            if snap.read_text(encoding="utf-8") == old_text:
                snap.unlink()
            else:
                old_text = snap.read_text(encoding="utf-8")
        if old_text is None or not (ROOT / page).exists():
            continue
        (work / "en").mkdir(exist_ok=True)
        (work / "en" / page).write_text((ROOT / page).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        _, old = region(old_text)
        new_lines, new = region((ROOT / page).read_text(encoding="utf-8"))
        a, b = [x[0] for x in old], [x[0] for x in new]
        ops = []
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            if any(x.startswith("<!--BLOCK:") for x in a[i1:i2] + b[j1:j2]):
                problems.append(f"{page}: change touches an injected block, skipped")
                continue
            new_part = []
            for line in b[j1:j2]:
                indent = line[: len(line) - len(line.lstrip())]
                body = line.strip()
                if body and translatable(body):
                    sid = seg_id(body)
                    segments[sid] = body
                    new_part.append({"indent": indent, "seg": sid})
                else:
                    new_part.append({"indent": indent, "copy": body})
            ops.append({"old": [i1, i2], "new": new_part})
        if not ops:
            continue
        # check every existing translation is aligned with the old English page
        langs_ok = []
        for lang in LANGS:
            p = ROOT / lang / page
            if not p.exists():
                continue
            _, tr = region(p.read_text(encoding="utf-8"))
            if len(tr) != len(old):
                problems.append(f"{lang}/{page}: {len(tr)} content lines vs {len(old)} in English at {base}; translate by hand")
                continue
            bad = [k for k, (x, y) in enumerate(zip(old, tr)) if skeleton(x[0]) != skeleton(y[0])]
            if bad:
                problems.append(f"{lang}/{page}: structure differs from English at line(s) {[old[k][1] + 1 for k in bad[:5]]}; translate by hand")
                continue
            langs_ok.append(lang)
        plan["pages"][page] = {"ops": ops, "langs": langs_ok}

    # interface strings missing in a language
    en_ui = flatten(json.loads((ROOT / "i18n/en/ui.json").read_text(encoding="utf-8")))
    for lang in LANGS:
        p = ROOT / "i18n" / lang / "ui.json"
        have = flatten(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else {}
        for key, text in en_ui.items():
            if key not in have:
                sid = seg_id(text)
                segments[sid] = text
                plan["json"].append({"file": f"i18n/{lang}/ui.json", "key": key, "lang": lang, "seg": sid})

    # 'What's new' entries
    upd = json.loads((ROOT / "data/updates.json").read_text(encoding="utf-8"))
    for n, e in enumerate(upd.get("updates", [])):
        for field in ("title", "text"):
            en = (e.get(field) or {}).get("en")
            if not en:
                continue
            for lang in LANGS:
                if lang not in e[field]:
                    sid = seg_id(en)
                    segments[sid] = en
                    plan["json"].append({"file": "data/updates.json", "entry": n, "field": field, "lang": lang, "seg": sid})

    (work / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    (work / "segments.json").write_text(json.dumps(segments, ensure_ascii=False, indent=1), encoding="utf-8")

    needed = {lang: set() for lang in LANGS}
    for page, info in plan["pages"].items():
        for op in info["ops"]:
            for part in op["new"]:
                if "seg" in part:
                    for lang in info["langs"]:
                        needed[lang].add(part["seg"])
    for item in plan["json"]:
        needed[item["lang"]].add(item["seg"])
    total = 0
    for lang in LANGS:
        todo = {s: segments[s] for s in sorted(needed[lang]) if lang not in tm.get(s, {})}
        (work / f"todo-{lang}.json").write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
        chars = sum(len(t) for t in todo.values())
        total += chars
        print(f"{lang}: {len(todo)} segments, {chars} characters")
    print(f"pages: {', '.join(plan['pages']) or 'none'}; total {total} characters to translate")
    for p in problems:
        print("WARNING:", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
