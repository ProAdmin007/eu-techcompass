# Translating changes

English is the authoritative version of every page. The site also exists in German, French, Spanish, Italian, Polish and Dutch. Missing translations never break the site: English is shown instead, and `python tools/build.py` lists them under *WARNINGS*.

## Why a segment workflow

Translating by having an assistant read and edit whole pages is expensive: five changed pages in six languages meant reading around 120,000 tokens per language, plus many edit rounds. Usually only a few dozen lines have changed. The segment workflow sends only those lines.

It relies on one property of the site: **each translated page has the same line structure as the English page**. A line diff of the English page therefore says exactly which lines of each translation need changing.

## Steps

Run these **before** committing the English change, because the scripts compare against `HEAD`.

1. **Extract**
   ```
   python tools/tr_extract.py WORKDIR
   ```
   Use `--base <ref>` to compare with another commit, or `--pages a.html,b.html` to limit the pages. It writes to `WORKDIR`:
   - `plan.json`: where each change goes;
   - `segments.json`: all new or changed English lines;
   - `todo-<lang>.json`: what still needs translating per language.

   It also picks up keys missing from `i18n/<lang>/ui.json` and *What's new* entries in `data/updates.json` without a translation. Lines already in `tools/translation-memory.json` are skipped.

2. **Translate** each `todo-<lang>.json` into `done-<lang>.json` (same ids, translated text), following `tools/translate-brief.md`. One assistant run per language is enough for large changes, one run for all languages for small ones, and a mid-size model (for example Sonnet) does the job well.

3. **Apply**
   ```
   python tools/tr_apply.py WORKDIR          # or --check for a dry run
   python tools/build.py
   ```
   Each translation must keep the same tags, links and `[[source-id]]` citations as the English line, or it is rejected. Accepted translations go into the translation memory, so the same text is never translated twice.

## Details

- **Citations**: numbered citation links become `[[source-id]]` during extraction; the build numbers them again per page.
- **Counters**: `<!-- COUNT:x -->` markers are emptied during extraction; the build fills them in.
- **Translating twice before a commit**: after a successful apply, `tr_apply.py` remembers the English version the translations now match (in `.git/tr-base/`, outside the repository history). The next extract compares against that version instead of `HEAD`, so only the newest changes are sent. The snapshot is dropped automatically once it equals `HEAD`.
- **Ignored**: injected `<!-- BEGIN:x -->` blocks (header, footer and other generated parts) and blank lines.

## Limits

- **New pages**: copy the English page into each language folder and translate it whole, then add its title to `i18n/<lang>/seo.json`.
- **Pages that do not align** (different number of content lines or different structure) are reported as a warning. Fix the line order so it matches the English page again, or translate that page by hand.

## Cost in practice

The first run (December 2026) covered five changed pages: 33 lines and about 15,000 characters per language. That is roughly 4,000 tokens of input per language, against about 120,000 when whole pages were read.

For small changes, let one assistant run handle all six languages. Its fixed overhead (reading the brief) then counts once instead of six times. A test with one new paragraph on the About page took a single Sonnet run 22 seconds for all six languages. All translations passed the tag, link and citation check on the first try.
