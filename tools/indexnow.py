"""Tell search engines (Bing, Yandex, Seznam, Naver, ... via IndexNow) which pages changed.

Run after a deploy:  python tools/indexnow.py --before OLD_SITEMAP
Compares the sitemap.xml of this checkout with a sitemap from before the deploy and submits every
URL that is new or has a newer <lastmod>. Bing's index feeds ChatGPT search, Microsoft Copilot and
DuckDuckGo, so this is the fastest way to get new pages in front of AI answer engines.

  python tools/indexnow.py --before old-sitemap.xml   # compare with a saved copy
  python tools/indexnow.py --live                     # compare with the sitemap currently online
                                                       # (run BEFORE deploying)
  python tools/indexnow.py --dry-run ...               # only list the URLs
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "site.config.json").read_text(encoding="utf-8"))
SITE = CONFIG["siteUrl"].rstrip("/") + "/"
KEY = CONFIG.get("indexNowKey", "")


def entries(xml: str) -> dict[str, str]:
    return dict(re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", xml))


def main() -> int:
    args = sys.argv[1:]
    dry = "--dry-run" in args
    if "--live" in args:
        req = urllib.request.Request(SITE + "sitemap.xml", headers={"User-Agent": "eutc-indexnow"})
        old = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
    elif "--before" in args:
        old = Path(args[args.index("--before") + 1]).read_text(encoding="utf-8")
    else:
        print(__doc__)
        return 2
    before, now = entries(old), entries((ROOT / "sitemap.xml").read_text(encoding="utf-8"))
    urls = [u for u, d in now.items() if before.get(u) != d]
    if urls:
        urls += [SITE + "llms.txt", SITE + "llms-full.txt", SITE + "sitemap.xml"]
    print(f"{len(urls)} changed URL(s)")
    for u in urls:
        print("  " + u)
    if dry or not urls:
        return 0
    if not KEY:
        print("site.config.json has no indexNowKey")
        return 1
    host = SITE.split("://", 1)[1].split("/", 1)[0]
    body = json.dumps({"host": host, "key": KEY, "keyLocation": f"{SITE}{KEY}.txt", "urlList": urls[:10000]}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        print(f"IndexNow: HTTP {r.status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
