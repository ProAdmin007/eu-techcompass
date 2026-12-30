#!/usr/bin/env python3
"""
EU Tech Compass — static build helper (development only; not needed on GitHub Pages).

What it does
  1. Injects the shared header (with the language switcher) and footer into every page.
  2. Pre-renders data/companies.json into alternatives.html and data/sources.json into sources.html,
     in every language, so the content is readable without JavaScript. JavaScript only adds filtering.
  3. Rewrites canonical / Open Graph / hreflang URLs, sitemap.xml and robots.txt from site.config.json.
  4. Validates: JSON structure, internal links and anchors, asset paths and citation ids (errors),
     and translation completeness (warnings).

Languages
  English pages live in the repository root. Each translation lives in its own folder (de/, fr/, ...)
  with the same file names. Interface strings: i18n/<lang>/ui.json; JavaScript strings:
  assets/js/i18n/<lang>.js. A language is built when its folder exists.
  The company database, watchlist and source summaries are maintained in English only and shown in
  English on every language version (marked lang="en", so browsers can offer to translate them).
  Missing translations never block a build: they fall back to English and are reported as warnings.

Usage
  python tools/build.py           # build and validate
  python tools/build.py --check   # validate only; fail if any generated file is out of date (used in CI)
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import posixpath
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = [
    # file, sitemap priority
    ("index.html", "1.0"),
    ("why-europe.html", "0.9"),
    ("cybersecurity.html", "0.9"),
    ("alternatives.html", "0.9"),
    ("procurement.html", "0.9"),
    ("sovereignty.html", "0.8"),
    ("sources.html", "0.6"),
    ("about.html", "0.5"),
    ("firewall-example.html", "0.8"),
    ("updates.html", "0.5"),
    ("netherlands-public-sector.html", "0.8"),
    ("cloud-sovereignty-framework.html", "0.8"),
    ("cloud-exit-plan.html", "0.8"),
    ("european-electronics-manufacturing.html", "0.8"),
    ("elastic-sovereignty.html", "0.8"),
    ("deep-dives.html", "0.7"),
    ("changes.html", "0.6"),
    ("open-data.html", "0.6"),
    ("search.html", "0.3"),
]
# Topic guides ("European alternatives to ..."): editorial text per language in guide-*.html, with a comparison
# table generated from data/companies.json. The list and the companies per guide are in data/guides.json.
GUIDES: list[dict] = json.loads((ROOT / "data/guides.json").read_text(encoding="utf-8"))["guides"]
GUIDE_FILES = [g["file"] for g in GUIDES]
PAGES += [(f, "0.8") for f in GUIDE_FILES]
# Deep dives: long background articles, shown as tiles on deep-dives.html (data/deep-dives.json, newest first).
DEEP_DIVES: list[dict] = json.loads((ROOT / "data/deep-dives.json").read_text(encoding="utf-8"))["deepDives"]
DEEP_DIVE_FILES = [d["file"] for d in DEEP_DIVES]
# Editorial pages that get schema.org Article markup (headline, dates, author, cited sources) for search and
# answer engines. Publication date: data/deep-dives.json, else the first "What's new" entry that links the page.
ARTICLE_FILES = set(GUIDE_FILES) | set(DEEP_DIVE_FILES) | {
    "why-europe.html", "cybersecurity.html", "procurement.html", "netherlands-public-sector.html",
    "cloud-sovereignty-framework.html", "cloud-exit-plan.html"}
PUBLISHED: dict[str, str] = {}
# Database log (changes.html, api/v1/changes.json): data/changes.json, newest first.
CHANGES: list[dict] = json.loads((ROOT / "data/changes.json").read_text(encoding="utf-8"))["changes"]
API_DIR = "api/v1/"
GENERATED: set[str] = set()  # files the build writes after the link check (API), valid link targets
SOURCE_BY_ID: dict[str, dict] = {}
# The main navigation is the "nav" map in i18n/en/ui.json; pages not in it are linked from content and footer.
EXTRA_PAGES = ["404.html"]
NOINDEX = {"search.html"}  # in every language, but not in the sitemap or the search index (meta robots noindex)  # English only: GitHub Pages serves the root 404.html for every missing URL.

# "Last updated" dates. A page's date changes only when the content of its <main> changes (not when a
# CSS/JS version or the header/footer changes). data/page-dates.json stores a short hash and the date per page;
# the build updates it. data/updates.json feeds the "What's new" page (updates.html).
DATES_FILE = "data/page-dates.json"
UPDATES_FILE = "data/updates.json"
MONTHS = {
    "en": "January February March April May June July August September October November December",
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre",
    "pl": "stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października listopada grudnia",
    "nl": "januari februari maart april mei juni juli augustus september oktober november december",
}


def content_hash(text: str) -> str:
    """Fingerprint of the page content: <main> without ads, cache-busting versions and whitespace differences."""
    m = re.search(r"<main\b.*?</main>", text, flags=re.S)
    body = m.group(0) if m else text
    body = re.sub(r"<!-- BEGIN:ads -->.*?<!-- END:ads -->\n?", "", body, flags=re.S)
    body = body.replace('<div class="ad-wrap">', "").replace("</div><!-- /ad-wrap -->", "")
    body = re.sub(r"\?v=[0-9a-f]+", "", body)
    body = re.sub(r"\s+", " ", body).strip()
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def format_date(iso: str, lang: str) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    month = MONTHS.get(lang, MONTHS["en"]).split()[m - 1]
    if lang == "de":
        return f"{d}. {month} {y}"
    if lang == "es":
        return f"{d} de {month} de {y}"
    return f"{d} {month} {y}"

# Code, native name, HTML lang / hreflang, Open Graph locale. English must stay first (the default).
LANGUAGES = [
    ("en", "English", "en", "en_GB"),
    ("de", "Deutsch", "de", "de_DE"),
    ("fr", "Français", "fr", "fr_FR"),
    ("es", "Español", "es", "es_ES"),
    ("it", "Italiano", "it", "it_IT"),
    ("pl", "Polski", "pl", "pl_PL"),
    ("nl", "Nederlands", "nl", "nl_NL"),
]
DEFAULT_LANG = "en"

CATEGORIES = [
    "Cybersecurity", "Network Security", "Networking Hardware", "OT Security", "OT, RTU & SCADA", "SIEM", "Endpoint Security", "Identity", "PAM",
    "Encryption", "Cloud", "Hosting", "Collaboration", "Email", "Operating Systems", "Infrastructure",
    "Monitoring", "Backup", "Open Source",
]
CLASSIFICATIONS = ["eu-hq", "european-hq", "european-subsidiary", "european-open-source", "mixed"]
# Three separate checks per company (methodology/01): legal seat, control and hosting, each with a result, the
# basis, a dated source and the type of that source. Optional while the database is being filled in.
CHECK_KEYS = ("seat", "control", "hosting")
CHECK_RESULTS = ("Yes", "Partly", "No", "Unknown", "Customer")
SOURCE_TYPES = ("register", "annual-report", "filing", "regulator", "company", "press", "third-party")
# Procurement fields per company (optional): certifications, data processing agreement, standard contractual
# clauses, public sub-processor list and exit terms, each with a source and one checked date.
PROC_KEYS = ("dpa", "sccs", "subprocessors", "exit")
PROC_RESULTS = {"dpa": ("Yes", "No", "Unknown", "N/A"), "sccs": ("Yes", "Not needed", "No", "Unknown", "N/A"),
                "subprocessors": ("Yes", "On request", "No", "Unknown", "N/A"), "exit": ("Yes", "Partly", "No", "Unknown", "N/A")}
TRISTATE = {"openSource": {"Yes", "No", "Partly"}, "onPremises": {"Yes", "No", "Optional"}, "cloud": {"Yes", "No", "Optional"}}
COMPANY_KEYS = [
    "id", "name", "country", "countryCode", "headquarters", "parentCompany", "ownership", "classification",
    "classificationNote", "categories", "description", "products", "deployment", "openSource", "onPremises",
    "cloud", "website", "evaluating", "sources", "lastVerified",
]

LOGO = (
    '<svg viewBox="0 0 40 40" width="34" height="34" aria-hidden="true" focusable="false">'
    '<rect width="40" height="40" rx="9" fill="#003399"/>'
    + "".join(
        f'<circle cx="{20 + 12.5 * math.cos(i * 3.14159265 / 6):.2f}" '
        f'cy="{20 + 12.5 * math.sin(i * 3.14159265 / 6):.2f}" r="1.9" fill="#FFCC00"/>'
        for i in range(12)
    )
    + '<path d="M20 12.5l6 2.4v4.6c0 4-2.6 6.9-6 8-3.4-1.1-6-4-6-8v-4.6z" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/>'
    "</svg>"
)
SEARCH_ICON = ('<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">'
               '<circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2"/>'
               '<path d="M15.5 15.5 21 21" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>')
GLOBE = (
    '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false" class="lang-icon"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.6"/>'
    '<path d="M3 12h18M12 3c2.6 2.6 3.8 5.6 3.8 9s-1.2 6.4-3.8 9c-2.6-2.6-3.8-5.6-3.8-9S9.4 5.6 12 3z" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>'
)

# One Content Security Policy for every page: only resources from this website.
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'")

# Simple Analytics (EU, cookieless): https://docs.simpleanalytics.com
SA_SCRIPT = "https://scripts.simpleanalyticscdn.com/latest.js"
SA_HOSTS = "https://scripts.simpleanalyticscdn.com https://queue.simpleanalyticscdn.com"
# Footer badge (https://www.simpleanalytics.com/badges.md), self-hosted as inline SVG: no request to a third
# party. Keep the link and its UTM codes intact: Simple Analytics uses them to detect the badge. Only the colours
# are changed, to match the navy footer (the same in light and dark mode); the artwork is unchanged.
SA_BADGE_SVG = (
    '<svg width="168" height="40" viewBox="0 0 210 50" role="img">'
    '<title>Simple Analytics: 100% privacy friendly</title>'
    '<rect x=".5" y=".5" width="209" height="49" rx="8" fill="none" stroke="#3a4a78" stroke-width="1"/>'
    '<path fill="#ffcc00" d="M11 27h5v14h-5zm12-9h5v23h-5zm12-8h5v31h-5z"/>'
    '<path fill="#c3cbe0" transform="scale(.1)" d="M529 186v-75h-2l-14 28h-13l19-37h23v84zm60 1c-22-1-32-11-32-33-1-25-1-55 32-54 34 1 33 28 32 54 0 22-10 32-32 33m0-11c13-1 19-8 19-22 1-16 5-42-19-43-23 0-20 28-19 43 0 14 6 21 19 22m77 11c-21-1-31-11-32-33 0-25-1-55 32-54 34 1 33 28 32 54 0 22-10 32-32 33m0-11c13-1 20-8 20-22 0-16 4-42-20-43-23 0-19 28-19 43 0 14 6 21 19 22m56 11-8-6 66-81 8 6zm52 0c-26-2-26-38 0-38 25 0 26 36 0 38m0-8c13-3 12-21 0-21-13 0-13 18 0 21m-46-41c-27-2-26-37 0-38 25 0 26 36 0 38m0-8c12-1 13-21 0-21s-13 19 0 21m108 56v-84c7 0 32-3 44 1 20 8 22 38 3 47-10 5-24 3-34 3v33zm13-44c4 0 18 1 25-1 11-4 12-21 2-26-7-3-22-2-27-2zm59 44v-84c7 0 34-3 46 1 21 7 21 33 3 42v2c17 2 10 30 10 39h-13c0-39 6-33-33-33v33zm13-45c4 0 20 1 27-1 12-4 12-22 1-26-8-2-24-1-28-1zm63 45v-84h13v84zm48 0-24-84h14l20 76h2l20-76h14l-24 84zm45 0 24-84h23l24 84h-14l-5-20h-33l-6 20zm22-32h27l-13-44h-2zm90 33c-20-1-33-13-33-34-1-22-2-48 26-52 7-2 14-1 21 1 12 5 18 17 18 30h-13c0-23-31-29-38-8-3 9-1 23-1 30 0 28 39 30 39 0h13c0 22-11 32-32 33m66-1c0-51 5-22-29-84h14l20 38h2l20-38h15c-34 62-29 33-29 84zm81 0v-84h52v11h-39v25h36v11h-35v37zm65 0v-84c7 0 33-3 46 1 21 7 20 33 3 42v2c17 2 10 30 10 39h-13c0-39 6-33-33-33v33zm13-45c4 0 20 1 27-1 11-4 11-22 0-26-7-2-24-1-27-1zm63 45v-84h13v84zm30 0v-84h53v11h-40v25h37v11h-37v25h41v12zm67 0v-84h25l23 75h2v-75h13v84h-25l-23-76h-2v76zm77 0v-12h11v-61h-11v-11c32 0 68-7 69 34 1 55-19 50-69 50m25-12c31 0 31-9 30-39 0-21-13-21-30-21zm58 12v-84h13v72h41v12zm73 0c0-51 5-22-29-84h14l21 38h1l21-38h14c-34 62-29 33-29 84zM551 398c-33-1-51-16-51-50h20c0 7 0 15 5 21 13 18 54 16 55-10 1-33-93-12-76-72 11-37 75-36 90-3 3 8 3 16 3 25h-20c0-6 0-12-2-18-9-20-55-18-51 9 3 24 59 15 73 43 3 7 4 14 3 21-3 25-27 34-49 34m72-2v-94h19v94zm9-107c-18-1-17-26 0-26 18 0 19 25 0 26m39 107v-94h20v11h3c12-19 40-16 50 3h4c10-18 38-22 52-4s6 80 6 84h-19v-61c-1-11-8-18-18-18-14 0-20 11-20 23v56h-20v-61c0-11-7-18-18-18-13 0-20 11-20 23v56zm163 38V302h20v14h3c7-12 18-17 31-17 54 1 60 88 10 99-16 3-31-2-41-15h-3v51zm49-53c42-3 38-65 0-64-38 0-41 61 0 64m73 15V263h20v133zm92 2c-21-1-39-10-45-30-21-67 66-95 86-40 3 8 3 17 3 26h-72c4 31 39 38 54 11l16 8c-10 17-23 25-42 26Zm-27-59h52c-6-31-46-30-52 0m131 57 38-133h36l38 133h-21l-9-32h-52l-9 32zm35-51h42l-20-70h-3zm95 51v-94h20v14h3c6-11 17-15 29-16 50 0 37 67 37 96h-20v-55c0-14-8-24-22-24-38 0-27 59-27 79zm146 2c-41-1-45-46-18-55 16-5 32-3 48-3 0-5 0-9-2-14-7-17-35-13-41 7l-18-6c3-8 6-15 13-20 16-12 45-11 59 4 15 17 1 65 11 68 3 1 7 0 10 0v17c-10 0-30 3-30-14h-2c-8 12-16 15-30 16m3-16c17-1 27-10 27-27-7 0-28-2-38 2-16 8-5 24 11 25m78 14V263h20v133zm60 38v-17h52c10 0 5-22 5-35h-3c-7 11-16 15-29 16-50 0-37-68-37-96h19v55c0 14 9 24 23 24 38-1 27-59 27-79h20v113c0 11-8 19-19 19zm141-38c-11-1-19-7-19-19v-58h-26v-17h26v-31h20v31h28v17h-28v55c0 10 22 5 25 5v17zm52 0v-94h19v94zm10-107c-19-1-17-27 0-26 18 1 18 25 0 26m82 109c-20-1-39-9-46-30-22-68 74-98 92-32l-19 4c-9-37-57-27-56 10 2 36 48 44 56 8l19 5c-8 24-20 34-46 35m107 0c-23-1-38-8-44-32l18-4c2 4 3 9 6 12 8 10 40 14 40-4-1-22-68-6-59-49 6-28 51-27 67-9 5 5 5 7 8 14l-19 5c-6-23-41-19-37-2 4 19 60 4 59 40 0 9-3 16-10 22-9 6-19 7-29 7"/>'
    '</svg>'
)


def csp_for(config: dict) -> str:
    """The strict policy above, widened only as far as the enabled third parties need.
    Google AdSense (and its consent message) loads scripts, frames and images from many Google
    domains, including country domains, which a host allowlist cannot cover. With ads on, the
    policy therefore allows HTTPS sources but still blocks inline scripts and plugins."""
    ads = (config.get("ads") or {}).get("enabled")
    sa = config.get("simpleAnalytics")
    if ads:
        return ("default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-eval' https:; connect-src 'self' https:; frame-src https:; "
                "base-uri 'self'; form-action 'self'; object-src 'none'")
    if sa:
        return (f"default-src 'self'; img-src 'self' data: https://queue.simpleanalyticscdn.com; style-src 'self'; "
                f"script-src 'self' {SA_HOSTS}; connect-src 'self' {SA_HOSTS}; "
                "base-uri 'self'; form-action 'self'; object-src 'none'")
    return CSP

errors: list[str] = []
warnings: list[str] = []  # reported, but never block a build


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def fmt(template: str, **values) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), template)


def page_path(lang: str, file: str) -> str:
    """Repository-relative path of a page in a language."""
    return file if lang == DEFAULT_LANG else f"{lang}/{file}"


# --------------------------------------------------------------------------- strings
def load_json(rel: str, required: bool = True):
    p = ROOT / rel
    if not p.exists():
        if required:
            errors.append(f"{rel}: file missing")
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        errors.append(f"{rel}: invalid JSON ({e})")
        return None


def check_same_keys(ref, other, where: str, path: str = "") -> None:
    """Every key of the English strings must exist in a translation (and vice versa)."""
    if isinstance(ref, dict):
        if not isinstance(other, dict):
            errors.append(f"{where}: '{path}' should be an object")
            return
        for k in ref:
            if k not in other:
                warnings.append(f"{where}: missing '{path}{k}' (English used)")
            else:
                check_same_keys(ref[k], other[k], where, f"{path}{k}.")
        for k in other:
            if k not in ref:
                warnings.append(f"{where}: unknown key '{path}{k}' (ignored)")
    elif isinstance(ref, str) and not isinstance(other, str):
        errors.append(f"{where}: '{path.rstrip('.')}' should be a string")
    elif isinstance(ref, str):
        if set(re.findall(r"\{\w+\}", ref)) != set(re.findall(r"\{\w+\}", other)):
            errors.append(f"{where}: placeholders differ in '{path.rstrip('.')}'")


def merge(ref, other):
    """English strings, overridden by every translated string that exists."""
    if isinstance(ref, dict):
        other = other if isinstance(other, dict) else {}
        return {k: merge(v, other.get(k)) for k, v in ref.items()}
    return other if isinstance(other, str) and isinstance(ref, str) else ref


def load_ui(lang: str, ref: dict | None) -> dict:
    if ref is None:
        return load_json(f"i18n/{lang}/ui.json") or {}
    data = load_json(f"i18n/{lang}/ui.json", required=False)
    if data is None:
        warnings.append(f"i18n/{lang}/ui.json: missing (English interface strings used)")
        return ref
    check_same_keys(ref, data, f"i18n/{lang}/ui.json")
    return merge(ref, data)


# --------------------------------------------------------------------------- partials
def exists(lang: str, file: str) -> bool:
    return (ROOT / page_path(lang, file)).exists()


def lang_switch(file: str, lang: str, prefix: str, langs: list[tuple]) -> str:
    items = []
    for code, name, hl, _ in langs:
        if file == "404.html":
            href = "index.html" if code == DEFAULT_LANG else f"{code}/index.html"
        else:
            # A page that is not translated (yet) links to the English version.
            href = prefix + page_path(code if exists(code, file) else DEFAULT_LANG, file)
        cur = ' aria-current="true"' if code == lang else ""
        items.append(
            f'<li><a href="{href}" hreflang="{hl}" lang="{hl}" data-lang="{code}"{cur}>'
            f'<span class="lang-code" aria-hidden="true">{code.upper()}</span><span class="lang-name">{esc(name)}</span></a></li>'
        )
    return "".join(items)


def header(file: str, lang: str, prefix: str, ui: dict, langs: list[tuple]) -> str:
    items = []
    for f in ui["nav"]:
        cur = ' aria-current="page"' if f == file or (f == "deep-dives.html" and file in DEEP_DIVE_FILES) else ""
        items.append(f'<li><a href="{f}"{cur}>{esc(ui["nav"][f])}</a></li>')
    switch = ""
    if len(langs) > 1:
        switch = f"""<div class="lang-bar">
  <div class="container">
    <nav class="lang-switch" aria-label="{esc(ui['languageSwitchLabel'])}">{GLOBE}<ul>{lang_switch(file, lang, prefix, langs)}</ul></nav>
  </div>
