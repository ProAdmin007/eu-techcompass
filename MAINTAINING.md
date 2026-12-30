# Maintaining EU Tech Compass

A short guide to keeping the site correct and current. Every task ends with the same two commands:

```bash
python tools/build.py          # rebuild all pages and languages
python tools/build.py --check  # must print "OK" before you commit
```

All tools are plain Python 3.12+ without dependencies.

## Quarterly review (about an hour)

```bash
python tools/review.py --markdown review.md
```

The work list has four parts:

| Part | What to do |
|---|---|
| **Not verified in the last 12 months** | Open the company's imprint/annual report/press page. Check ownership, parent company, headquarters, products and website. Update the entry, then mark it as checked: `python tools/review.py --mark-verified <id>` |
| **Website now redirects to another domain** | Often an acquisition, merger or rebrand. Find out what happened; see *Processing an acquisition* below. |
| **Broken links** | Replace the link with a working official source (search the site, or use the Wayback Machine at `web.archive.org` for the same document). Remove the link if the fact is still covered by another source. |
| **Blocked automated check** | These sites refuse scripts. Open them in a browser; usually nothing is wrong. |

Tip: paste `review.md` into a GitHub issue so the checkboxes become a to-do list.

**Weekly automatic check.** A systemd timer on the web server (`eutc-review.timer`, Monday 08:00 Amsterdam time) runs
the deployed `tools/review.py --live https://eu-techcompass.eu/ --json …` against the published data (the open
data API), keeps the last twelve work lists on the server and sends a short summary of new dead links, websites that now redirect, stale entries and due reminders to
the maintainer. **Reminders** for time-bound checks (for example "a certification must be renewed by this date") go
in `data/reminders.json` with a `due` date; they are reported every week from that date until you remove the entry.

