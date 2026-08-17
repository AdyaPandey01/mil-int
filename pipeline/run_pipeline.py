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


def run_pipeline(country: str, sources_path: str) -> None:
    conn = db.get_connection(DB_PATH)
    client = Anthropic()

    config = sources.load_sources(sources_path)
    sources.sync_sources(conn, config)

    for source in db.get_active_sources(conn, country):
        try:
            if source["type"] == "rss":
                items = fetch.fetch_rss_items(source["url"])
            elif source["type"] == "html":
                items = [{"url": source["url"], "title": "", "published": ""}]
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

            result = classify_with_retry(client, text)
            if result is None:
                db.update_article_status(conn, article_id, "failed")
                continue

            db.insert_event(
                conn, article_id, country, result["domain"], result["summary"],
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