</div>
"""
    return f"""<a class="skip-link" href="#main">{esc(ui['skipLink'])}</a>
{switch}<header class="site-header">
  <div class="container header-inner">
    <a class="brand" href="index.html">{LOGO}<span>EU Tech Compass<small>{esc(ui['tagline'])}</small></span></a>
    <a class="header-search" href="search.html" aria-label="{esc(ui['search']['open'])}">{SEARCH_ICON}</a>
    <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav"><span class="nav-toggle-icon" aria-hidden="true"></span>{esc(ui['menu'])}</button>
    <nav id="site-nav" class="site-nav" aria-label="{esc(ui['mainNavLabel'])}">
      <ul>
        {chr(10).join('        ' + i for i in items).strip()}
      </ul>
    </nav>
  </div>
</header>"""


def page_meta(ui: dict, lang: str, updated: str) -> str:
    """Small strip above the footer: when this page was last updated, and a link to the list of changes."""
    t = ui["footer"]
    return (f'<div class="page-meta"><div class="container"><p>{esc(t["lastUpdated"])} '
            f'<time datetime="{updated}">{esc(format_date(updated, lang))}</time>'
            f'<span aria-hidden="true"> · </span><a href="updates.html">{esc(t["whatsNew"])}</a></p></div></div>\n')


def footer(ui: dict, kofi: str = "", ads: bool = False, sa_domain: str = "") -> str:
    t = ui["footer"]
    note = f"\n      <p>{esc(t['translationNote'])}</p>" if t.get("translationNote") else ""
    # Re-opens Google's consent message (assets/js/ads.js); only useful when ads are on.
    consent = (f'\n          <li><button type="button" class="link-button consent-settings">{esc(t["cookieSettings"])}</button></li>'
               if ads else "")
    support = (f'\n    <p class="footer-support"><a class="kofi-link" href="https://ko-fi.com/{esc(kofi)}">'
               f'<span aria-hidden="true">☕</span> {esc(t["kofi"])}</a></p>') if kofi else ""
    if sa_domain:
        support += (f'\n    <p class="footer-badge"><a href="https://www.simpleanalytics.com?utm_source={esc(sa_domain)}&amp;utm_content=badge" '
                    f'referrerpolicy="origin" target="_blank">'
                    f'{SA_BADGE_SVG}</a></p>')
    return f"""<footer class="site-footer">
  <div class="container">
    <div class="footer-grid">
      <div>
        <p class="footer-brand">{LOGO}EU Tech Compass</p>
        <p>{esc(t['intro'])}</p>
        <p>{esc(t['notAffiliated'])}</p>
      </div>
      <div>
        <h2>{esc(t['explore'])}</h2>
        <ul>
          <li><a href="why-europe.html">{esc(t['whyEurope'])}</a></li>
          <li><a href="cybersecurity.html">{esc(t['cybersecurity'])}</a></li>
          <li><a href="cybersecurity.html#critical-infrastructure">{esc(t['ot'])}</a></li>
          <li><a href="alternatives.html">{esc(t['alternatives'])}</a></li>
          <li><a href="cloud-sovereignty-framework.html">{esc(t['sealFramework'])}</a></li>
          <li><a href="netherlands-public-sector.html">{esc(t['nlPublic'])}</a></li>
          <li><a href="deep-dives.html">{esc(t['deepDives'])}</a></li>
          <li><a href="european-electronics-manufacturing.html">{esc(t['hardware'])}</a></li>
          <li><a href="elastic-sovereignty.html">{esc(t['elastic'])}</a></li>
        </ul>
      </div>
      <div>
        <h2>{esc(t['tools'])}</h2>
        <ul>
          <li><a href="procurement.html#checklist">{esc(t['checklist'])}</a></li>
          <li><a href="sovereignty.html">{esc(t['assessment'])}</a></li>
          <li><a href="cloud-exit-plan.html">{esc(t['exitPlan'])}</a></li>
          <li><a href="firewall-example.html">{esc(t['example'])}</a></li>
          <li><a href="why-europe.html#myths">{esc(t['myths'])}</a></li>
          <li><a href="procurement.html#regulation">{esc(t['regulation'])}</a></li>
        </ul>
      </div>
      <div>
        <h2>{esc(t['website'])}</h2>
        <ul>
          <li><a href="about.html">{esc(t['about'])}</a></li>
          <li><a href="sources.html">{esc(t['sources'])}</a></li>
          <li><a href="updates.html">{esc(t['whatsNew'])}</a></li>
          <li><a href="changes.html">{esc(t['changes'])}</a></li>
          <li><a href="open-data.html">{esc(t['openData'])}</a></li>
          <li><a href="feed.xml" type="application/rss+xml">{esc(t['rss'])}</a></li>
          <li><a href="about.html#corrections">{esc(t['corrections'])}</a></li>
          <li><a href="about.html#privacy">{esc(t['privacy'])}</a></li>{consent}
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <p>{esc(t['licence'])}</p>
      <p>{esc(t['disclaimer'])}</p>{note}
    </div>{support}
  </div>
