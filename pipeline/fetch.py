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


def get_reddit_token(client_id: str, client_secret: str, user_agent: str, timeout: float = 15.0) -> str:
    response = httpx.post(
        "https://www.reddit.com/api/v1/access_token",
        data={"grant_type": "client_credentials"},
        auth=(client_id, client_secret),
        headers={"User-Agent": user_agent},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def fetch_reddit_comments(permalink: str, token: str, user_agent: str, limit: int = 8, timeout: float = 15.0) -> str:
    response = httpx.get(
        f"https://oauth.reddit.com{permalink}",
        headers={"Authorization": f"Bearer {token}", "User-Agent": user_agent},
        params={"limit": limit},
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    comments = []
    if len(data) > 1:
        for child in data[1].get("data", {}).get("children", []):
            body = child.get("data", {}).get("body")
            if body and body not in ("[deleted]", "[removed]"):
                comments.append(body)
    return "\n---\n".join(comments[:limit])


def fetch_reddit_posts(
    subreddit: str,
    token: str,
    user_agent: str,
    limit: int = 10,
    comment_limit: int = 8,
    timeout: float = 15.0,
) -> list[dict]:
    response = httpx.get(
        f"https://oauth.reddit.com/r/{subreddit}/hot",
        headers={"Authorization": f"Bearer {token}", "User-Agent": user_agent},
        params={"limit": limit},
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    posts = []
    for child in data.get("data", {}).get("children", []):
        post = child.get("data", {})
        permalink = post.get("permalink", "")
        title = post.get("title", "")
        selftext = post.get("selftext", "")
        comments = fetch_reddit_comments(permalink, token, user_agent, comment_limit, timeout)
        text = f"Post: {title}\n\n{selftext}\n\nTop comments:\n{comments}"
        posts.append({"url": f"https://www.reddit.com{permalink}", "title": title, "text": text})
    return posts
