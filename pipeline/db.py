import json
import sqlite3
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    country TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    country TEXT NOT NULL,
    source_id INTEGER NOT NULL,
    url_hash TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL,
    title TEXT,
    fetched_at TEXT NOT NULL,
    raw_text TEXT,
    status TEXT NOT NULL,
    FOREIGN KEY (source_id) REFERENCES sources(id)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER NOT NULL,
    country TEXT NOT NULL,
    domain TEXT NOT NULL,
    summary TEXT NOT NULL,
    entities TEXT NOT NULL,
    significance INTEGER NOT NULL,
    extracted_at TEXT NOT NULL,
    FOREIGN KEY (article_id) REFERENCES articles(id)
);

CREATE TABLE IF NOT EXISTS profile_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    country TEXT NOT NULL,
    domain TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    generated_at TEXT NOT NULL
);
"""


def get_connection(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    return conn


def upsert_source(conn: sqlite3.Connection, country: str, url: str, source_type: str) -> int:
    conn.execute(
        """
        INSERT INTO sources (country, url, type, active)
        VALUES (?, ?, ?, 1)
        ON CONFLICT(url) DO UPDATE SET country = excluded.country, type = excluded.type, active = 1
        """,
        (country, url, source_type),
    )
    conn.commit()
    row = conn.execute("SELECT id FROM sources WHERE url = ?", (url,)).fetchone()
    return row["id"]


def get_active_sources(conn: sqlite3.Connection, country: str) -> list[dict]:
    rows = conn.execute(
        "SELECT id, country, url, type FROM sources WHERE country = ? AND active = 1",
        (country,),
    ).fetchall()
    return [dict(row) for row in rows]


def article_exists(conn: sqlite3.Connection, url_hash: str) -> bool:
    row = conn.execute("SELECT 1 FROM articles WHERE url_hash = ?", (url_hash,)).fetchone()
    return row is not None


def insert_article(
    conn: sqlite3.Connection,
    country: str,
    source_id: int,
    url_hash: str,
    url: str,
    title: str,
    fetched_at: str,
    raw_text: str,
    status: str,
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO articles (country, source_id, url_hash, url, title, fetched_at, raw_text, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (country, source_id, url_hash, url, title, fetched_at, raw_text, status),
    )
    conn.commit()
    return cursor.lastrowid


def update_article_status(conn: sqlite3.Connection, article_id: int, status: str) -> None:
    conn.execute("UPDATE articles SET status = ? WHERE id = ?", (status, article_id))
    conn.commit()


def insert_event(
    conn: sqlite3.Connection,
    article_id: int,
    country: str,
    domain: str,
    summary: str,
    entities: list[str],
    significance: int,
    extracted_at: str,
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO events (article_id, country, domain, summary, entities, significance, extracted_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (article_id, country, domain, summary, json.dumps(entities), significance, extracted_at),
    )
    conn.commit()
    return cursor.lastrowid


def get_events_since(conn: sqlite3.Connection, country: str, domain: str, since_iso: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, article_id, country, domain, summary, entities, significance, extracted_at
        FROM events
        WHERE country = ? AND domain = ? AND extracted_at > ?
        ORDER BY extracted_at ASC
        """,
        (country, domain, since_iso),
    ).fetchall()
    return [dict(row) for row in rows]


def get_latest_profile_snapshot(conn: sqlite3.Connection, country: str, domain: str) -> dict | None:
    row = conn.execute(
        """
        SELECT id, country, domain, summary_text, generated_at
        FROM profile_snapshots
        WHERE country = ? AND domain = ?
        ORDER BY generated_at DESC
        LIMIT 1
        """,
        (country, domain),
    ).fetchone()
    return dict(row) if row else None


def insert_profile_snapshot(
    conn: sqlite3.Connection, country: str, domain: str, summary_text: str, generated_at: str
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO profile_snapshots (country, domain, summary_text, generated_at)
        VALUES (?, ?, ?, ?)
        """,
        (country, domain, summary_text, generated_at),
    )
    conn.commit()
    return cursor.lastrowid


def get_countries(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute("SELECT DISTINCT country FROM sources ORDER BY country").fetchall()
    return [row["country"] for row in rows]