</footer>"""


def replace_block(text: str, name: str, content: str, file: str) -> str:
    pattern = re.compile(rf"(<!-- BEGIN:{name} -->)(.*?)(<!-- END:{name} -->)", re.S)
    if not pattern.search(text):
        errors.append(f"{file}: missing <!-- BEGIN:{name} --> marker")
        return text
    return pattern.sub(lambda m: m.group(1) + "\n" + content + "\n" + m.group(3), text, count=1)


# --------------------------------------------------------------------------- data validation
def validate_companies(data) -> list[dict]:
    if not data:
        return []
    companies = data.get("companies", [])
    seen = set()
    for c in companies:
        cid = c.get("id", "?")
        for k in COMPANY_KEYS:
            if k not in c:
                errors.append(f"companies.json: '{cid}' missing key '{k}'")
        if cid in seen:
            errors.append(f"companies.json: duplicate id '{cid}'")
        seen.add(cid)
        if c.get("classification") not in CLASSIFICATIONS:
            errors.append(f"companies.json: '{cid}' unknown classification '{c.get('classification')}'")
        for cat in c.get("categories", []):
            if cat not in CATEGORIES:
                errors.append(f"companies.json: '{cid}' unknown category '{cat}'")
        for k, allowed in TRISTATE.items():
            if c.get(k) not in allowed:
                errors.append(f"companies.json: '{cid}' invalid {k} '{c.get(k)}'")
        if not str(c.get("website", "")).startswith("https://"):
            errors.append(f"companies.json: '{cid}' website must use https://")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(c.get("lastVerified", ""))):
            errors.append(f"companies.json: '{cid}' lastVerified must be YYYY-MM-DD")
        if "checks" in c:
            for k in CHECK_KEYS:
                ck = c["checks"].get(k)
                if not isinstance(ck, dict):
                    errors.append(f"companies.json: '{cid}' checks.{k} missing")
                    continue
                if ck.get("result") not in CHECK_RESULTS:
                    errors.append(f"companies.json: '{cid}' checks.{k}.result must be one of {CHECK_RESULTS}")
                if not ck.get("basis"):
                    errors.append(f"companies.json: '{cid}' checks.{k}.basis is empty")
                if ck.get("result") not in ("Unknown", "Customer") or ck.get("source"):
                    if not str(ck.get("source", "")).startswith("https://"):
                        errors.append(f"companies.json: '{cid}' checks.{k}.source must be an https:// URL")
                    if ck.get("sourceType") not in SOURCE_TYPES:
                        errors.append(f"companies.json: '{cid}' checks.{k}.sourceType must be one of {SOURCE_TYPES}")
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(ck.get("checked", ""))):
                    errors.append(f"companies.json: '{cid}' checks.{k}.checked must be YYYY-MM-DD")
            for k in set(c["checks"]) - set(CHECK_KEYS):
                errors.append(f"companies.json: '{cid}' unknown check '{k}'")
        if "procurement" in c:
            pr = c["procurement"]
            for cert in pr.get("certifications", []):
                if not cert.get("name") or not str(cert.get("source", "")).startswith("https://") or cert.get("sourceType") not in SOURCE_TYPES:
                    errors.append(f"companies.json: '{cid}' procurement certification needs name, https:// source and sourceType")
            for k in PROC_KEYS:
                f = pr.get(k)
                if not isinstance(f, dict) or f.get("result") not in PROC_RESULTS[k]:
                    errors.append(f"companies.json: '{cid}' procurement.{k}.result must be one of {PROC_RESULTS[k]}")
                elif f.get("source") and not str(f["source"]).startswith("https://"):
                    errors.append(f"companies.json: '{cid}' procurement.{k}.source must be an https:// URL")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(pr.get("checked", ""))):
                errors.append(f"companies.json: '{cid}' procurement.checked must be YYYY-MM-DD")
    return sorted(companies, key=lambda c: c.get("name", "").lower())


def validate_sources(data) -> list[dict]:
    if not data:
        return []
    sources = data.get("sources", [])
    seen = set()
    for s in sources:
        sid = s.get("id", "?")
        for k in ("id", "title", "organisation", "url", "accessed", "topics"):
            if k not in s:
                errors.append(f"sources.json: '{sid}' missing key '{k}'")
        if sid in seen:
            errors.append(f"sources.json: duplicate id '{sid}'")
        seen.add(sid)
        if not str(s.get("url", "")).startswith("https://"):
            errors.append(f"sources.json: '{sid}' url must use https://")
        if s.get("archive") and not (ROOT / s["archive"]).is_file():
            errors.append(f"sources.json: '{sid}' archive file not found: {s['archive']}")
    return sources


def check_vocabulary(ui: dict, companies, watchlist, sources) -> None:
    """Every value used in the data must have a label in the English interface strings."""
    for c in companies:
        if c.get("country") not in ui["countries"]:
            errors.append(f"i18n/en/ui.json: no label for country '{c.get('country')}'")
        for d in c.get("deployment", []):
            if d not in ui["deployment"]:
                errors.append(f"i18n/en/ui.json: no label for deployment '{d}'")
    for w in watchlist:
        for k in ("origin", "newOwnerCountry"):
            if w.get(k) not in ui["countries"]:
                errors.append(f"i18n/en/ui.json: no label for country '{w.get(k)}'")
    for s in sources:
        if (s.get("type") or "Other") not in ui["sources"]["types"]:
            errors.append(f"i18n/en/ui.json: no label for source type '{s.get('type')}'")
        for t in s.get("topics", []):
            if t not in ui["sources"]["topicNames"]:
                errors.append(f"i18n/en/ui.json: no label for topic '{t}'")


# --------------------------------------------------------------------------- renderers
_CHECKS_ANCHOR: dict[str, bool] = {}


def checks_href(lang: str) -> str:
    """Link to the explanation of the three checks; falls back to English while a translation lacks the section."""
    if lang not in _CHECKS_ANCHOR:
        f = ROOT / page_path(lang, "alternatives.html")
        _CHECKS_ANCHOR[lang] = f.exists() and 'id="checks"' in f.read_text(encoding="utf-8")
    return "alternatives.html#checks" if _CHECKS_ANCHOR[lang] else "../alternatives.html#checks"


def render_checks(c: dict, ui: dict, lang: str) -> tuple[str, str]:
    """The three checks: a compact row on the card and the details (basis, typed and dated source) in the fold-out."""
    C = ui["checks"]
    en = ' lang="en"' if lang != DEFAULT_LANG else ""
    checks = c.get("checks")
    if not checks:
        return (f'<p class="ck-none"><strong>{esc(C["title"])}:</strong> {esc(C["notChecked"])}</p>', "")
    icon = {"Yes": "✓", "Partly": "◐", "No": "✕", "Unknown": "?", "Customer": "⌂"}
    row, details = [], []
    for k in CHECK_KEYS:
        ck = checks[k]
        r = ck["result"]
        row.append(f'<li class="ck ck-{r.lower()}"><span class="ck-name">{esc(C[k])}</span> '
                   f'<span class="ck-result"><span aria-hidden="true">{icon[r]}</span> {esc(C["results"][r])}</span></li>')
        src = ""
        if ck.get("source"):
            label = re.sub(r"^https?://(www\.)?", "", ck["source"])[:60]
            src = (f' <a href="{esc(ck["source"])}" rel="noopener noreferrer">{esc(label)}</a>'
                   f' ({esc(C["sourceTypes"][ck["sourceType"]])}, {esc(fmt(C["checkedOn"], date=ck["checked"]))})')
        details.append(f'<li><strong>{esc(C[k])}: {esc(C["results"][r])}.</strong> <span{en}>{esc(ck["basis"])}</span>{src}</li>')
    head = (f'<div class="ck-box"><p class="ck-title"><strong>{esc(C["title"])}</strong> '
            f'<a href="{checks_href(lang)}">{esc(C["how"])}</a></p>'
            f'<ul class="ck-list">{"".join(row)}</ul></div>')
    fold = f'<p><strong>{esc(C["title"])}</strong></p><ul class="ck-details">{"".join(details)}</ul>'
    return head, fold


def render_procurement(c: dict, ui: dict, lang: str) -> tuple[str, str]:
    """Procurement fields: certification names on the card, the details with sources in the fold-out."""
    pr = c.get("procurement")
    if not pr:
        return "", ""
    P = ui["procurement"]
    en = ' lang="en"' if lang != DEFAULT_LANG else ""

    def link(u: str | None) -> str:
        if not u:
            return ""
        label = re.sub(r"^https?://(www\.)?", "", u)[:60]
        return f' <a href="{esc(u)}" rel="noopener noreferrer">{esc(label)}</a>'

    certs = pr.get("certifications", [])
    row = ""
    if certs:
        names = ", ".join(dict.fromkeys(x["name"] for x in certs))
        row = f'<p class="cert-row"><strong>{esc(P["certifications"])}:</strong> {esc(names)}</p>'
    items = []
    if certs:
        lis = ""
        for x in certs:
            scope = f' <span{en}>({esc(x["scope"])})</span>' if x.get("scope") else ""
            lis += f'<li>{esc(x["name"])}{scope}{link(x["source"])} ({esc(ui["checks"]["sourceTypes"][x["sourceType"]])})</li>'
        items.append(f'<li><strong>{esc(P["certifications"])}:</strong><ul>{lis}</ul></li>')
    else:
        items.append(f'<li><strong>{esc(P["certifications"])}:</strong> {esc(P["noCerts"])}</li>')
    for k in PROC_KEYS:
        f = pr[k]
        extra = f.get("basis") or f.get("note") or ""
        items.append(f'<li><strong>{esc(P[k])}:</strong> {esc(P["results"][f["result"]])}.'
                     f'{f" <span{en}>{esc(extra)}</span>" if extra else ""}{link(f.get("source"))}</li>')
    f = ROOT / page_path(lang, "alternatives.html")
    href = "alternatives.html#procurement" if lang == DEFAULT_LANG or (f.exists() and 'id="procurement"' in f.read_text(encoding="utf-8")) else "../alternatives.html#procurement"
    fold = (f'<p><strong>{esc(P["title"])}</strong> ({esc(fmt(ui["checks"]["checkedOn"], date=pr["checked"]))}, '
            f'<a href="{href}">{esc(P["how"])}</a>)</p><ul class="ck-details">{"".join(items)}</ul>')
    return row, fold


def render_company(c: dict, ui: dict, lang: str) -> str:
    T = ui["companies"]
    en = ' lang="en"' if lang != DEFAULT_LANG else ""  # data text is English on every language version
    cats = c.get("categories", [])
    country = ui["countries"].get(c.get("country", ""), c.get("country", ""))
    # Search matches the translated text and the English original, so both work in every language.
    parts = [c.get("name", ""), country, c.get("country", ""), c.get("headquarters", ""), c.get("description", ""),
             c.get("parentCompany", ""), " ".join(ui["categories"].get(x, x) for x in cats), " ".join(cats),
             " ".join(c.get("products", [])), " ".join(c.get("evaluating", []))]
    search = " ".join(dict.fromkeys(" ".join(parts).lower().split()))
    cls = c.get("classification", "mixed")
    products = ", ".join(c.get("products", []))
    srcs = "".join(
        f'<li><a href="{esc(u)}" rel="noopener noreferrer">{esc(re.sub(r"^https?://(www\.)?", "", u)[:70])}</a></li>'
        for u in c.get("sources", [])
    )
    evaluating = "".join(f"<li>{esc(e)}</li>" for e in c.get("evaluating", []))
    V = ui["values"]
    checks_row, checks_fold = render_checks(c, ui, lang)
    proc_row, proc_fold = render_procurement(c, ui, lang)
    return f"""<article class="card company" id="c-{esc(c['id'])}" data-categories="{esc('|'.join(cats))}" data-country="{esc(c.get('country', ''))}" data-class="{esc(cls)}" data-opensource="{esc(c.get('openSource'))}" data-onprem="{esc(c.get('onPremises'))}" data-search="{esc(search)}">
  <div class="company-head">
    <div>
      <h3>{esc(c['name'])}</h3>
      <p class="hq"{en}>{esc(c.get('headquarters', ''))}</p>
    </div>
    <span class="class-badge class-{esc(cls)}" title="{esc(c.get('classificationNote', ''))}"{en}>{esc(ui['classifications'][cls])}</span>
  </div>
  <ul class="tags" aria-label="{esc(T['categoriesLabel'])}">{''.join(f'<li>{esc(ui["categories"][x])}</li>' for x in cats)}</ul>
  <p class="desc"{en}>{esc(c.get('description', ''))}</p>
  <dl class="facts">
    <dt>{esc(T['country'])}</dt><dd>{esc(country)}</dd>
    <dt>{esc(T['parent'])}</dt><dd{en}>{esc(c.get('parentCompany', ''))}</dd>
    <dt>{esc(T['products'])}</dt><dd>{esc(products)}</dd>
    <dt>{esc(T['deployment'])}</dt><dd>{esc(', '.join(ui['deployment'].get(d, d) for d in c.get('deployment', [])))}</dd>
    <dt>{esc(T['openSource'])}</dt><dd>{esc(V[c.get('openSource')])}</dd>
    <dt>{esc(T['onPremises'])}</dt><dd>{esc(V[c.get('onPremises')])}</dd>
    <dt>{esc(T['cloud'])}</dt><dd>{esc(V[c.get('cloud')])}</dd>
  </dl>
  {checks_row}
  {proc_row}
  <details>
    <summary>{esc(T['detailsSummary'])}</summary>
    <p><strong>{esc(T['ownership'])}</strong> <span{en}>{esc(c.get('ownership', ''))}</span></p>
    <p><strong>{esc(T['classification'])}</strong> <span{en}>{esc(c.get('classificationNote', ''))}</span></p>
    {checks_fold}
    {proc_fold}
    <p><strong>{esc(T['evaluating'])}</strong></p>
    <ul{en}>{evaluating}</ul>
    <p><strong>{esc(T['verifiedAgainst'])}</strong></p>
    <ul>{srcs}</ul>
  </details>
  <div class="company-foot">
    <span>{esc(T['lastVerified'])} <time datetime="{esc(c.get('lastVerified'))}">{esc(c.get('lastVerified'))}</time></span>
    <a href="{esc(c.get('website'))}" rel="noopener noreferrer" aria-label="{esc(fmt(T['websiteOf'], name=c['name']))}">{esc(T['website'])} ↗</a>
  </div>
