#!/usr/bin/env python3
"""Put translations made from tr_extract.py output into the language pages.

Usage:
  python tools/tr_apply.py WORKDIR [--check]

Reads WORKDIR/plan.json and WORKDIR/done-<lang>.json ({id: translated text}),
checks every translation (same tags and [[source-id]] citations as the English
text), stores it in tools/translation-memory.json and applies it. Run this
before building, against the same base as tr_extract.py. With --check nothing
is written.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tr_extract import LANGS, ROOT, SNAP_DIR, TM_PATH, region  # noqa: E402


def tags(s: str) -> list[str]:
    return re.findall(r"</?[a-zA-Z0-9]+", s)


def hrefs(s: str) -> list[str]:
    return re.findall(r'href="([^"]*)"', s)


def cites(s: str) -> list[str]:
    return sorted(re.findall(r"\[\[([a-z0-9-]+)\]\]", s))


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    work = Path(sys.argv[1])
    check = "--check" in sys.argv
    plan = json.loads((work / "plan.json").read_text(encoding="utf-8"))
    segments = json.loads((work / "segments.json").read_text(encoding="utf-8"))
    tm = json.loads(TM_PATH.read_text(encoding="utf-8")) if TM_PATH.exists() else {}
    errors = []

    for lang in LANGS:
        f = work / f"done-{lang}.json"
        if not f.exists():
            continue
        for sid, text in json.loads(f.read_text(encoding="utf-8")).items():
            en = segments.get(sid)
            if en is None:
                errors.append(f"{lang}: unknown segment {sid}")
                continue
            text = text.strip()
            if tags(text) != tags(en.strip()) or cites(text) != cites(en) or sorted(hrefs(text)) != sorted(hrefs(en)):
                errors.append(f"{lang} {sid}: tags, links or citations differ from English")
                continue
            tm.setdefault(sid, {})[lang] = text

    def tr(sid, lang):
        return tm.get(sid, {}).get(lang)

    changed = []
    for page, info in plan["pages"].items():
        complete = True
        for lang in info["langs"]:
            missing = sorted({p["seg"] for op in info["ops"] for p in op["new"] if "seg" in p and not tr(p["seg"], lang)})
            if missing:
                errors.append(f"{lang}/{page}: {len(missing)} segment(s) without translation, page skipped")
                complete = False
                continue
            path = ROOT / lang / page
            lines, entries = region(path.read_text(encoding="utf-8"))
            end_index = next(i for i, l in enumerate(lines) if l.strip() == "<!-- BEGIN:footer -->")
            for op in reversed(info["ops"]):
                i1, i2 = op["old"]
                start = entries[i1][1] if i1 < len(entries) else end_index
                stop = entries[i2 - 1][1] + 1 if i2 > i1 else start
                new = [p["indent"] + (p["copy"] if "copy" in p else tr(p["seg"], lang)) for p in op["new"]]
                lines[start:stop] = new
            if not check:
                path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
            changed.append(f"{lang}/{page}")
        if complete and not check:
            # the translations now match this English version: the next extract diffs against it
            SNAP_DIR.mkdir(parents=True, exist_ok=True)
            (SNAP_DIR / page).write_text((work / "en" / page).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")

    json_files: dict[str, dict] = {}
    for item in plan["json"]:
        text = tr(item["seg"], item["lang"])
        if not text:
            errors.append(f"{item['file']}: {item.get('key') or item.get('field')} ({item['lang']}) without translation")
            continue
        data = json_files.setdefault(item["file"], json.loads((ROOT / item["file"]).read_text(encoding="utf-8")))
        if "key" in item:
            node = data
            parts = item["key"].split(".")
            for k in parts[:-1]:
                node = node.setdefault(k, {})
            node[parts[-1]] = text
        else:
            data["updates"][item["entry"]][item["field"]][item["lang"]] = text
    if not check:
        for rel, data in json_files.items():
            (ROOT / rel).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        TM_PATH.write_text(json.dumps(tm, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8", newline="\n")

    print(f"{'would update' if check else 'updated'} {len(changed)} pages and {len(json_files)} JSON files")
    for e in errors:
        print("ERROR:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
