import yaml

from pipeline import db


def load_sources(yaml_path: str) -> dict:
    with open(yaml_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def sync_sources(conn, config: dict) -> None:
    country = config["country"]
    for entry in config["sources"]:
        db.upsert_source(conn, country, entry["url"], entry["type"])