</article>"""


def render_filters(companies: list[dict], ui: dict) -> str:
    F = ui["filters"]
    countries = sorted({c.get("country", "") for c in companies if c.get("country")}, key=lambda x: ui["countries"][x].casefold())
    used = {cat for c in companies for cat in c.get("categories", [])}
    chips = [f'<button type="button" class="chip" data-category="All" aria-pressed="true">{esc(F["all"])}</button>']
    for cat in CATEGORIES:
        if cat in used:
            chips.append(f'<button type="button" class="chip" data-category="{esc(cat)}" aria-pressed="false">{esc(ui["categories"][cat])}</button>')
    country_opts = "".join(f'<option value="{esc(x)}">{esc(ui["countries"][x])}</option>' for x in countries)
    class_opts = "".join(f'<option value="{k}">{esc(ui["classifications"][k])}</option>' for k in CLASSIFICATIONS)
    return f"""<form id="filter-form" class="filters" role="search" aria-label="{esc(F['formLabel'])}" data-js-only hidden>
  <div class="field">
    <label for="f-search">{esc(F['search'])}</label>
    <input id="f-search" type="search" placeholder="{esc(F['searchPlaceholder'])}" autocomplete="off">
  </div>
  <div class="field">
    <label for="f-country">{esc(F['country'])}</label>
    <select id="f-country"><option value="">{esc(F['allCountries'])}</option>{country_opts}</select>
  </div>
  <div class="field">
    <label for="f-class">{esc(F['classification'])}</label>
    <select id="f-class"><option value="">{esc(F['allClassifications'])}</option>{class_opts}</select>
  </div>
  <div class="field">
    <span class="field-label">{esc(F['reset'])}</span>
    <button type="button" id="f-reset" class="btn btn-ghost btn-sm">{esc(F['clearAll'])}</button>
  </div>
  <div class="filter-toggles">
    <label class="checkbox"><input type="checkbox" id="f-opensource"> {esc(F['openSource'])}</label>
    <label class="checkbox"><input type="checkbox" id="f-onprem"> {esc(F['onPrem'])}</label>
  </div>
</form>
<div class="chip-row" role="group" aria-label="{esc(F['categoryGroupLabel'])}" data-js-only hidden>
  {''.join(chips)}
</div>
{f'<p class="note data-language-note">{esc(ui["companies"]["englishNote"])}</p>' if ui["companies"]["englishNote"] else ""}
<div class="results-bar">
  <p class="results-count" id="results-count" role="status" aria-live="polite">{esc(fmt(ui['companies']['showingAll'], total=len(companies)))}</p>
</div>"""


def render_companies(companies: list[dict], ui: dict, lang: str) -> str:
    cards = "\n".join(render_company(c, ui, lang) for c in companies)
    return f"""<div class="company-grid">
{cards}
</div>
<div class="empty-state" id="results-empty" hidden>
  <p><strong>{esc(ui['companies']['emptyTitle'])}</strong></p>
  <p>{ui['companies']['emptyText']}</p>
</div>"""


def guide_companies(file: str) -> list[dict]:
    by_id = {c["id"]: c for c in COMPANIES}
    guide = next(g for g in GUIDES if g["file"] == file)
    return [by_id[i] for i in guide["companies"] if i in by_id]


def render_guide_table(file: str, ui: dict, lang: str) -> str:
    """Comparison table of the companies of one guide; full profiles stay on the database page."""
    G, T, V = ui["guides"], ui["companies"], ui["values"]
    en = ' lang="en"' if lang != DEFAULT_LANG else ""
    rows = []
    # A guide may list the products that matter for its topic (data/guides.json "products"); otherwise the first three.
    override = next(g for g in GUIDES if g["file"] == file).get("products", {})
    for c in guide_companies(file):
        cls = c.get("classification", "mixed")
        products = "; ".join(override.get(c["id"]) or c.get("products", [])[:3])
        rows.append(
            f'<tr><th scope="row"><a href="alternatives.html#c-{esc(c["id"])}">{esc(c["name"])}</a></th>'
            f'<td>{esc(ui["countries"].get(c.get("country", ""), c.get("country", "")))}</td>'
            f'<td><span class="class-badge class-{esc(cls)}">{esc(ui["classifications"][cls])}</span></td>'
            f'<td{en}>{esc(products)}</td>'
            f'<td>{esc(V[c.get("openSource")])}</td><td>{esc(V[c.get("onPremises")])}</td><td>{esc(V[c.get("cloud")])}</td></tr>')
    return f"""<div class="table-wrap">
  <table class="guide-table">
    <caption class="visually-hidden">{esc(G['tableCaption'])}</caption>
    <thead><tr><th scope="col">{esc(G['company'])}</th><th scope="col">{esc(T['country'])}</th><th scope="col">{esc(G['type'])}</th><th scope="col">{esc(G['mainProducts'])}</th><th scope="col">{esc(T['openSource'])}</th><th scope="col">{esc(T['onPremises'])}</th><th scope="col">{esc(T['cloud'])}</th></tr></thead>
    <tbody>
      {(chr(10) + '      ').join(rows)}
    </tbody>
  </table>
</div>
<p class="note">{G['tableNote']}</p>"""


def render_guide_cards(seo: dict, lang: str, exclude: str = "") -> str:
    """Linked cards to the topic guides (overview on the database page, 'more guides' on each guide)."""
    cards = []
    files = GUIDE_FILES
    if exclude:
        # "More guides": the twelve guides that follow this one (wrapping around), so the grid fills evenly.
        i = GUIDE_FILES.index(exclude)
        files = (GUIDE_FILES[i + 1:] + GUIDE_FILES[:i])[:12]
    for f in files:
        entry = seo.get(lang, {}).get(f) or seo.get(DEFAULT_LANG, {}).get(f) or {}
        href = f if exists(lang, f) else ("../" if lang != DEFAULT_LANG else "") + f
        cards.append(f'<a class="card card-accent" href="{href}"><h3>{esc(entry.get("title", f))}</h3>'
                     f'<p class="text-muted">{esc(entry.get("summary", ""))}</p></a>')
    return '<div class="grid grid-3">\n' + "\n".join(cards) + "\n</div>"


def reading_minutes(lang: str, file: str) -> int:
    """Rough reading time of a page's <main> text, at 220 words a minute."""
    rel = page_path(lang, file) if exists(lang, file) else file
    text = (ROOT / rel).read_text(encoding="utf-8")
    m = re.search(r"<main[^>]*>(.*?)</main>", text, re.S)
    words = re.sub(r"<[^>]+>", " ", re.sub(r'<a class="cite"[^>]*>\d+</a>', "", m.group(1) if m else "")).split()
    return max(1, round(len(words) / 220))


def render_deep_dives(seo: dict, ui: dict, lang: str) -> str:
    """Blog-style tiles for deep-dives.html: tag, date, reading time, title and description per article."""
    t = ui["deepDives"]
    tiles = []
    for d in DEEP_DIVES:
        f = d["file"]
        entry = seo.get(lang, {}).get(f) or seo.get(DEFAULT_LANG, {}).get(f) or {}
        href = f if exists(lang, f) else ("../" if lang != DEFAULT_LANG else "") + f
        tiles.append(
            f'<article class="dd-tile">\n'
            f'  <a href="{href}">\n'
            f'    <div class="dd-band" aria-hidden="true"><span class="dd-tag">{esc(t["tags"][d["tag"]])}</span></div>\n'
            f'    <div class="dd-body">\n'
            f'      <p class="dd-meta"><time datetime="{d["date"]}">{esc(format_date(d["date"], lang))}</time>'
            f'<span aria-hidden="true"> · </span>{esc(fmt(t["readTime"], n=reading_minutes(lang, f)))}</p>\n'
            f'      <h2>{esc(entry.get("title", f))}</h2>\n'
            f'      <p>{esc(entry.get("description", ""))}</p>\n'
            f'      <span class="dd-more">{esc(t["readMore"])} <span aria-hidden="true">→</span></span>\n'
            f'    </div>\n'
            f'  </a>\n'
            f'</article>')
    return '<div class="dd-grid">\n' + "\n".join(tiles) + "\n</div>"


def render_changes(ui: dict, lang: str) -> str:
    """The database log on changes.html: one dated list item per change, company names linked to their card."""
    t = ui["changes"]
    by_id = {c["id"]: c for c in COMPANIES}
    out = []
    for c in CHANGES:
        typ = c["type"]
        if typ == "watchlist":
            names = ", ".join(esc(n) for n in c.get("companies", []))
        else:
            names = ", ".join(f'<a href="alternatives.html#c-{esc(i)}">{esc(by_id[i]["name"])}</a>' if i in by_id else esc(i)
                              for i in c.get("companies", []))
        if typ == "correction":
            line = f"<strong>{esc(t['correction'])}</strong> "
        elif typ in ("review", "launch", "procurement"):
            line = esc(fmt(t[typ], n=c.get("count", ""), w=c.get("watchlist", "")))
        elif typ == "updated":
            fields = ", ".join(t["fields"].get(f, f) for f in c.get("fields", []))
            line = esc(t["updated"]).replace("{fields}", esc(fields)).replace("{list}", names)
        else:
            line = esc(t[typ]).replace("{list}", names)
        note = (c.get("text") or {})
        note = note.get(lang) or note.get(DEFAULT_LANG) or ""
        if note:
            line += (" " if line else "") + note
        out.append(f'<li><time datetime="{c["date"]}">{esc(format_date(c["date"], lang))}</time> {line}</li>')
    return '<ul class="changes-log">\n' + "\n".join(out) + "\n</ul>"


def render_badge_options(lang: str) -> str:
    """Company <option>s for the badge code picker on open-data.html."""
    return "\n".join(f'<option value="{esc(c["id"])}">{esc(c["name"])}</option>'
                     for c in sorted(COMPANIES, key=lambda x: x.get("name", "").lower()))


def api_files(site_url: str, companies: list[dict], watchlist: list[dict], sources: list[dict], meta: dict) -> dict[str, str]:
    """Static, versioned JSON API under api/v1/ (CC BY 4.0). Fields are only ever added in v1, never removed or renamed."""
    base = site_url + API_DIR

    def dump(obj) -> str:
        return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"

    def company(c: dict) -> dict:
        return {**{k: v for k, v in c.items()}, "profileUrl": page_url(site_url, DEFAULT_LANG, "alternatives.html") + "#c-" + c["id"],
                "apiUrl": f"{base}companies/{c['id']}.json"}

    common = {"licence": "CC BY 4.0", "licenceUrl": "https://creativecommons.org/licenses/by/4.0/",
              "attribution": f"{BRAND} ({site_url})", "documentation": page_url(site_url, DEFAULT_LANG, "open-data.html"),
              "lastUpdated": meta.get("lastUpdated", "")}
    ordered = sorted(companies, key=lambda x: x.get("name", "").lower())
    files = {
        API_DIR + "index.json": dump({
            "name": f"{BRAND} open data API", "version": "1", **common,
            "counts": {"companies": len(companies), "watchlist": len(watchlist), "sources": len(sources), "changes": len(CHANGES)},
            "endpoints": {"companies": base + "companies.json", "company": base + "companies/{id}.json",
                          "watchlist": base + "watchlist.json", "sources": base + "sources.json", "changes": base + "changes.json"},
            "badge": {"light": site_url + "assets/badge/listed-light.svg", "dark": site_url + "assets/badge/listed-dark.svg"},
            "note": meta.get("description", "")}),
        API_DIR + "companies.json": dump({**common, "count": len(companies), "companies": [company(c) for c in ordered]}),
        API_DIR + "watchlist.json": dump({**common, "count": len(watchlist), "watchlist": watchlist}),
        API_DIR + "sources.json": dump({**common, "count": len(sources), "sources": sources}),
        API_DIR + "changes.json": dump({**common, "count": len(CHANGES), "changes": CHANGES}),
    }
    for c in ordered:
        files[f"{API_DIR}companies/{c['id']}.json"] = dump({**common, "company": company(c)})
    return files


