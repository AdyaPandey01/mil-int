import argparse
import datetime
import logging
import os
import time

from anthropic import Anthropic, APIStatusError
from dotenv import load_dotenv

from pipeline import classify, db, fetch, sources

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_PATH = os.environ.get("MIL_INT_DB_PATH", "data/mil_int.db")
MAX_CLAUDE_RETRIES = 3
REDDIT_USER_AGENT = os.environ.get("REDDIT_USER_AGENT", "mil-int-dashboard/0.1 (personal use)")


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def classify_with_retry(client, article_text: str) -> dict | None:
    for attempt in range(1, MAX_CLAUDE_RETRIES + 1):
        try:
            return classify.classify_article(client, article_text)
        except APIStatusError as exc:
            logger.warning("Claude API error on attempt %d/%d: %s", attempt, MAX_CLAUDE_RETRIES, exc)
            if attempt < MAX_CLAUDE_RETRIES:
                time.sleep(2 ** attempt)
    return None


def classify_sentiment_with_retry(client, post_text: str) -> dict | None:
    for attempt in range(1, MAX_CLAUDE_RETRIES + 1):
        try:
            return classify.classify_sentiment(client, post_text)
        except APIStatusError as exc:
            logger.warning("Claude API error on attempt %d/%d: %s", attempt, MAX_CLAUDE_RETRIES, exc)
            if attempt < MAX_CLAUDE_RETRIES:
                time.sleep(2 ** attempt)
    return None


def get_reddit_token_if_needed(active_sources: list[dict]) -> str | None:
    if not any(s["type"] == "reddit" for s in active_sources):
        return None
    client_id = os.environ.get("REDDIT_CLIENT_ID")
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET")
    if not client_id or not client_secret:
        logger.warning(
            "Reddit sources configured but REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET "
            "are not set; skipping reddit sources."
        )
        return None
    try:
        return fetch.get_reddit_token(client_id, client_secret, REDDIT_USER_AGENT)
    except Exception as exc:
        logger.warning("Failed to get Reddit OAuth token: %s", exc)
        return None


def run_pipeline(country: str, sources_path: str) -> None:
    conn = db.get_connection(DB_PATH)
    client = Anthropic()

    config = sources.load_sources(sources_path)
    sources.sync_sources(conn, config)

    active_sources = db.get_active_sources(conn, country)
    reddit_token = get_reddit_token_if_needed(active_sources)

    for source in active_sources:
        try:
            if source["type"] == "rss":
                items = fetch.fetch_rss_items(source["url"])
            elif source["type"] == "html":
                items = [{"url": source["url"], "title": "", "published": ""}]
            elif source["type"] == "reddit":
                if not reddit_token:
                    continue
                items = fetch.fetch_reddit_posts(source["url"], reddit_token, REDDIT_USER_AGENT)
            else:
                logger.warning("Unknown source type %s for %s", source["type"], source["url"])
                continue
        except Exception as exc:
            logger.warning("Failed to fetch source %s: %s", source["url"], exc)
            continue

        for item in items:
            item_hash = fetch.url_hash(item["url"])
            if db.article_exists(conn, item_hash):
                continue

            if source["type"] == "reddit":
                text = item.get("text")
            else:
                try:
                    text = fetch.extract_article_text(item["url"])
                except Exception as exc:
                    logger.warning("Failed to extract article %s: %s", item["url"], exc)
                    continue

            if not text:
                continue

            article_id = db.insert_article(
                conn, country, source["id"], item_hash, item["url"],
                item.get("title", ""), now_iso(), text, "pending",
            )

            if source["type"] == "reddit":
                result = classify_sentiment_with_retry(client, text)
                domain = "sentiment"
            else:
                result = classify_with_retry(client, text)
                domain = result["domain"] if result else None

            if result is None:
                db.update_article_status(conn, article_id, "failed")
                continue

            db.insert_event(
                conn, article_id, country, domain, result["summary"],
                result["entities"], result["significance"], now_iso(),
            )
            db.update_article_status(conn, article_id, "ok")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch, classify, and store news for a country.")
    parser.add_argument("--country", required=True, help="Country key matching the sources YAML.")
    parser.add_argument("--sources", default=None, help="Path to sources YAML (defaults to sources/<country>.yaml).")
    args = parser.parse_args()
    sources_path = args.sources or f"sources/{args.country}.yaml"
    run_pipeline(args.country, sources_path)


if __name__ == "__main__":
    main()
