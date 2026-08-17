import argparse
import datetime
import os

from anthropic import Anthropic
from dotenv import load_dotenv

from pipeline import db, resynthesize

load_dotenv()

DB_PATH = os.environ.get("MIL_INT_DB_PATH", "data/mil_int.db")


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def run_resynthesize(country: str) -> None:
    conn = db.get_connection(DB_PATH)
    client = Anthropic()

    for domain in resynthesize.DOMAINS:
        prior = db.get_latest_profile_snapshot(conn, country, domain)
        since = prior["generated_at"] if prior else "0000-00-00T00:00:00"
        new_events = db.get_events_since(conn, country, domain, since)

        if not new_events:
            continue

        prior_text = prior["summary_text"] if prior else None
        updated_text = resynthesize.resynthesize_profile(client, country, domain, prior_text, new_events)
        db.insert_profile_snapshot(conn, country, domain, updated_text, now_iso())


def main() -> None:
    parser = argparse.ArgumentParser(description="Resynthesize country profile summaries from new events.")
    parser.add_argument("--country", required=True, help="Country key.")
    args = parser.parse_args()
    run_resynthesize(args.country)


if __name__ == "__main__":
    main()