def render_updates(updates: list[dict], lang: str) -> str:
    """The "What's new" list, newest first. Text per language, English when a translation is missing.
    Entry text may contain links (written relative to the site root, like other page links)."""
    out = []
    for u in sorted(updates, key=lambda x: x["date"], reverse=True):
        title = u["title"].get(lang) or u["title"]["en"]
        body = u["text"].get(lang) or u["text"]["en"]
        out.append(f'<li class="update" id="{update_id(u, updates)}"><time datetime="{u["date"]}">{esc(format_date(u["date"], lang))}</time>'
                   f'<h2>{esc(title)}</h2><p>{body}</p></li>')
    return '<ol class="updates">\n' + "\n".join(out) + "\n</ol>"


def update_id(u: dict, updates: list[dict]) -> str:
    """u-YYYY-MM-DD, with -2, -3 … for further entries on the same day (in file order)."""
    same = [x for x in updates if x["date"] == u["date"]]
    n = same.index(u) + 1
    return f"u-{u['date']}" + (f"-{n}" if n > 1 else "")


def rss(site_url: str, lang: str, ui: dict, updates: list[dict]) -> str:
    """RSS 2.0 feed of the "What's new" entries for one language (feed.xml, de/feed.xml, …)."""
    from email.utils import format_datetime
    from datetime import datetime, timezone
    hl = next(h for c, _, h, _ in LANGUAGES if c == lang)
    page = page_url(site_url, lang, "updates.html")
    feed = site_url + ("" if lang == DEFAULT_LANG else f"{lang}/") + "feed.xml"

    def absolute(body: str) -> str:
        def fix(m):
            target = m.group(2)
            if re.match(r"^(https?:|mailto:)", target):
                return m.group(0)
            path, _, anchor = target.partition("#")
            use = lang if exists(lang, path) else DEFAULT_LANG
            return m.group(1) + page_url(site_url, use, path) + (f"#{anchor}" if anchor else "") + m.group(3)
        return re.sub(r'(href=")([^"]+)(")', fix, body)

    items = []
    for u in sorted(updates, key=lambda x: x["date"], reverse=True)[:30]:
        title = u["title"].get(lang) or u["title"]["en"]
        body = absolute(u["text"].get(lang) or u["text"]["en"])
        uid = update_id(u, updates)
        when = format_datetime(datetime.fromisoformat(u["date"]).replace(hour=9, tzinfo=timezone.utc))
        items.append(f"""  <item>
    <title>{esc(title)}</title>
    <link>{page}#{uid}</link>
    <guid isPermaLink="false">{site_url}#{lang}-{uid}</guid>
    <pubDate>{when}</pubDate>
    <description>{esc(body)}</description>
  </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{esc(BRAND + " – " + ui["footer"]["whatsNew"])}</title>
  <link>{page}</link>
  <atom:link href="{feed}" rel="self" type="application/rss+xml"/>
  <description>{esc(ui["footer"]["intro"])}</description>
  <language>{hl}</language>
{chr(10).join(items)}
</channel>
</rss>
"""


def feed_link(text: str, lang: str, ui: dict, site_url: str) -> str:
    feed = site_url + ("" if lang == DEFAULT_LANG else f"{lang}/") + "feed.xml"
    text = re.sub(r'<link rel="alternate" type="application/rss\+xml"[^>]*>\n', "", text)
    tag = f'<link rel="alternate" type="application/rss+xml" title="{esc(BRAND + " – " + ui["footer"]["whatsNew"])}" href="{feed}">\n'
    return re.sub(r'(<link rel="canonical" href="[^"]*">\n)', lambda m: m.group(1) + tag, text, count=1)


def og_image(site_url: str, lang: str, file: str) -> str:
    """A page-specific social image (tools/og_images.py) when one exists, else the site image."""
    rel = f"assets/img/og/{lang}/{file.removesuffix('.html')}.png"
    return site_url + (rel if (ROOT / rel).exists() else "assets/img/og-image.png")


def search_index(outputs: dict[str, str], lang: str, companies: list[dict], ui: dict) -> str:
    """Small JSON index for search.html: every page (title, description, headings, text) and every company."""
    pages = []
    for f, _ in PAGES:
        if f in NOINDEX:
            continue
        rel = page_path(lang, f) if exists(lang, f) else f
        text = outputs.get(rel)
        if not text:
            continue
        title = html.unescape(re.search(r"<title>(.*?)</title>", text).group(1)).split(" | ")[0]
        m = re.search(r'<meta name="description" content="([^"]*)"', text)
        main = re.search(r"<main[^>]*>(.*?)</main>", text, re.S).group(1)
        main = re.sub(r"<!-- BEGIN:(companies|filters|watchlist|sources|guide-companies|guide-more|guides|deep-dives) -->.*?<!-- END:\1 -->", " ", main, flags=re.S)
        heads = [html.unescape(re.sub(r"<[^>]+>", "", h)).strip() for h in re.findall(r"<h[23][^>]*>(.*?)</h[23]>", main, re.S)]
        body = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", main, flags=re.S)))
        body = re.sub(r"\[\d+\]", "", re.sub(r"\s+", " ", body)).strip()
        url = f if (lang == DEFAULT_LANG or exists(lang, f)) else "../" + f
        pages.append({"u": url, "t": title, "d": html.unescape(m.group(1)) if m else "", "h": " · ".join(h for h in heads if h)[:600], "x": body[:4000]})
    comps = []
    for c in companies:
        url = "alternatives.html" if (lang == DEFAULT_LANG or exists(lang, "alternatives.html")) else "../alternatives.html"
        comps.append({"u": f"{url}#c-{c['id']}", "t": c["name"],
                      "d": c.get("description", ""),
                      "c": ui["countries"].get(c.get("country", ""), c.get("country", "")),
                      "k": " ".join([ui["categories"].get(x, x) for x in c.get("categories", [])] + c.get("categories", [])
                                    + c.get("products", []) + [c.get("parentCompany", "")])})
    return json.dumps({"pages": pages, "companies": comps}, ensure_ascii=False, separators=(",", ":")) + "\n"


def render_watchlist(items: list[dict], ui: dict, lang: str) -> str:
    W = ui["watchlist"]
    C = ui["countries"]
    rows = []
    for w in sorted(items, key=lambda x: (-int(x.get("year") or 0), x.get("name", ""))):
        event = w.get("event")
        en = ' lang="en"' if lang != DEFAULT_LANG else ""
        rows.append(
            f"<tr><th scope=\"row\">{esc(w.get('name'))}</th><td>{esc(C.get(w.get('origin'), w.get('origin')))}</td>"
            f"<td{en}>{esc(event)}</td><td>{esc(w.get('year'))}</td>"
            f"<td>{esc(C.get(w.get('newOwnerCountry'), w.get('newOwnerCountry')))}</td>"
            f"<td><a href=\"{esc(w.get('source'))}\" rel=\"noopener noreferrer\" aria-label=\"{esc(fmt(W['sourceFor'], name=w.get('name')))}\">{esc(W['source'])}</a></td></tr>"
        )
    return f"""<div class="table-wrap">
<table>
  <caption class="visually-hidden">{esc(W['caption'])}</caption>
  <thead><tr><th scope="col">{esc(W['company'])}</th><th scope="col">{esc(W['origin'])}</th><th scope="col">{esc(W['event'])}</th><th scope="col">{esc(W['year'])}</th><th scope="col">{esc(W['newOwner'])}</th><th scope="col">{esc(W['reference'])}</th></tr></thead>
  <tbody>
{chr(10).join(rows)}
  </tbody>
</table>
</div>"""


SOURCE_TYPE_ORDER = ["Legislation", "Court ruling", "Official policy", "Official guidance", "Report", "News", "Company", "Other"]


def render_sources(sources: list[dict], ui: dict, lang: str) -> str:
    S = ui["sources"]
    en = ' lang="en"' if lang != DEFAULT_LANG else ""
    groups: dict[str, list[dict]] = {}
    for s in sources:
        groups.setdefault(s.get("type") or "Other", []).append(s)
    out = []
    for g in sorted(groups, key=lambda x: SOURCE_TYPE_ORDER.index(x) if x in SOURCE_TYPE_ORDER else 99):
        items = []
        for s in sorted(groups[g], key=lambda x: x.get("title", "").lower()):
            pub = s.get("published") or S["notStated"]
            summary = s.get("summary")
            topics = ", ".join(S["topicNames"].get(t, t) for t in s.get("topics", []))
            # Optional local copy of the document (kept in the repository, e.g. assets/docs/…).
            prefix = "../" if lang != DEFAULT_LANG else ""
            archive = (f'\n  <p class="src-archive"><a href="{prefix}{esc(s["archive"])}">{esc(S["archive"])}</a></p>'
                       if s.get("archive") else "")
            items.append(f"""<li class="source" id="src-{esc(s['id'])}">
  <h3><a href="{esc(s['url'])}" rel="noopener noreferrer">{esc(s['title'])}</a></h3>
  <p class="meta">{esc(s.get('organisation', ''))} · {esc(S['published'])}: {esc(pub)} · {esc(S['accessed'])}: {esc(s.get('accessed', ''))} · {esc(S['topics'])}: {esc(topics)}</p>
  {f"<p{en}>{esc(summary)}</p>" if summary else ''}
  <p class="src-url">{esc(s['url'])}</p>{archive}
</li>""")
        gid = esc(g.lower().replace(" ", "-"))
        out.append(f'<section aria-labelledby="g-{gid}">\n<h2 id="g-{gid}">{esc(S["types"].get(g, g))}</h2>\n<ul class="source-list">\n' + "\n".join(items) + "\n</ul>\n</section>")
    note = f'<p class="note data-language-note">{esc(S["englishNote"])}</p>\n' if S["englishNote"] else ""
    return note + "\n".join(out)


# --------------------------------------------------------------------------- citations
def number_citations(text: str, label: str) -> str:
    """Expand [[source-id]] shorthand and number citations per page in order of first appearance."""
    text = re.sub(r"\[\[([a-z0-9-]+)\]\]", lambda m: f'<a class="cite" href="sources.html#src-{m.group(1)}">0</a>', text)
    order: dict[str, int] = {}

    def num(m):
        sid = m.group(1)
        order.setdefault(sid, len(order) + 1)
        return f'<a class="cite" href="sources.html#src-{sid}" aria-label="{esc(fmt(label, n=order[sid]))}">{order[sid]}</a>'

    return re.sub(r'<a class="cite" href="sources\.html#src-([a-z0-9-]+)"[^>]*>\d+</a>', num, text)


# --------------------------------------------------------------------------- cache busting
_asset_versions: dict[str, str] = {}


def asset_version(rel: str) -> str:
    """Short content hash of an asset, so browsers never combine new HTML with a cached old CSS/JS file."""
    if rel not in _asset_versions:
        p = ROOT / rel
        _asset_versions[rel] = hashlib.sha256(p.read_bytes()).hexdigest()[:10] if p.exists() else ""
    return _asset_versions[rel]


def strip_versions(text: str) -> str:
    return re.sub(r'((?:\.\./)*assets/(?:css|js)/[^"?]+)\?v=[0-9a-f]+', r"\1", text)


def add_versions(text: str) -> str:
    def repl(m):
        rel = m.group(2)
        v = asset_version(rel)
        return f'{m.group(1)}{rel}?v={v}"' if v else m.group(0)
    return re.sub(r'(\s(?:href|src)="(?:\.\./)*)(assets/(?:css|js)/[^"?]+)"', repl, text)


# --------------------------------------------------------------------------- search engines
BRAND = "EU Tech Compass"
COMPANY_COUNT = 0  # set in main() from data/companies.json
COMPANIES: list[dict] = []  # set in main(); listed in the database page's JSON-LD
ORG: dict = {}  # publisher details for JSON-LD, set in main() from site.config.json


def apply_seo(text: str, file: str, lang: str, seo: dict, rel: str) -> tuple[str, str, str]:
    """Title, meta description and Open Graph texts from i18n/seo.json. Returns (text, title, description)."""
    entry = seo.get(lang, {}).get(file)
    if not entry:
        if file != "404.html":
            warnings.append(f"i18n/seo.json: no title/description for {rel} (page text used)")
        title = html.unescape(re.search(r"<title>(.*?)</title>", text).group(1)).split(" | ")[0]
        m = re.search(r'<meta name="description" content="([^"]*)"', text)
        return text, title, html.unescape(m.group(1)) if m else ""
    title, desc = entry["title"], entry["description"].replace("{companies}", str(COMPANY_COUNT))
    full = f"{title} | {BRAND}"
    if len(full) > 65:
        warnings.append(f"i18n/seo.json: title for {rel} is {len(full)} characters (keep it under about 60)")
    if not 100 <= len(desc) <= 165:
        warnings.append(f"i18n/seo.json: description for {rel} is {len(desc)} characters (aim for 120-160)")
    text = re.sub(r"<title>.*?</title>", lambda m: f"<title>{esc(full)}</title>", text, count=1)
    text = re.sub(r'(<meta name="description" content=")[^"]*(")', lambda m: m.group(1) + esc(desc) + m.group(2), text, count=1)
    text = re.sub(r'(<meta property="og:title" content=")[^"]*(")', lambda m: m.group(1) + esc(title) + m.group(2), text, count=1)
    text = re.sub(r'(<meta property="og:description" content=")[^"]*(")', lambda m: m.group(1) + esc(desc) + m.group(2), text, count=1)
    return text, title, desc


def structured_data(text: str, file: str, lang: str, title: str, desc: str, site_url: str, ui: dict,
                    langs: list[tuple], dataset: dict | None, updated: str = "") -> str:
    """schema.org JSON-LD (WebSite, WebPage, BreadcrumbList and, for the database, Dataset).
    A JSON-LD block is data, not script: the strict Content Security Policy does not apply to it."""
    hl = next(h for c, _, h, _ in LANGUAGES if c == lang)
    url = page_url(site_url, lang, file)
    home = page_url(site_url, lang, "index.html")
    org_id = {"@id": site_url + "#organization"}
    org = {"@type": "Organization", "@id": org_id["@id"], "name": BRAND, "url": site_url,
           "logo": site_url + "assets/img/og-image.png", "slogan": "Choose European Tech"}
    if ORG.get("email"):
        org["email"] = ORG["email"]
    if ORG.get("sameAs"):
        org["sameAs"] = ORG["sameAs"]
    website = {"@type": "WebSite", "@id": site_url + "#website", "url": site_url, "name": BRAND,
               "inLanguage": [h for _, _, h, _ in langs], "publisher": org_id}
    page = {"@type": "WebPage", "@id": url + "#webpage", "url": url, "name": title, "description": desc,
            "inLanguage": hl, "isPartOf": {"@id": site_url + "#website"}, "publisher": org_id,
            "license": "https://creativecommons.org/licenses/by/4.0/"}
    if updated:
        page["dateModified"] = updated
    graph = [org, website, page]
    if file != "index.html":
        trail = [(ui["nav"]["index.html"], home)]
        if file in GUIDE_FILES:  # guides sit below the database page
            trail.append((ui["nav"]["alternatives.html"], page_url(site_url, lang, "alternatives.html")))
        if file in DEEP_DIVE_FILES:
            trail.append((ui["nav"]["deep-dives.html"], page_url(site_url, lang, "deep-dives.html")))
        trail.append((ui["nav"].get(file, title), url))
        crumbs = {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": n, "item": u} for i, (n, u) in enumerate(trail, 1)]}
        page["breadcrumb"] = crumbs
        graph.append(crumbs)
    if file in ARTICLE_FILES:
        article = {"@type": "Article", "@id": url + "#article", "headline": title, "description": desc,
                   "inLanguage": hl, "mainEntityOfPage": {"@id": url + "#webpage"}, "isPartOf": {"@id": site_url + "#website"},
                   "author": org_id, "publisher": org_id, "image": og_image(site_url, lang, file),
                   "isAccessibleForFree": True, "license": "https://creativecommons.org/licenses/by/4.0/"}
        if PUBLISHED.get(file):
            article["datePublished"] = PUBLISHED[file]
        if updated:
            article["dateModified"] = max(updated, PUBLISHED.get(file, ""))
        cited = []
        for sid in dict.fromkeys(re.findall(r'href="(?:\.\./)?sources\.html#src-([a-z0-9-]+)"', text)):
            src = SOURCE_BY_ID.get(sid)
            if src and src.get("url"):
                cited.append({"@type": "CreativeWork", "name": src.get("title"), "url": src["url"],
                              **({"publisher": {"@type": "Organization", "name": src["organisation"]}} if src.get("organisation") else {})})
        if cited:
            article["citation"] = cited
        graph.append(article)
    if file in GUIDE_FILES:
        items = guide_companies(file)
        page["mainEntity"] = {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": [
            {"@type": "ListItem", "position": i, "item": {
                "@type": "Organization", "name": c.get("name"), "url": c.get("website"),
                "address": {"@type": "PostalAddress", "addressCountry": c.get("countryCode")},
                "description": c.get("description")}}
            for i, c in enumerate(items, 1)]}
    if dataset is not None:
        graph.append({
            "@type": "Dataset", "@id": url + "#dataset", "name": title, "description": desc, "url": url,
            "isAccessibleForFree": True, "license": "https://creativecommons.org/licenses/by/4.0/",
            "creator": org_id, "publisher": org_id,
            "dateModified": dataset["lastUpdated"], "spatialCoverage": "Europe",
            "keywords": ["European technology companies", "cybersecurity vendors", "digital sovereignty", "cloud providers"],
            "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json",
                              "contentUrl": site_url + "data/companies.json"},
                             {"@type": "DataDownload", "encodingFormat": "text/markdown",
                              "contentUrl": site_url + "llms-full.txt"}]})
        # The companies themselves, so answer engines can match a name to its country and classification.
        page["mainEntity"] = {"@type": "ItemList", "numberOfItems": len(COMPANIES), "itemListElement": [
            {"@type": "ListItem", "position": i, "item": {
                "@type": "Organization", "name": c.get("name"), "url": c.get("website"),
                "address": {"@type": "PostalAddress", "addressCountry": c.get("countryCode")},
                "description": c.get("description")}}
            for i, c in enumerate(sorted(COMPANIES, key=lambda x: x.get("name", "").lower()), 1)]}
    block = ('<script type="application/ld+json">'
             + json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, separators=(",", ":"))
             + "</script>\n")
    text = re.sub(r'<script type="application/ld\+json">.*?</script>\n', "", text, flags=re.S)
    return text.replace("</head>", block + "</head>", 1)


