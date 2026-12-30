#!/usr/bin/env python3
"""
EU Tech Compass — periodic review of the company database (development only, no dependencies).

Produces a work list:
  1. companies and watchlist entries whose "lastVerified" date is older than N months;
  2. company websites and source links that no longer work;
  3. websites that now redirect to a different domain — often a sign of an acquisition or rebrand;
  4. certifications whose "validUntil" date has passed or is less than 60 days away, and procurement fields
     not checked for N months;
  5. data processing agreements and sub-processor lists whose content changed since the last run
     (needs --state FILE, which keeps a fingerprint per document);
  6. watches (data/watches.json): facts checked automatically on a web page or API, such as a DPF
     certification, the owner in a company register or a pending acquisition. A watch that fires
     reports what to do.

Usage
  python tools/review.py                      # full review (checks ~400 links, takes a minute or two)
  python tools/review.py --no-links           # only the "last verified" dates
  python tools/review.py --months 6           # stricter age limit (default: 12)
  python tools/review.py --markdown review.md # also write the work list as Markdown (e.g. to paste into an issue)
  python tools/review.py --live https://eu-techcompass.eu/ --json out.json
                                              # check the published data (API) instead of the local files,
                                              # and write the result as JSON (used by the weekly scheduled check)
  python tools/review.py --state state.json   # also report changed DPAs and sub-processor lists
  python tools/review.py --mark-verified ID [ID ...]
                                              # set lastVerified to today for companies you re-checked

The script never changes data unless you use --mark-verified.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import ssl
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
COMPANIES = ROOT / "data" / "companies.json"
SOURCES = ROOT / "data" / "sources.json"
# Time-bound checks ("after this date, check that"), e.g. a certification that must be renewed by a date.
REMINDERS = ROOT / "data" / "reminders.json"
# Facts that are checked automatically every week (see check_watches).
WATCHES = ROOT / "data" / "watches.json"
# Report certifications that expire within this many days.
EXPIRY_WARNING_DAYS = 60
# A generic, non-identifying client name. Some sites still block automated requests (403/429);
# those are reported separately as "check by hand", not as broken.
USER_AGENT = "Mozilla/5.0 (compatible; EUTechCompass-LinkCheck/1.0)"
TIMEOUT = 20
# Second try for sites that refuse unknown clients (see check_url).
BROWSER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_live(site: str) -> tuple[dict, dict, dict]:
    """The published data, from the open data API (and data/reminders.json) of the live site."""
    site = site.rstrip("/") + "/"
    companies = fetch_json(site + "api/v1/companies.json")["companies"]
    watchlist = fetch_json(site + "api/v1/watchlist.json")["watchlist"]
    sources = fetch_json(site + "api/v1/sources.json")["sources"]
    try:
        reminders = fetch_json(site + "data/reminders.json")
    except (urllib.error.URLError, ValueError):
        reminders = {"reminders": []}
    try:
        reminders["watches"] = fetch_json(site + "data/watches.json").get("watches", [])
    except (urllib.error.URLError, ValueError):
        reminders["watches"] = []
    return {"companies": companies, "watchlist": watchlist}, {"sources": sources}, reminders


def due_reminders(rdata: dict) -> list[dict]:
    today = date.today().isoformat()
    return sorted((r for r in rdata.get("reminders", []) if r.get("due", "9999") <= today), key=lambda r: r["due"])


def save_companies(data: dict) -> None:
    COMPANIES.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def months_between(earlier: date, later: date) -> int:
    return (later.year - earlier.year) * 12 + later.month - earlier.month - (1 if later.day < earlier.day else 0)


# --------------------------------------------------------------------------- age check
def stale_entries(cdata: dict, months: int) -> list[tuple[str, str, str, int]]:
    today = date.today()
    out = []
    for kind, items, key in (("company", cdata["companies"], "id"), ("watchlist", cdata["watchlist"], "name")):
        for item in items:
            raw = str(item.get("lastVerified", ""))
            try:
                verified = date.fromisoformat(raw)
            except ValueError:
                out.append((kind, item.get(key, "?"), raw or "missing", 999))
                continue
            age = months_between(verified, today)
            if age >= months:
                out.append((kind, item.get(key, "?"), raw, age))
    return sorted(out, key=lambda x: -x[3])


# --------------------------------------------------------------------------- link check
def domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def base_domain(host: str) -> str:
    parts = host.split(".")
    # Good enough for a hint: example.co.uk -> example.co.uk, sub.example.com -> example.com
    return ".".join(parts[-3:]) if len(parts) > 2 and len(parts[-2]) <= 3 else ".".join(parts[-2:])


def check_url(url: str) -> tuple[str, int | None, str]:
    """Return (status, http_code, final_url). status: ok | broken | blocked | error.
    Some sites answer scripts with 404/400/500 or a bot-protection page while browsers get the document,
    so a failure is retried once with a browser-like client before it counts as broken."""
    status, code, final = _check_url(url, USER_AGENT)
    if status in ("broken", "error"):
        s2, c2, f2 = _check_url(url, BROWSER_AGENT)
        if s2 == "ok":
            return s2, c2, f2
        if "cookie-check" in f2 or "cookie-check" in final:
            return "blocked", c2 or code, url
    return status, code, final


def _check_url(url: str, agent: str) -> tuple[str, int | None, str]:
    ctx = ssl.create_default_context()
    last_error = ""
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": agent, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as resp:
                return "ok", resp.status, resp.geturl()
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (400, 403, 404, 405, 406, 410, 429, 500, 501, 503):
                continue  # many servers reject HEAD; retry with GET
            if e.code in (401, 403, 429, 451, 503):
                return "blocked", e.code, url
            return "broken", e.code, e.geturl() or url
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, ConnectionError, OSError) as e:
            last_error = str(getattr(e, "reason", e))
            if "CERTIFICATE_VERIFY_FAILED" in last_error or isinstance(getattr(e, "reason", None), ssl.SSLError):
                # Usually a missing intermediate certificate in Python's trust store, not a dead site.
                return "unverified", None, "certificate could not be verified"
            if method == "HEAD":
                continue
    return "error", None, last_error


def collect_links(cdata: dict, sdata: dict) -> dict[str, list[str]]:
    """url -> list of places where it is used."""
    links: dict[str, list[str]] = {}
    for c in cdata["companies"]:
        links.setdefault(c["website"], []).append(f"website of {c['id']}")
        for u in c.get("sources", []):
            links.setdefault(u, []).append(f"source of {c['id']}")
        for k, ck in (c.get("checks") or {}).items():
            if ck.get("source"):
                links.setdefault(ck["source"], []).append(f"{k} check of {c['id']}")
        pr = c.get("procurement") or {}
        for cert in pr.get("certifications", []):
            links.setdefault(cert["source"], []).append(f"certification {cert['name']} of {c['id']}")
        for k in ("dpa", "sccs", "subprocessors", "exit"):
            if (pr.get(k) or {}).get("source"):
                links.setdefault(pr[k]["source"], []).append(f"procurement {k} of {c['id']}")
    for w in cdata["watchlist"]:
        links.setdefault(w["source"], []).append(f"watchlist: {w['name']}")
    for s in sdata["sources"]:
        links.setdefault(s["url"], []).append(f"sources.json: {s['id']}")
    return links


def run_link_check(cdata: dict, sdata: dict, workers: int) -> dict[str, list]:
    links = collect_links(cdata, sdata)
    websites = {c["website"] for c in cdata["companies"]}
    result = {"broken": [], "blocked": [], "moved": []}  # "blocked" also holds unverifiable certificates
    print(f"Checking {len(links)} links…", file=sys.stderr)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(check_url, u): u for u in links}
        for i, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            url = futures[fut]
            status, code, final = fut.result()
            where = ", ".join(links[url])
            if status in ("broken", "error"):
                result["broken"].append((url, code or final, where))
            elif status == "blocked":
                result["blocked"].append((url, f"HTTP {code}", where))
            elif status == "unverified":
                result["blocked"].append((url, final, where))
            elif url in websites and base_domain(domain(final)) != base_domain(domain(url)):
                result["moved"].append((url, final, where))
            if i % 50 == 0:
                print(f"  {i}/{len(links)}", file=sys.stderr)
    for k in result:
        result[k].sort()
    return result


# --------------------------------------------------------------------------- procurement checks
def certificate_dates(cdata: dict, months: int) -> dict[str, list]:
    """Certifications past or near their validUntil date, and procurement fields not checked for `months`."""
    today = date.today()
    soon = (today + timedelta(days=EXPIRY_WARNING_DAYS)).isoformat()
    out = {"expired": [], "expiring": [], "stale_procurement": []}
    for c in cdata["companies"]:
        pr = c.get("procurement")
        if not pr:
            continue
        for cert in pr.get("certifications", []):
            until = cert.get("validUntil")
            if not until:
                continue
            if until < today.isoformat():
                out["expired"].append((c["id"], cert["name"], until))
            elif until <= soon:
                out["expiring"].append((c["id"], cert["name"], until))
        try:
            if months_between(date.fromisoformat(pr.get("checked", "")), today) >= months:
                out["stale_procurement"].append((c["id"], pr.get("checked", "")))
        except ValueError:
            out["stale_procurement"].append((c["id"], "invalid"))
    for k in out:
        out[k].sort()
    return out


def fetch_text(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT * 2, context=ssl.create_default_context()) as resp:
        return resp.read(5_000_000), resp.headers.get("Content-Type", "")


def fingerprint(url: str) -> str:
    """A hash of a document's content: the bytes of a PDF, the visible text of a web page (scripts, styles, tags and
    whitespace removed, so that layout changes and session tokens do not count as a change)."""
    body, ctype = fetch_text(url)
    if "pdf" in ctype.lower() or body[:5] == b"%PDF-":
        return hashlib.sha256(body).hexdigest()
    text = body.decode("utf-8", errors="replace")
    text = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def document_changes(cdata: dict, state_file: Path, workers: int) -> list[tuple[str, str]]:
    """Data processing agreements and sub-processor lists whose content changed since the previous run."""
    docs: dict[str, list[str]] = {}
    for c in cdata["companies"]:
        pr = c.get("procurement") or {}
        for k, label in (("dpa", "data processing agreement"), ("subprocessors", "sub-processor list")):
            u = (pr.get(k) or {}).get("source")
            if u and pr[k].get("result") in ("Yes", "On request"):
                docs.setdefault(u, []).append(f"{label} of {c['id']}")
    old = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    new: dict[str, str] = {}
    print(f"Fingerprinting {len(docs)} documents…", file=sys.stderr)

    def one(u: str) -> tuple[str, str | None]:
        try:
            h = fingerprint(u)
            if old.get(u) and h != old[u] and fingerprint(u) != h:
                return u, None  # the page differs between two fetches (rotating content): not a real change
            return u, h
        except Exception:  # unreachable this week: keep the old fingerprint, the link check reports it
            return u, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for u, h in pool.map(one, docs):
            new[u] = h or old.get(u, "")
    state_file.write_text(json.dumps(new, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return sorted((u, ", ".join(docs[u])) for u in docs if old.get(u) and new.get(u) and old[u] != new[u])


def _json_path(obj, path: str):
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def check_watches(watches: list[dict]) -> tuple[list[dict], list[dict]]:
    """Evaluate data/watches.json. Types: "contains" (fires when the text is missing from the page), "absent" (fires
    when the text appears) and "json" (fires when the value at a dotted path differs from "equals").
    Returns (fired, failed): watches whose condition no longer holds, and watches that could not be checked."""
    fired, failed = [], []
    for w in watches:
        try:
            body, _ = fetch_text(w["url"])
            text = body.decode("utf-8", errors="replace")
            if w["type"] == "contains":
                ok = w["text"].lower() in text.lower()
                found = "text not found"
            elif w["type"] == "absent":
                ok = w["text"].lower() not in text.lower()
                found = "text found"
            elif w["type"] == "json":
                value = _json_path(json.loads(text), w["path"])
                ok = str(value) == str(w["equals"])
                found = f"{w['path']} = {value}"
            else:
                raise ValueError(f"unknown watch type {w['type']}")
        except Exception as e:  # noqa: BLE001 - report every failure, never stop the review
            failed.append({"id": w.get("id", "?"), "url": w.get("url", ""), "error": str(e)[:200]})
            continue
        if not ok:
            fired.append({"id": w["id"], "url": w["url"], "found": found, "task": w["task"]})
    return fired, failed


# --------------------------------------------------------------------------- report
def report(stale, links, months: int, reminders: list[dict] | None = None, certs: dict | None = None,
           changed: list | None = None, fired: list | None = None, failed: list | None = None) -> str:
    lines = [f"# EU Tech Compass — review work list ({date.today().isoformat()})", ""]
    if fired:
        lines.append(f"## Watches that fired ({len(fired)})")
        lines.append("")
        lines += [f"- [ ] `{w['id']}` ({w['found']}): {w['task']} — {w['url']}" for w in fired]
        lines.append("")
    if failed:
        lines.append(f"## Watches that could not be checked ({len(failed)})")
        lines.append("")
        lines += [f"- [ ] `{w['id']}`: {w['error']} — {w['url']}" for w in failed]
        lines.append("")
    if certs and (certs["expired"] or certs["expiring"]):
        lines.append(f"## Certifications expired or expiring within {EXPIRY_WARNING_DAYS} days "
                     f"({len(certs['expired']) + len(certs['expiring'])})")
        lines.append("")
        lines.append("Look for the renewed certificate; update validUntil and the source, or remove the certification.")
        lines.append("")
        lines += [f"- [ ] `{cid}` {name}: expired {until}" for cid, name, until in certs["expired"]]
        lines += [f"- [ ] `{cid}` {name}: expires {until}" for cid, name, until in certs["expiring"]]
        lines.append("")
    if changed:
        lines.append(f"## Contract documents changed since the last run ({len(changed)})")
        lines.append("")
        lines.append("Read what changed (new sub-processors, transfers outside the EEA, deletion periods) and update the "
                     "procurement fields if needed.")
        lines.append("")
        lines += [f"- [ ] {where}: {url}" for url, where in changed]
        lines.append("")
    if certs and certs["stale_procurement"]:
        lines.append(f"## Procurement fields not checked in the last {months} months ({len(certs['stale_procurement'])})")
        lines.append("")
        lines += [f"- [ ] `{cid}` — checked {when}" for cid, when in certs["stale_procurement"]]
        lines.append("")
    if reminders:
        lines.append(f"## Reminders due ({len(reminders)})")
        lines.append("")
        lines += [f"- [ ] since {r['due']}: {r['task']}" for r in reminders]
        lines.append("")
    lines.append(f"## Not verified in the last {months} months ({len(stale)})")
    lines.append("")
    if stale:
        lines.append("Re-check ownership, headquarters, products and links; then update the entry and run "
                     "`python tools/review.py --mark-verified <id>`.")
        lines.append("")
        lines += [f"- [ ] {kind} `{name}` — last verified {when} ({age} months ago)" if age != 999
                  else f"- [ ] {kind} `{name}` — invalid lastVerified: {when}" for kind, name, when, age in stale]
    else:
        lines.append("Nothing to do.")
    lines.append("")
    if links is not None:
        lines.append(f"## Website now redirects to another domain ({len(links['moved'])})")
        lines.append("")
        lines.append("Often a sign of an acquisition, merger or rebrand. Check the ownership.")
        lines.append("")
        lines += [f"- [ ] {where}: {url} → {final}" for url, final, where in links["moved"]] or ["Nothing to do."]
        lines.append("")
        lines.append(f"## Broken links ({len(links['broken'])})")
        lines.append("")
        lines += [f"- [ ] {where}: {url} ({code})" for url, code, where in links["broken"]] or ["Nothing to do."]
        lines.append("")
        lines.append(f"## Blocked automated check — open by hand ({len(links['blocked'])})")
        lines.append("")
        lines.append("These sites refuse automated requests, or their certificate could not be verified by Python. "
                     "They usually work fine in a browser.")
        lines.append("")
        lines += [f"- [ ] {where}: {url} ({code})" for url, code, where in links["blocked"]] or ["None."]
        lines.append("")
    return "\n".join(lines)


def mark_verified(ids: list[str]) -> int:
    data = load(COMPANIES)
    today = date.today().isoformat()
    known = {c["id"]: c for c in data["companies"]}
    names = {w["name"]: w for w in data["watchlist"]}
    unknown = []
    for i in ids:
        target = known.get(i) or names.get(i)
        if target is None:
            unknown.append(i)
            continue
        target["lastVerified"] = today
        print(f"{i}: lastVerified = {today}")
    if unknown:
        print("Unknown id(s), nothing changed for: " + ", ".join(unknown), file=sys.stderr)
    data["meta"]["lastUpdated"] = today
    save_companies(data)
    print("Now run: python tools/build.py")
    return 1 if unknown else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Review the EU Tech Compass company database.")
    ap.add_argument("--months", type=int, default=12, help="age limit for lastVerified (default 12)")
    ap.add_argument("--no-links", action="store_true", help="skip the link check")
    ap.add_argument("--markdown", metavar="FILE", help="also write the work list to this Markdown file")
    ap.add_argument("--workers", type=int, default=12, help="parallel link checks (default 12)")
    ap.add_argument("--live", metavar="SITE_URL", help="check the published data of this site (its API) instead of the local files")
    ap.add_argument("--json", metavar="FILE", help="also write the result as JSON")
    ap.add_argument("--state", metavar="FILE", help="fingerprints of contract documents from the previous run; "
                    "enables the report of changed data processing agreements and sub-processor lists")
    ap.add_argument("--mark-verified", nargs="+", metavar="ID", help="set lastVerified to today for these company ids or watchlist names")
    args = ap.parse_args()

    if args.mark_verified:
        return mark_verified(args.mark_verified)

    if args.live:
        cdata, sdata, rdata = load_live(args.live)
    else:
        cdata, sdata = load(COMPANIES), load(SOURCES)
        rdata = load(REMINDERS) if REMINDERS.exists() else {"reminders": []}
        rdata["watches"] = load(WATCHES).get("watches", []) if WATCHES.exists() else []
    stale = stale_entries(cdata, args.months)
    reminders = due_reminders(rdata)
    certs = certificate_dates(cdata, args.months)
    links = None if args.no_links else run_link_check(cdata, sdata, args.workers)
    changed = document_changes(cdata, Path(args.state), args.workers) if args.state and not args.no_links else []
    fired, failed = check_watches(rdata.get("watches", [])) if not args.no_links else ([], [])
    text = report(stale, links, args.months, reminders, certs, changed, fired, failed)
    if args.json:
        result = {"date": date.today().isoformat(), "months": args.months,
                  "reminders": reminders,
                  "stale": [{"kind": k, "name": n, "lastVerified": w, "months": a} for k, n, w, a in stale],
                  "moved": [{"url": u, "final": f, "where": w} for u, f, w in (links or {}).get("moved", [])],
                  "broken": [{"url": u, "code": str(c), "where": w} for u, c, w in (links or {}).get("broken", [])],
                  "blocked": [{"url": u, "code": str(c), "where": w} for u, c, w in (links or {}).get("blocked", [])],
                  "watches": fired, "watchErrors": failed,
                  "expired": [{"id": i, "name": n, "validUntil": u} for i, n, u in certs["expired"]],
                  "expiring": [{"id": i, "name": n, "validUntil": u} for i, n, u in certs["expiring"]],
                  "changedDocuments": [{"url": u, "where": w} for u, w in changed],
                  "staleProcurement": [{"id": i, "checked": d} for i, d in certs["stale_procurement"]]}
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(text)
    if args.markdown:
        Path(args.markdown).write_text(text + "\n", encoding="utf-8")
        print(f"Written to {args.markdown}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