**What the weekly check also watches (no manual work until something fires).**
- **Watches** (`data/watches.json`): facts checked on a web page or API every week. `contains` fires when a text is missing
  (for example a parent company in a court register), `absent` fires when a text appears (for example a company on its
  buyer's group page), `json` fires when a value changes (for example a DPF certification status or renewal date).
  Each watch carries the task to do when it fires. Add a watch whenever you record a fact that can change: a pending
  acquisition, a certification with a public register entry, a parent company in a register. Use only URLs that answer
  plain automated requests (check with `python tools/review.py`).
- **Certifications** with a `validUntil` date are reported from 60 days before they expire.
- **Contract documents**: the data processing agreements and sub-processor lists linked in the procurement fields are
  fingerprinted every week (`/var/lib/eutc-review/state.json` on the server). A changed document is reported, so you
  can check for new sub-processors or changed transfer and deletion terms. A page counts as changed only when two
  fetches in a row agree.
- **Procurement fields** not checked for 12 months are listed, like stale entries.

## Adding a company

```bash
python tools/add_company.py
```

The script asks every field, validates the answers and inserts the entry alphabetically with today's date. Before adding, check the inclusion criteria on `alternatives.html#classification`:

- use official sources for ownership and headquarters (imprint, commercial register, annual report, press release);
- describe neutrally; write *"relevant when evaluating…"*, never *"replacement for…"*;
- inclusion is not an endorsement.

No translations are needed: company data is shown in English on every language version. Rebuild and check.

**Log every database change** in `data/changes.json` (newest first): `added`, `removed`, `updated` (with `fields`), `classification`, `watchlist`, `review` or `correction` (with a `text` note per language). It feeds the public log on `changes.html` and `api/v1/changes.json`; the build checks the company ids. Also set `meta.lastUpdated` in `data/companies.json`.

## Open data API and badge

`tools/build.py` writes a static JSON API to `api/v1/` (index, companies, one file per company, watchlist, changes, sources) from the data files; never edit those files by hand. Version 1 is a promise: fields may be added, never renamed or removed. The badge for listed companies is `assets/badge/listed-light.svg` / `listed-dark.svg`; the code picker on `open-data.html` uses `assets/js/open-data.js`. When a company is removed, its `api/v1/companies/<id>.json` stays on disk until deleted: delete it in the same commit. The web server sends `Access-Control-Allow-Origin: *` for `/api/` so browser apps can use it.

## Processing an acquisition or ownership change

1. Confirm the change with an official source (press release of buyer or seller, regulator, register).
2. Update the company in `data/companies.json`: `parentCompany`, `ownership`, `classificationNote`, `sources`, `lastVerified`, and — if control moved outside Europe — `classification` (usually `mixed`, or remove the entry if it no longer meets the criteria).
3. Add the event to `watchlist` in the same file: `name`, `origin`, `event` (what happened, with date and buyer's country), `year`, `newOwnerCountry`, `source`, `lastVerified`.
4. Rebuild and check. (Company data and the watchlist are English only; no translations to update.)

## Changing page text

- Edit the English page in the repository root (`why-europe.html`, …). Text between `<!-- BEGIN:… -->` and `<!-- END:… -->` is generated: change the data or `tools/build.py` instead.
- Cite sources with `[[source-id]]`; the build turns it into a numbered link. New sources go in `data/sources.json`.
- To keep a copy of a source document (for example a PDF that may move or disappear), put it in `assets/docs/` and add `"archive": "assets/docs/<file>"` to the source. The sources page then shows an "Archived copy" link next to the original URL; the build fails if the file is missing. Only archive documents that may be redistributed, such as official government publications.
- Make the same change in `de/`, `fr/`, `es/`, `it/` and `pl/` when you can. Until then the translated page simply shows the older text; `python tools/build.py` warns when ids, form values or citations no longer match the English page.

## "Last updated" and "What's new"

- Every page shows when it was last updated. The build sets the date itself: when the content of a page's `<main>` changes, it records today's date in `data/page-dates.json` (commit that file with the page). Changes to the header, footer or CSS/JS do not count. The same date is used for `dateModified` in the structured data and for `<lastmod>` in the sitemap.
- For a change worth announcing (a new guide or tool, a larger correction), add an entry at the top of `data/updates.json`: date, title and text per language (English is used where a language is missing). It appears on the "What's new" page (`updates.html`).

## Translations

The company database, watchlist and source summaries are **English only** — nothing to translate there.

| Changed in English | Update in each language (optional, but recommended) |
|---|---|
| A page | `<lang>/<page>.html` |
| Header, footer, labels, new country or category | `i18n/<lang>/ui.json` |
| Texts in the interactive tools | `assets/js/i18n/<lang>.js` |

Missing translations never break the site: English is used instead and `python tools/build.py` lists them under *WARNINGS*. Work through that list now and then. An AI assistant such as Claude can do it in one request, for example: *"Fix the translation warnings from tools/build.py"* or *"I changed procurement.html; update the translated pages to match"*. The English version is authoritative.

### Translating changes cheaply (segment workflow)

Translated pages keep the same line structure as the English page. That lets you translate only the lines that changed, instead of whole pages:

1. Before committing the English change: `python tools/tr_extract.py WORKDIR` (compares with `HEAD`; use `--base <ref>` otherwise). It writes `todo-<lang>.json` with only the new or changed lines, plus missing `ui.json` keys and untranslated *What's new* entries. Text already in `tools/translation-memory.json` is skipped.
2. Translate each `todo-<lang>.json` into `done-<lang>.json`, following `tools/translate-brief.md` (one assistant run per language; a mid-size model is enough).
3. `python tools/tr_apply.py WORKDIR` checks tags, links and citations, applies the translations and stores them in the translation memory. Then rebuild.

Pages it cannot align (reported as a warning) and new pages still need translating whole.

## Corrections from others

Issue templates for corrections and new companies are in `.github/ISSUE_TEMPLATE/`. Ask for an official source with every correction.

## Publishing

Commit and push to `main`; GitHub Pages publishes within a minute or two. CSS and JavaScript links carry a content hash (`?v=…`) that the build updates, so visitors never get a mix of old and new files.

**Tell search and answer engines.** Before deploying, run `python tools/indexnow.py --live`: it compares the new `sitemap.xml` with the one online and submits every new or changed page via IndexNow (Bing, which feeds ChatGPT search, Copilot and DuckDuckGo; Yandex; Seznam). Use `--dry-run` to only list the URLs.

**For AI search.** `robots.txt` welcomes AI crawlers by name, `llms.txt` lists the questions each page answers, and `llms-full.txt` holds the whole database. Editorial pages (`ARTICLE_FILES` in `tools/build.py`) carry schema.org `Article` markup with publication date and the cited sources; add new background or guide pages there. The publication date comes from `data/deep-dives.json` or the first "What's new" entry linking the page.

## Search, RSS, comparison and social images

- **Site search** (`search.html`, `assets/js/search.js`): `tools/build.py` writes `search-index.json` per language (all pages except `NOINDEX` ones, plus every company). It is regenerated on every build; nothing to maintain by hand. Search runs in the browser only.
- **RSS** (`feed.xml`, `<lang>/feed.xml`): generated from `data/updates.json`. Each entry gets a stable id `u-YYYY-MM-DD` (`-2`, `-3` … for more entries on the same day), used as the item link.
- **Compare companies** (`assets/js/alternatives.js`): reads the pre-rendered cards, so it needs no data changes. Strings: `alternatives.compare…` in `assets/js/i18n/<lang>.js`.
- **Social images** (`assets/img/og/<lang>/<page>.png`): run `python tools/og_images.py` after adding a page or changing a title in `i18n/seo.json`, then build. Pages without an image fall back to `assets/img/og-image.png`.
- **Time-sensitive text**: `cloud-exit-plan.html` says switching charges under the Data Act are limited "until 12 January 2027" and banned from that date — update the wording (all languages) after that date.