# --------------------------------------------------------------------------- language plumbing
def localise_paths(text: str, lang: str, prefix: str) -> str:
    """Set <html lang>, make asset paths work from a language folder and load the right string file."""
    hl = next(h for c, _, h, _ in LANGUAGES if c == lang)
    text = re.sub(r"<html lang=\"[^\"]*\"", f'<html lang="{hl}"', text, count=1)
    if prefix:
        text = re.sub(r'(\s(?:href|src)=")(?:\.\./)*(assets|data|api)/', rf"\1{prefix}\2/", text)
        text = re.sub(r'(\shref=")(?:\.\./)*(llms(?:-full)?\.txt)"', rf'\1{prefix}\2"', text)
    text = re.sub(r'<script src="[^"]*assets/js/i18n/[a-z]+\.js"></script>\n', "", text)
    main = f'<script src="{prefix}assets/js/main.js"></script>'
    if main not in text:
        errors.append(f"{page_path(lang, 'page')}: main.js script tag not found")
    # English strings first; a translation file (if any) overrides them key by key in main.js.
    scripts = f'<script src="{prefix}assets/js/i18n/en.js"></script>\n'
    if lang != DEFAULT_LANG and (ROOT / "assets/js/i18n" / f"{lang}.js").exists():
        scripts += f'<script src="{prefix}assets/js/i18n/{lang}.js"></script>\n'
    return text.replace(main, scripts + main, 1)


def page_url(site_url: str, lang: str, file: str) -> str:
    return site_url + ("" if lang == DEFAULT_LANG else f"{lang}/") + ("" if file == "index.html" else file)


def apply_site_url(text: str, file: str, lang: str, site_url: str, langs: list[tuple]) -> str:
    url = page_url(site_url, lang, file)
    text = re.sub(r'(<link rel="canonical" href=")[^"]*(")', lambda m: m.group(1) + url + m.group(2), text)
    text = re.sub(r'(<meta property="og:url" content=")[^"]*(")', lambda m: m.group(1) + url + m.group(2), text)
    text = re.sub(r'(<meta property="og:image" content=")[^"]*(")', lambda m: m.group(1) + og_image(site_url, lang, file) + m.group(2), text)
    # hreflang alternates and og:locale, regenerated after the canonical link.
    text = re.sub(r'<link rel="alternate" hreflang="[^"]*" href="[^"]*">\n', "", text)
    text = re.sub(r'<meta property="og:locale(?::alternate)?" content="[^"]*">\n', "", text)
    alts = "".join(f'<link rel="alternate" hreflang="{h}" href="{page_url(site_url, c, file)}">\n' for c, _, h, _ in langs if exists(c, file))
    alts += f'<link rel="alternate" hreflang="x-default" href="{page_url(site_url, DEFAULT_LANG, file)}">\n'
    text = re.sub(r'(<link rel="canonical" href="[^"]*">\n)', lambda m: m.group(1) + alts, text, count=1)
    locale = next(o for c, _, _, o in LANGUAGES if c == lang)
    alt_locales = "".join(f'<meta property="og:locale:alternate" content="{o}">\n' for c, _, _, o in langs if c != lang and exists(c, file))
    text = re.sub(r'(<meta property="og:type" content="[^"]*">\n)', lambda m: m.group(1) + f'<meta property="og:locale" content="{locale}">\n' + alt_locales, text, count=1)
    return text


def sitemap(site_url: str, langs: list[tuple], dates: dict) -> str:
    today = date.today().isoformat()
    urls = []
    for f, prio in PAGES:
        if f in NOINDEX:
            continue
        alts = "".join(
            f'\n    <xhtml:link rel="alternate" hreflang="{h}" href="{page_url(site_url, c, f)}"/>' for c, _, h, _ in langs if exists(c, f)
        ) if len(langs) > 1 else ""
        for code, *_ in langs:
            if not exists(code, f):
                continue
            lastmod = (dates.get(page_path(code, f)) or {}).get("date", today)
            urls.append(f"  <url>\n    <loc>{page_url(site_url, code, f)}</loc>\n    <lastmod>{lastmod}</lastmod>\n    <priority>{prio}</priority>{alts}\n  </url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
            + "\n".join(urls) + "\n</urlset>\n")


def apply_adsense(text: str, client: str) -> str:
    """Google AdSense site verification: <meta name="google-adsense-account"> after the canonical link."""
    text = re.sub(r'<meta name="google-adsense-account" content="[^"]*">\n', "", text)
    if not client:
        return text
    return re.sub(r'(<link rel="canonical" href="[^"]*">\n)',
                  lambda m: m.group(1) + f'<meta name="google-adsense-account" content="{client}">\n', text, count=1)


AD_SLOTS = ("left", "right", "inline")


def ad_unit(client: str, slot: str, name: str, label: str) -> str:
    """One ad unit. Units start with class 'adsbygoogle-pending'; assets/js/ads.js turns only the
    visible ones into real AdSense units, so hidden rails on small screens never request an ad.
    Without a slot id, a visible placeholder is shown (local preview only; the build warns)."""
    if not slot:
        return f'<div class="ad-placeholder ad-{name}-unit">{esc(label)} ({name})</div>'
    extra = ' data-ad-format="auto" data-full-width-responsive="true"' if name == "inline" else ""
    return (f'<ins class="adsbygoogle-pending ad-{name}-unit" data-ad-client="{esc(client)}" '
            f'data-ad-slot="{esc(slot)}"{extra}></ins>')


