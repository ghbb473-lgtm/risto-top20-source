import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://ristoanime.cc/"
OUT_FILE = "risto_top20.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Android 14; Mobile; rv:120.0) Gecko/120.0 Firefox/120.0",
    "Referer": BASE_URL,
}

def get_soup(url):
    r = requests.get(url, headers=HEADERS, timeout=25)
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")

def get_top_20_anime(limit=20):
    soup = get_soup(BASE_URL)
    items = []
    seen_urls = set()

    for a in soup.select("a[href]"):
        url = urljoin(BASE_URL, a["href"])
        if not url.startswith(BASE_URL) or url in seen_urls:
            continue
        if any(x in url for x in ("/?s=", "/category/", "/tag/", "/watch")):
            continue

        img = a.find("img") or (a.parent.find("img") if a.parent else None)
        if not img:
            continue

        src = img.get("data-src") or img.get("data-lazy-src") or img.get("src")
        title = (a.get("title") or img.get("alt") or a.get_text(" ", strip=True)).strip()
        if not title or len(title) < 2:
            continue

        seen_urls.add(url)
        items.append({
            "title": title,
            "url": url,
            "poster": urljoin(BASE_URL, src) if src else "",
        })
        if len(items) >= limit:
            break

    for item in items:
        try:
            ds = get_soup(item["url"])
            h1 = ds.find(["h1", "h2"])
            if h1 and h1.get_text(strip=True):
                item["title"] = h1.get_text(" ", strip=True)

            meta = ds.find("meta", attrs={"name": "description"})
            desc = meta.get("content", "").strip() if meta else ""
            if not desc:
                p = ds.select_one(".story, .synopsis, .description, article p")
                desc = p.get_text(" ", strip=True) if p else ""
            item["description"] = desc

            eps = []
            seen_ep = set()
            for a in ds.select("a[href]"):
                ep_url = urljoin(item["url"], a["href"])
                ep_title = a.get_text(" ", strip=True)
                if ep_url not in seen_ep and re.search(r"(الحلقة|episode|ep\s*\d+|حلقة)", ep_title + " " + ep_url, re.I):
                    seen_ep.add(ep_url)
                    if not ep_url.rstrip("/").endswith("/watch"):
                        ep_url = ep_url.rstrip("/") + "/watch/"
                    eps.append({"title": ep_title or "حلقة", "watch_url": ep_url})

            item["episodes_count"] = len(eps)
            item["episodes"] = eps
        except Exception:
            item["description"] = ""
            item["episodes_count"] = 0
            item["episodes"] = []

    return items

def main():
    old_map = {}
    if os.path.exists(OUT_FILE):
        try:
            with open(OUT_FILE, "r", encoding="utf-8") as f:
                old_data = json.load(f)
                for x in old_data.get("items", []):
                    if x.get("url"):
                        old_map[x["url"]] = x.get("episodes_count", 0)
        except Exception:
            old_map = {}

    items = get_top_20_anime(limit=20)
    new_anime = []
    new_episodes_anime = []

    for item in items:
        url = item["url"]
        prev_count = old_map.get(url)
        curr_count = item["episodes_count"]

        if prev_count is None:
            item["is_new_anime"] = True
            item["new_episodes_added"] = curr_count
            new_anime.append(item)
        else:
            item["is_new_anime"] = False
            added = max(0, curr_count - prev_count)
            item["new_episodes_added"] = added
            if added > 0:
                new_episodes_anime.append({
                    "title": item["title"],
                    "url": url,
                    "old_episodes_count": prev_count,
                    "new_episodes_count": curr_count,
                    "added": added,
                })

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(items),
        "new_anime_count": len(new_anime),
        "new_episodes_anime_count": len(new_episodes_anime),
        "new_anime": new_anime,
        "new_episodes_anime": new_episodes_anime,
        "items": items,
    }

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"SAVED={len(items)} NEW_ANIME={len(new_anime)} NEW_EP_ANIME={len(new_episodes_anime)}")

if __name__ == "__main__":
    main()
