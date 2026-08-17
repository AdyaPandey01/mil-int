import hashlib

import feedparser
import httpx
import trafilatura

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def parse_rss_feed(feed_text: str) -> list[dict]:
    parsed = feedparser.parse(feed_text)
    items = []
    for entry in parsed.entries:
        items.append({
            "url": entry.get("link", ""),
            "title": entry.get("title", ""),
            "published": entry.get("published", ""),
        })
    return items


def fetch_rss_items(feed_url: str, timeout: float = 15.0) -> list[dict]:
    response = httpx.get(feed_url, timeout=timeout, follow_redirects=True, headers=HEADERS)
    response.raise_for_status()
    return parse_rss_feed(response.text)


def extract_article_text(url: str, timeout: float = 15.0) -> str | None:
    response = httpx.get(url, timeout=timeout, follow_redirects=True, headers=HEADERS)
    response.raise_for_status()
    return trafilatura.extract(response.text)