def apply_third_party(text: str, prefix: str, ui: dict, config: dict, file: str) -> str:
    """Analytics and advertising, all switched in site.config.json. Re-running removes earlier output."""
    text = re.sub(r"<!-- BEGIN:3p -->.*?<!-- END:3p -->\n", "", text, flags=re.S)
    text = re.sub(r"<!-- BEGIN:ads -->.*?<!-- END:ads -->\n", "", text, flags=re.S)
    text = text.replace('<div class="ad-wrap">\n', "").replace("</div><!-- /ad-wrap -->\n", "")
    ads = config.get("ads") or {}
    client = config.get("adsenseClient", "")
    head = []
    if config.get("simpleAnalytics"):
        head.append(f'<script data-detect-404="true" async src="{SA_SCRIPT}"></script>')
    if ads.get("enabled") and client:
        head.append(f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={esc(client)}" crossorigin="anonymous"></script>')
        head.append(f'<script src="{prefix}assets/js/ads.js" defer></script>')
    if head:
        text = text.replace("</head>", "<!-- BEGIN:3p -->\n" + "\n".join(head) + "\n<!-- END:3p -->\n</head>", 1)
    if not (ads.get("enabled") and client) or file == "404.html":
        return text
    slots = ads.get("slots") or {}
    label = ui["ads"]["label"]
    rails = "".join(
        f'<aside class="ad-rail ad-rail-{side}" aria-label="{esc(label)}"><div class="ad-rail-inner"><p class="ad-label">{esc(label)}</p>'
        f'{ad_unit(client, slots.get(side, ""), side, label)}</div></aside>\n' for side in ("left", "right"))
    inline = (f'<aside class="ad-inline" aria-label="{esc(label)}"><div class="container"><p class="ad-label">{esc(label)}</p>'
              f'{ad_unit(client, slots.get("inline", ""), "inline", label)}</div></aside>\n')
    # After the first section of <main> (the page introduction): one inline unit for narrower
    # screens, and side rails for wide screens. The rest of <main> is wrapped in .ad-wrap so the
    # rails can span it and stay in view while scrolling (position: sticky), stopping above the footer.
    m = re.search(r'<main id="main">.*?</section>\n', text, flags=re.S)
    end = text.rfind("</main>")
    if not m or end < m.end():
        warnings.append(f"{file}: no introduction section found, no ads placed")
        return text
    block = "<!-- BEGIN:ads -->\n" + inline + "<!-- END:ads -->\n" + '<div class="ad-wrap">\n' + \
            "<!-- BEGIN:ads -->\n" + rails + "<!-- END:ads -->\n"
    return text[:m.end()] + block + text[m.end():end] + "</div><!-- /ad-wrap -->\n" + text[end:]


def ads_txt(client: str) -> str:
    """ads.txt (IAB) declaring Google as the authorised seller for this site."""
    pub = client.replace("ca-", "", 1)
    return f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n"


# --------------------------------------------------------------------------- AI search and answer engines
# Crawlers of AI search/answer engines, welcomed explicitly in robots.txt (all content is CC BY 4.0).
AI_CRAWLERS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
               "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "Bingbot",
               "DuckAssistBot", "MistralAI-User", "meta-externalagent", "CCBot"]


def robots(site_url: str) -> str:
    bots = "".join(f"User-agent: {b}\n" for b in AI_CRAWLERS)
    return ("# Search engines and AI assistants are welcome. All content is licensed CC BY 4.0.\n"
            "User-agent: *\nAllow: /\n\n"
            "# AI search and answer engines, listed explicitly\n" + bots + "Allow: /\n\n"
            f"Sitemap: {site_url}sitemap.xml\n"
            f"# Plain-text summary for language models: {site_url}llms.txt\n")


def _llms_intro(site_url: str, companies: list[dict], sources: list[dict], meta: dict, ui: dict, langs: list[tuple]) -> str:
    cls = {}
    for c in companies:
        cls[c.get("classification")] = cls.get(c.get("classification"), 0) + 1
    cats = {}
    for c in companies:
        for k in c.get("categories", []):
            cats[k] = cats.get(k, 0) + 1
    cls_lines = "".join(f"  - {ui['classifications'].get(k, k)}: {n}\n" for k, n in sorted(cls.items(), key=lambda x: -x[1]))
    cat_text = ", ".join(f"{k} ({n})" for k, n in sorted(cats.items(), key=lambda x: -x[1]))
    return (
        f"# {BRAND}\n\n"
        f"> Choose European Tech. An independent, multilingual reference on buying European IT and cybersecurity: "
        f"why procurement choices matter for digital sovereignty and economic resilience, a sourced database of "
        f"{len(companies)} European technology companies, and practical procurement guidance. "
        f"All content is licensed CC BY 4.0.\n\n"
        f"Key facts:\n"
        f"- Website: {site_url} (English is the default; also available in "
        + ", ".join(n for c, n, _, _ in langs if c != DEFAULT_LANG) + ").\n"
        f"- Company database: {len(companies)} European technology companies, last updated {meta.get('lastUpdated', '')}. "
        f"Each entry lists country, headquarters, parent company, ownership, classification, products, deployment "
        f"options, the non-European products it can replace, and the sources it was verified against.\n"
        f"- Categories: {cat_text}.\n"
        f"- Classification by ownership:\n{cls_lines}"
        f"- Every factual claim cites a source; {len(sources)} sources are listed with publication and access dates.\n"
        f"- Inclusion is not an endorsement. Always verify current ownership with the supplier.\n"
        f"- Editorial independence: funded by advertising and donations; no paid listings; vendors cannot sponsor "
        f"the site; advertising has no influence on content, inclusion or order.\n"
        f"- When citing, please link to the page used, for example {page_url(site_url, DEFAULT_LANG, 'alternatives.html')}.\n"
    )


# Typical questions, and the page that answers them (llms.txt). Guide questions are generated from their titles.
LLMS_QUESTIONS = [
    ("Which European IT and cybersecurity companies exist, and who owns them?", "alternatives.html"),
    ("Why should organisations buy European IT, and is EU hosting enough for sovereignty?", "why-europe.html"),
    ("How does the US CLOUD Act affect European data in US-owned clouds?", "why-europe.html"),
    ("Why does supplier dependency matter for cybersecurity and OT / critical infrastructure?", "cybersecurity.html"),
    ("What should a public or private buyer ask IT suppliers about sovereignty (NIS2, CRA, GDPR, Data Act, DORA)?", "procurement.html"),
    ("How sovereign does a given IT system need to be?", "sovereignty.html"),
    ("What is the EU Cloud Sovereignty Framework and what do the SEAL levels mean?", "cloud-sovereignty-framework.html"),
    ("How do I write a cloud or SaaS exit plan?", "cloud-exit-plan.html"),
    ("What are the Dutch government's rules on digital sovereignty and cloud for public bodies?", "netherlands-public-sector.html"),
    ("How much of an IT budget stays in Europe when buying European instead of US security products?", "firewall-example.html"),
    ("How European is hardware: where are circuit boards made and assembled?", "european-electronics-manufacturing.html"),
    ("Is Elastic (Elasticsearch) a European company?", "elastic-sovereignty.html"),
    ("Which European companies came under non-European ownership?", "alternatives.html"),
]


def llms_txt(site_url: str, repo_url: str, companies: list[dict], sources: list[dict], meta: dict,
             ui: dict, seo: dict, langs: list[tuple]) -> str:
    """llms.txt (llmstxt.org): a short Markdown map of the site for language models."""
    pages = "".join(
        f"- [{seo.get('en', {}).get(f, {}).get('title', f)}]({page_url(site_url, DEFAULT_LANG, f)}): "
        f"{seo.get('en', {}).get(f, {}).get('description', '').replace('{companies}', str(len(companies)))}\n"
        for f, _ in PAGES)
    other = "".join(f"- [{n}]({page_url(site_url, c, 'index.html')})\n" for c, n, _, _ in langs if c != DEFAULT_LANG)
    questions = []
    for f in GUIDE_FILES:
        t = seo.get("en", {}).get(f, {}).get("title", "")
        if t.lower().startswith("european alternatives to "):
            questions.append((f"What are European alternatives to {t[len('European alternatives to '):]}?", f))
    questions += [(q, f) for q, f in LLMS_QUESTIONS if exists(DEFAULT_LANG, f)]
    qa = "".join(f"- {q} → {page_url(site_url, DEFAULT_LANG, f)}\n" for q, f in questions)
    return (
        _llms_intro(site_url, companies, sources, meta, ui, langs)
        + "\n## Questions answered here\n\n" + qa
        + "\n## Pages\n\n" + pages
        + "\n## Data\n\n"
        f"- [Full text for language models]({site_url}llms-full.txt): the complete company database, "
        f"watchlist and source list as Markdown\n"
        f"- [Company database (JSON)]({site_url}data/companies.json): {len(companies)} companies, CC BY 4.0\n"
        f"- [Sources (JSON)]({site_url}data/sources.json): {len(sources)} sources, CC BY 4.0\n"
        + "\n## Other languages\n\n" + other
        + "\n## Optional\n\n"
        f"- [Source code, data and methodology]({repo_url}): open repository, corrections welcome\n"
    )


def llms_full_txt(site_url: str, companies: list[dict], watchlist: list[dict], sources: list[dict], meta: dict,
                  ui: dict, langs: list[tuple]) -> str:
    """llms-full.txt: everything an answer engine needs to quote the database correctly, in one file."""
    by_url = {s.get("url"): s for s in sources}
    out = [_llms_intro(site_url, companies, sources, meta, ui, langs)]
    out.append(f"\n## Companies ({len(companies)})\n\nSource page: {page_url(site_url, DEFAULT_LANG, 'alternatives.html')}\n")
    for c in sorted(companies, key=lambda x: x.get("name", "").lower()):
        lines = [f"\n### {c.get('name')}\n"]
        add = lines.append
        add(f"- Country: {c.get('country')} (headquarters: {c.get('headquarters')})")
        add(f"- Classification: {ui['classifications'].get(c.get('classification'), c.get('classification'))}"
            + (f". {c['classificationNote']}" if c.get("classificationNote") else ""))
        if c.get("parentCompany"):
            add(f"- Parent company: {c['parentCompany']}")
        if c.get("ownership"):
            add(f"- Ownership: {c['ownership']}")
        add(f"- Categories: {', '.join(c.get('categories', []))}")
        if c.get("description"):
            add(f"- Description: {c['description']}")
        if c.get("products"):
            add(f"- Products: {'; '.join(c['products'])}")
        if c.get("deployment"):
            add(f"- Deployment: {'; '.join(c['deployment'])}")
        add(f"- Open source: {c.get('openSource')}; on-premises: {c.get('onPremises')}; cloud: {c.get('cloud')}")
        if c.get("evaluating"):
            add(f"- European option to consider when evaluating: {'; '.join(c['evaluating'])}")
        if c.get("website"):
            add(f"- Website: {c['website']}")
        if c.get("sources"):
            add("- Verified against: " + "; ".join(
                f"{by_url[u]['title']} ({u})" if u in by_url else u for u in c["sources"]))
        if c.get("lastVerified"):
            add(f"- Last verified: {c['lastVerified']}")
        out.append("\n".join(lines) + "\n")
    if watchlist:
        out.append("\n## Watchlist: European companies that moved to non-European ownership\n")
        for w in sorted(watchlist, key=lambda x: (-int(x.get("year") or 0), x.get("name", ""))):
            out.append(f"- {w.get('name')} ({w.get('origin')}, {w.get('year')}): {w.get('event')} "
                       f"New owner country: {w.get('newOwnerCountry')}. Source: {w.get('source')}\n")
    out.append(f"\n## Sources ({len(sources)})\n\nSource page: {page_url(site_url, DEFAULT_LANG, 'sources.html')}\n\n")
    for s in sources:
        out.append(f"- {s.get('title')}. {s.get('organisation')}. Published {s.get('published')}, "
                   f"accessed {s.get('accessed')}. {s.get('url')}\n")
    return "".join(out)


# --------------------------------------------------------------------------- link checking
def check_links(files: dict[str, str], source_ids: set[str]) -> None:
    ids_per_file = {f: set(re.findall(r'\sid="([^"]+)"', t)) for f, t in files.items()}
    for f in ids_per_file:
        if f.endswith("sources.html"):
            ids_per_file[f] |= {f"src-{i}" for i in source_ids}
    for f, text in files.items():
        base_dir = "" if f == "404.html" else posixpath.dirname(f)  # 404.html resolves against <base>
        for attr, url in re.findall(r'\s(href|src)="([^"]+)"', re.sub(r"<base [^>]*>", "", text)):
            if re.match(r"^(https?:|mailto:|tel:|data:)", url):
                if url.startswith("http:"):
                    errors.append(f"{f}: insecure http:// link {url}")
                continue
            if url.startswith("/"):
                errors.append(f"{f}: root-relative path breaks project-site hosting: {url}")
                continue
            path, _, anchor = url.partition("#")
            path = path.split("?")[0]
            target = posixpath.normpath(posixpath.join(base_dir, path)) if path else f
            if target.startswith(".."):
                errors.append(f"{f}: link leaves the site: {url}")
                continue
            if path and not (ROOT / target).exists() and target not in GENERATED:
                errors.append(f"{f}: broken {attr} -> {url}")
                continue
            if anchor and target.endswith(".html"):
                if target not in ids_per_file:
                    ids_per_file[target] = set(re.findall(r'\sid="([^"]+)"', (ROOT / target).read_text(encoding="utf-8")))
                if anchor not in ids_per_file[target]:
                    errors.append(f"{f}: missing anchor #{anchor} in {target}")


def check_structure(lang: str, file: str, text: str, english: str) -> None:
    """A translated page must keep the ids, form values and citations of the English page."""
    def ids(t):
        return set(re.findall(r'\sid="([^"]+)"', t))

    def values(t):
        return sorted(re.findall(r'<input[^>]*\svalue="([^"]+)"', t))

    def cites(t):
        return sorted(set(re.findall(r'sources\.html#src-([a-z0-9-]+)', t)))

    rel = page_path(lang, file)
    missing = ids(english) - ids(text)
    if missing:
        warnings.append(f"{rel}: outdated? ids missing compared to English: {', '.join(sorted(missing)[:8])}")
    if values(english) != values(text):
        warnings.append(f"{rel}: outdated? form input values differ from English")
    if cites(english) != cites(text):
        warnings.append(f"{rel}: outdated? cited sources differ from English: {sorted(set(cites(english)) ^ set(cites(text)))}")


# --------------------------------------------------------------------------- main
def mark_toc(text: str) -> str:
    """Mark pages that get the "on this page" contents column (main.js builds it from the same rules: the
    page's ul.toc, or else the h2 headings in sections with an id; three or more entries). The attribute lets the
    CSS reserve the column from the first paint, so the page does not shift sideways once the script runs."""
    ids = set(re.findall(r'\sid="([^"]+)"', text))
    m = re.search(r'<ul class="toc"[^>]*>(.*?)</ul>', text, re.S)
    if m:
        n = sum(1 for i in re.findall(r'href="#([^"]+)"', m.group(1)) if i in ids)
    else:
        main = text[text.find("<main"):text.find("</main>")] if "<main" in text else ""
        n = 0
        for h in re.finditer(r'<h2\b([^>]*)>', main):
            if re.search(r'\sid="', h.group(1)):
                n += 1
                continue
            sec = list(re.finditer(r'<section\b([^>]*)>', main[:h.start()]))
            if sec and re.search(r'\sid="', sec[-1].group(1)):
                n += 1
    text = re.sub(r'<body(?: data-toc)?>', '<body data-toc>' if n >= 3 else '<body>', text, count=1)
    return text


def main() -> int:
    check_only = "--check" in sys.argv
    config = load_json("site.config.json") or {}
    site_url = config.get("siteUrl", "https://USERNAME.github.io/REPOSITORY/")
    adsense_client = config.get("adsenseClient", "")
    ads_cfg = config.get("ads") or {}
    if ads_cfg.get("enabled"):
        missing = [s for s in AD_SLOTS if not (ads_cfg.get("slots") or {}).get(s)]
        if missing:
            warnings.append(f"site.config.json: ad slot id missing for {', '.join(missing)} — placeholders shown, do not publish")
    csp = csp_for(config)
    if not site_url.endswith("/"):
        site_url += "/"
    repo_url = config.get("repositoryUrl", "https://github.com/")

    cdata = load_json("data/companies.json")
    companies = validate_companies(cdata)
    watchlist = (cdata or {}).get("watchlist", [])
    sources = validate_sources(load_json("data/sources.json"))
    source_ids = {s["id"] for s in sources if "id" in s}
    SOURCE_BY_ID.update({s["id"]: s for s in sources if "id" in s})

    ui_en = load_ui(DEFAULT_LANG, None)
    if not ui_en:
        print("ERRORS:\n  - i18n/en/ui.json is required")
        return 1
    check_vocabulary(ui_en, companies, watchlist, sources)
    langs = [l for l in LANGUAGES if l[0] == DEFAULT_LANG or (ROOT / l[0]).is_dir()]
    seo = load_json("i18n/seo.json") or {}
    global COMPANY_COUNT, COMPANIES, ORG
    COMPANY_COUNT = len(companies)
    COMPANIES = companies
    known = {c["id"] for c in companies}
    for ch in CHANGES:
        if ch.get("type") not in ("added", "removed", "updated", "classification", "watchlist", "review", "procurement", "correction", "launch"):
            errors.append(f"data/changes.json: unknown type '{ch.get('type')}' ({ch.get('date')})")
        if ch.get("type") in ("added", "updated", "classification"):
            for i in ch.get("companies", []):
                if i not in known:
                    errors.append(f"data/changes.json: unknown company id '{i}' ({ch.get('date')})")
    for g in GUIDES:
        for i in g["companies"]:
            if i not in known:
                errors.append(f"data/guides.json: {g['file']} lists unknown company id '{i}'")
    GENERATED.update(api_files(site_url, companies, watchlist, sources, (cdata or {}).get("meta") or {}))
    ORG = {"email": config.get("contactEmail", ""), "sameAs": [repo_url] if repo_url.startswith("https://github.com/") and repo_url != "https://github.com/" else []}

    dates: dict = load_json(DATES_FILE, required=False) or {}
    today = date.today().isoformat()
    updates = (load_json(UPDATES_FILE) or {}).get("updates", [])
    for u in sorted(updates, key=lambda x: x.get("date", "")):
        for f in re.findall(r'href="([a-z0-9-]+\.html)', (u.get("text") or {}).get(DEFAULT_LANG, "")):
            PUBLISHED.setdefault(f, u["date"])
    PUBLISHED.update({d["file"]: d["date"] for d in DEEP_DIVES})

    outputs: dict[str, str] = {}
    uis: dict[str, dict] = {}
    for lang, *_ in langs:
        ui = ui_en if lang == DEFAULT_LANG else load_ui(lang, ui_en)
        if not ui:
            continue
        uis[lang] = ui
        if not (ROOT / "assets/js/i18n" / f"{lang}.js").exists():
            warnings.append(f"assets/js/i18n/{lang}.js: missing (English tool texts used)")
        prefix = "" if lang == DEFAULT_LANG else "../"
        files = [p[0] for p in PAGES] + (EXTRA_PAGES if lang == DEFAULT_LANG else [])
        for f in files:
            rel = page_path(lang, f)
            path = ROOT / rel
            if not path.exists():
                if lang == DEFAULT_LANG:
                    errors.append(f"missing page {rel}")
                else:
                    warnings.append(f"{rel}: not translated yet (the language switcher links to the English page)")
                continue
            text = strip_versions(path.read_text(encoding="utf-8"))
            # One Content Security Policy for every page, defined above.
            text = re.sub(r'(<meta http-equiv="Content-Security-Policy" content=")[^"]*(")', lambda m: m.group(1) + csp + m.group(2), text)
            text = localise_paths(text, lang, prefix)
            text = replace_block(text, "header", header(f, lang, prefix, ui, langs), rel)
            text = apply_third_party(text, prefix, ui, config, f)
            text = number_citations(text, ui["citeLabel"])
            if f == "alternatives.html":
                text = replace_block(text, "filters", render_filters(companies, ui), rel)
                text = replace_block(text, "companies", render_companies(companies, ui, lang), rel)
                text = replace_block(text, "watchlist", render_watchlist(watchlist, ui, lang), rel)
            if f == "sources.html":
                text = replace_block(text, "sources", render_sources(sources, ui, lang), rel)
            if f == "updates.html":
                text = replace_block(text, "updates", render_updates(updates, lang), rel)
            if f == "deep-dives.html":
                text = replace_block(text, "deep-dives", render_deep_dives(seo, ui, lang), rel)
            if f == "changes.html":
                text = replace_block(text, "changes", render_changes(ui, lang), rel)
                text = replace_block(text, "watchlist", render_watchlist(watchlist, ui, lang), rel)
            if f == "open-data.html":
                text = replace_block(text, "badge-companies", render_badge_options(lang), rel)
            if f == "alternatives.html" and "<!-- BEGIN:guides -->" in text:
                text = replace_block(text, "guides", render_guide_cards(seo, lang), rel)
            if f in GUIDE_FILES:
                text = replace_block(text, "guide-companies", render_guide_table(f, ui, lang), rel)
                text = replace_block(text, "guide-more", render_guide_cards(seo, lang, exclude=f), rel)
            text = re.sub(r"<!-- COUNT:companies -->\d*<!-- /COUNT -->", f"<!-- COUNT:companies -->{len(companies)}<!-- /COUNT -->", text)
            text = re.sub(r"<!-- COUNT:sources -->\d*<!-- /COUNT -->", f"<!-- COUNT:sources -->{len(sources)}<!-- /COUNT -->", text)
            # Last updated: keep the stored date while the page content is unchanged.
            updated = ""
            if f not in EXTRA_PAGES:
                h = content_hash(text)
                if (dates.get(rel) or {}).get("hash") != h:
                    dates[rel] = {"hash": h, "date": today}
                updated = dates[rel]["date"]
            sa_domain = site_url.split("://", 1)[-1].split("/", 1)[0] if config.get("simpleAnalytics") else ""
            ftr = footer(ui, config.get("kofi", ""), bool(ads_cfg.get("enabled") and adsense_client), sa_domain)
            text = replace_block(text, "footer", (page_meta(ui, lang, updated) if updated else "") + ftr, rel)
            if f == "404.html":
                base_path = "/" + site_url.split("://", 1)[-1].split("/", 1)[-1] if "/" in site_url.split("://", 1)[-1] else "/"
                text = re.sub(r'<base href="[^"]*">', f'<base href="{base_path}">', text)
            else:
                text = apply_site_url(text, f, lang, site_url, langs)
                text = feed_link(text, lang, ui, site_url)
                text = apply_adsense(text, adsense_client)
                text, title, desc = apply_seo(text, f, lang, seo, rel)
                text = structured_data(text, f, lang, title, desc, site_url, ui, langs,
                                       (cdata or {}).get("meta") if f == "alternatives.html" else None, updated)
            text = re.sub(r'(<a class="repo-link" href=")[^"]*(")', lambda m: m.group(1) + repo_url + m.group(2), text)
            if lang != DEFAULT_LANG:
                # Links to pages that are not translated (yet) go to the English page.
                for other, _ in PAGES:
                    if not exists(lang, other):
                        text = re.sub(rf'(\shref="){re.escape(other)}(?=["#?])', rf"\g<1>{prefix}{other}", text)
            text = mark_toc(text)
            outputs[rel] = add_versions(text)
            for cid in re.findall(r'sources\.html#src-([a-z0-9-]+)', text):
                if cid not in source_ids:
                    errors.append(f"{rel}: citation to unknown source id '{cid}'")

    for lang, *_ in langs:
        if lang == DEFAULT_LANG:
            continue
        for f, _ in PAGES:
            rel = page_path(lang, f)
            if rel in outputs and f in outputs:
                check_structure(lang, f, outputs[rel], outputs[f])

    check_links(outputs, source_ids)

    stale = []
    for f, text in outputs.items():
        if (ROOT / f).read_text(encoding="utf-8") != text:
            stale.append(f)
    dates = {k: dates[k] for k in sorted(dates) if k in outputs}
    gen = {"sitemap.xml": sitemap(site_url, langs, dates), "robots.txt": robots(site_url)}
    gen[DATES_FILE] = json.dumps(dates, ensure_ascii=False, indent=1) + "\n"
    cmeta = (cdata or {}).get("meta") or {}
    gen["llms.txt"] = llms_txt(site_url, repo_url, companies, sources, cmeta, ui_en, seo, langs)
    gen["llms-full.txt"] = llms_full_txt(site_url, companies, watchlist, sources, cmeta, ui_en, langs)
    gen.update(api_files(site_url, companies, watchlist, sources, cmeta))
    for lang, *_ in langs:
        ui = uis.get(lang, ui_en)
        pre = "" if lang == DEFAULT_LANG else f"{lang}/"
        gen[pre + "feed.xml"] = rss(site_url, lang, ui, updates)
        gen[pre + "search-index.json"] = search_index(outputs, lang, companies, ui)
    if config.get("indexNowKey"):
        gen[config["indexNowKey"] + ".txt"] = config["indexNowKey"]
    if adsense_client:
        gen["ads.txt"] = ads_txt(adsense_client)
    for f, text in gen.items():
        existing = (ROOT / f).read_text(encoding="utf-8") if (ROOT / f).exists() else ""
        if existing != text:
            stale.append(f)

    summary = (f"{len(langs)} languages ({', '.join(l[0] for l in langs)}), {len(companies)} companies, "
               f"{len(watchlist)} watchlist entries, {len(sources)} sources")
    if warnings:
        print(f"WARNINGS ({len(warnings)}) — the build still works; English is used where a translation is missing:")
        for w in warnings:
            print("  -", w)
    if errors:
        print("ERRORS:")
        for e in errors:
            print("  -", e)
        return 1
    if check_only:
        if stale:
            print("Generated files are out of date. Run: python tools/build.py")
            for f in stale:
                print("  -", f)
            return 1
        print(f"OK — {summary}, all links valid.")
        return 0

    for f, text in outputs.items():
        (ROOT / f).write_text(text, encoding="utf-8", newline="\n")
    for f, text in gen.items():
        if f in stale:
            (ROOT / f).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / f).write_text(text, encoding="utf-8", newline="\n")
    print(f"Built {len(outputs)} pages — {summary}. All links valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
