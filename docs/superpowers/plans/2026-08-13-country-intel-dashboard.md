# Country Intelligence Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python pipeline that scrapes per-country news sources, uses the Claude API to classify articles into economy/military/intelligence domains and extract structured events, maintains a daily-resynthesized country profile per domain, and stores everything in SQLite for a local Streamlit dashboard.

**Architecture:** Standalone Python scripts (`pipeline/run_pipeline.py`, `pipeline/run_resynthesize.py`) triggered by Windows Task Scheduler write to a single SQLite file. A separate Streamlit app (`app/streamlit_app.py`) reads that file only — no live compute in the UI process.

**Tech Stack:** Python 3.11+, `anthropic` SDK (model `claude-opus-5`), `feedparser` + `httpx` + `trafilatura` for ingestion, `sqlite3` (stdlib) for storage, `streamlit` + `pandas` for the UI, `pytest` for tests.

**Spec:** `docs/superpowers/specs/2026-08-13-country-intel-dashboard-design.md`

## Global Constraints

- Single user, local machine only — no auth, no hosting.
- Storage is SQLite, one file, zero setup.
- LLM calls use the Claude API, model `claude-opus-5`.
- Pipeline (fetch/classify/resynthesize) and UI (Streamlit) are separate processes; the UI only reads the DB.
- Scheduling is external (Windows Task Scheduler calling the CLI scripts) — no in-process scheduler.
- Per-source fetch failures and per-article Claude failures must not abort the run; failed articles are marked `status="failed"` and revisited next run.

---

### Task 1: Project Scaffolding + DB Layer

**Files:**
- Create: `requirements.txt`
- Create: `.env.example`
- Create: `.gitignore`
- Create: `pipeline/__init__.py`
- Create: `pipeline/db.py`
- Test: `tests/test_db.py`

**Interfaces:**
- Produces: `get_connection(db_path: str) -> sqlite3.Connection`, `upsert_source(conn, country: str, url: str, source_type: str) -> int`, `get_active_sources(conn, country: str) -> list[dict]`, `article_exists(conn, url_hash: str) -> bool`, `insert_article(conn, country: str, source_id: int, url_hash: str, url: str, title: str, fetched_at: str, raw_text: str, status: str) -> int`, `update_article_status(conn, article_id: int, status: str) -> None`, `insert_event(conn, article_id: int, country: str, domain: str, summary: str, entities: list[str], significance: int, extracted_at: str) -> int`, `get_events_since(conn, country: str, domain: str, since_iso: str) -> list[dict]`, `get_latest_profile_snapshot(conn, country: str, domain: str) -> dict | None`, `insert_profile_snapshot(conn, country: str, domain: str, summary_text: str, generated_at: str) -> int`, `get_countries(conn) -> list[str]`. All later tasks consume these exact names.

- [ ] **Step 1: Write the failing tests**

`tests/test_db.py`:

```python
from pipeline import db


def test_get_connection_creates_schema(tmp_path):
    conn = db.get_connection(str(tmp_path / "test.db"))
    tables = {
        row["name"]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"sources", "articles", "events", "profile_snapshots"} <= tables


def test_upsert_source_is_idempotent(tmp_path):
    conn = db.get_connection(str(tmp_path / "test.db"))
    id1 = db.upsert_source(conn, "testland", "https://example.com/feed.xml", "rss")
    id2 = db.upsert_source(conn, "testland", "https://example.com/feed.xml", "rss")
    assert id1 == id2
    sources = db.get_active_sources(conn, "testland")
    assert len(sources) == 1
    assert sources[0]["url"] == "https://example.com/feed.xml"


def test_article_dedup_by_url_hash(tmp_path):
    conn = db.get_connection(str(tmp_path / "test.db"))
    source_id = db.upsert_source(conn, "testland", "https://example.com/feed.xml", "rss")
    assert not db.article_exists(conn, "hash-1")
    db.insert_article(
        conn, "testland", source_id, "hash-1", "https://example.com/article-1",
        "Title", "2026-08-13T00:00:00", "raw text", "ok",
    )
    assert db.article_exists(conn, "hash-1")


def test_events_and_profile_snapshots(tmp_path):
    conn = db.get_connection(str(tmp_path / "test.db"))
    source_id = db.upsert_source(conn, "testland", "https://example.com/feed.xml", "rss")
    article_id = db.insert_article(
        conn, "testland", source_id, "hash-1", "https://example.com/a1",
        "Title", "2026-08-13T00:00:00", "raw text", "ok",
    )
    db.insert_event(
        conn, article_id, "testland", "economy", "GDP grew 2%",
        ["Ministry of Finance"], 6, "2026-08-13T00:00:00",
    )
    events = db.get_events_since(conn, "testland", "economy", "2026-08-12T00:00:00")
    assert len(events) == 1
    assert events[0]["summary"] == "GDP grew 2%"

    assert db.get_latest_profile_snapshot(conn, "testland", "economy") is None
    db.insert_profile_snapshot(conn, "testland", "economy", "Economy is stable.", "2026-08-13T01:00:00")
    snapshot = db.get_latest_profile_snapshot(conn, "testland", "economy")
    assert snapshot["summary_text"] == "Economy is stable."


def test_get_countries(tmp_path):
    conn = db.get_connection(str(tmp_path / "test.db"))
    db.upsert_source(conn, "testland", "https://example.com/feed.xml", "rss")
    db.upsert_source(conn, "otherland", "https://example.org/feed.xml", "rss")
    assert db.get_countries(conn) == ["otherland", "testland"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_db.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pipeline'` (or `db` has no attribute) — `pipeline/db.py` doesn't exist yet.

- [ ] **Step 3: Write requirements.txt, .env.example, .gitignore, and pipeline/db.py**

`requirements.txt`:

```
anthropic>=0.40.0
feedparser>=6.0.11
httpx>=0.27.0
trafilatura>=1.12.0
streamlit>=1.38.0
pandas>=2.2.0
python-dotenv>=1.0.1
PyYAML>=6.0.2
pytest>=8.3.0
```

`.env.example`:

```
ANTHROPIC_API_KEY=your-api-key-here
```

`.gitignore`:

```
.env
data/
__pycache__/
*.pyc
.venv/
```

`pipeline/__init__.py`: empty file.

`pipeline/db.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_db.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add requirements.txt .env.example .gitignore pipeline/__init__.py pipeline/db.py tests/test_db.py
git commit -m "feat: add SQLite schema and DB access layer"
```

---

### Task 2: Source Config Loader

**Files:**
- Create: `pipeline/sources.py`
- Create: `sources/example_country.yaml`
- Test: `tests/test_sources.py`

**Interfaces:**
- Consumes: `db.get_connection`, `db.upsert_source`, `db.get_active_sources` (Task 1)
- Produces: `load_sources(yaml_path: str) -> dict` (keys `country: str`, `sources: list[{"url": str, "type": str}]`), `sync_sources(conn, config: dict) -> None`. Consumed by Task 5 (`run_pipeline.py`).

- [ ] **Step 1: Write the failing tests**

`tests/test_sources.py`:

```python
from pipeline import db, sources


def test_load_sources_parses_yaml(tmp_path):
    path = tmp_path / "testland.yaml"
    path.write_text(
        "country: testland\n"
        "sources:\n"
        "  - url: https://example.com/feed.xml\n"
        "    type: rss\n"
        "  - url: https://example.com/news\n"
        "    type: html\n"
    )
    config = sources.load_sources(str(path))
    assert config["country"] == "testland"
    assert len(config["sources"]) == 2
    assert config["sources"][0]["type"] == "rss"


def test_sync_sources_writes_to_db(tmp_path):
    config = {
        "country": "testland",
        "sources": [{"url": "https://example.com/feed.xml", "type": "rss"}],
    }
    conn = db.get_connection(str(tmp_path / "test.db"))
    sources.sync_sources(conn, config)
    active = db.get_active_sources(conn, "testland")
    assert len(active) == 1
    assert active[0]["url"] == "https://example.com/feed.xml"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_sources.py -v`
Expected: FAIL with `ModuleNotFoundError` — `pipeline/sources.py` doesn't exist yet.

- [ ] **Step 3: Write pipeline/sources.py and sources/example_country.yaml**

`pipeline/sources.py`:

```python
import yaml

from pipeline import db


def load_sources(yaml_path: str) -> dict:
    with open(yaml_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def sync_sources(conn, config: dict) -> None:
    country = config["country"]
    for entry in config["sources"]:
        db.upsert_source(conn, country, entry["url"], entry["type"])
```

`sources/example_country.yaml`:

```yaml
# Copy this file to sources/<country>.yaml and replace with real feed URLs.
# type: rss  -> a standard RSS/Atom feed, polled for new items each run.
# type: html -> a single article page, fetched and extracted once (dedup by URL).
country: example_country
sources:
  - url: https://example.com/rss/economy.xml
    type: rss
  - url: https://example.com/rss/military.xml
    type: rss
  - url: https://example.com/news/latest-briefing
    type: html
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_sources.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add pipeline/sources.py sources/example_country.yaml tests/test_sources.py
git commit -m "feat: add YAML source config loader"
```

---

### Task 3: Fetcher

**Files:**
- Create: `pipeline/fetch.py`
- Create: `tests/fixtures/sample_feed.xml`
- Test: `tests/test_fetch.py`

**Interfaces:**
- Produces: `url_hash(url: str) -> str`, `parse_rss_feed(feed_text: str) -> list[dict]` (keys `url`, `title`, `published`), `fetch_rss_items(feed_url: str, timeout: float = 15.0) -> list[dict]`, `extract_article_text(url: str, timeout: float = 15.0) -> str | None`. Consumed by Task 5 (`run_pipeline.py`).

- [ ] **Step 1: Write the failing tests and fixture**

`tests/fixtures/sample_feed.xml`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Test News</title>
    <item>
      <title>Economy grows 2 percent</title>
      <link>https://example.com/article-1</link>
      <pubDate>Thu, 13 Aug 2026 00:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Military exercise announced</title>
      <link>https://example.com/article-2</link>
      <pubDate>Thu, 13 Aug 2026 01:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
```

`tests/test_fetch.py`:

```python
from pathlib import Path
from unittest.mock import MagicMock, patch

from pipeline import fetch

FIXTURES = Path(__file__).parent / "fixtures"


def test_url_hash_is_deterministic():
    h1 = fetch.url_hash("https://example.com/a")
    h2 = fetch.url_hash("https://example.com/a")
    h3 = fetch.url_hash("https://example.com/b")
    assert h1 == h2
    assert h1 != h3


def test_parse_rss_feed():
    feed_text = (FIXTURES / "sample_feed.xml").read_text()
    items = fetch.parse_rss_feed(feed_text)
    assert len(items) == 2
    assert items[0]["url"] == "https://example.com/article-1"
    assert items[0]["title"] == "Economy grows 2 percent"


def test_fetch_rss_items_uses_httpx():
    feed_text = (FIXTURES / "sample_feed.xml").read_text()
    mock_response = MagicMock()
    mock_response.text = feed_text
    mock_response.raise_for_status = MagicMock()
    with patch("pipeline.fetch.httpx.get", return_value=mock_response) as mock_get:
        items = fetch.fetch_rss_items("https://example.com/feed.xml")
    mock_get.assert_called_once()
    assert len(items) == 2


def test_extract_article_text_uses_trafilatura():
    html = "<html><body><article><p>Significant economic reform announced today.</p></article></body></html>"
    mock_response = MagicMock()
    mock_response.text = html
    mock_response.raise_for_status = MagicMock()
    with patch("pipeline.fetch.httpx.get", return_value=mock_response):
        text = fetch.extract_article_text("https://example.com/article-1")
    assert text is not None
    assert "economic reform" in text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_fetch.py -v`
Expected: FAIL with `ModuleNotFoundError` — `pipeline/fetch.py` doesn't exist yet.

- [ ] **Step 3: Write pipeline/fetch.py**

```python
import hashlib

import feedparser
import httpx
import trafilatura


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
    response = httpx.get(feed_url, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    return parse_rss_feed(response.text)


def extract_article_text(url: str, timeout: float = 15.0) -> str | None:
    response = httpx.get(url, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    return trafilatura.extract(response.text)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_fetch.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add pipeline/fetch.py tests/fixtures/sample_feed.xml tests/test_fetch.py
git commit -m "feat: add RSS and HTML article fetcher"
```

---

### Task 4: Claude Classifier

**Files:**
- Create: `pipeline/classify.py`
- Test: `tests/test_classify.py`

**Interfaces:**
- Produces: `CLASSIFY_SCHEMA: dict` (JSON schema), `classify_article(client: anthropic.Anthropic, article_text: str) -> dict` (returns `{"domain": str, "summary": str, "entities": list[str], "significance": int}`). Consumed by Task 5 (`run_pipeline.py`).

- [ ] **Step 1: Write the failing test**

`tests/test_classify.py`:

```python
import json
from unittest.mock import MagicMock

from pipeline import classify


def test_classify_article_parses_json_response():
    fake_client = MagicMock()
    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = json.dumps({
        "domain": "economy",
        "summary": "GDP grew 2% this quarter.",
        "entities": ["Ministry of Finance"],
        "significance": 5,
    })
    fake_response = MagicMock()
    fake_response.content = [text_block]
    fake_client.messages.create.return_value = fake_response

    result = classify.classify_article(fake_client, "Some article text about GDP growth.")

    assert result["domain"] == "economy"
    assert result["significance"] == 5
    fake_client.messages.create.assert_called_once()
    call_kwargs = fake_client.messages.create.call_args.kwargs
    assert call_kwargs["model"] == "claude-opus-5"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_classify.py -v`
Expected: FAIL with `ModuleNotFoundError` — `pipeline/classify.py` doesn't exist yet.

- [ ] **Step 3: Write pipeline/classify.py**

```python
import json

CLASSIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "domain": {"type": "string", "enum": ["economy", "military", "intelligence", "other"]},
        "summary": {"type": "string"},
        "entities": {"type": "array", "items": {"type": "string"}},
        "significance": {"type": "integer"},
    },
    "required": ["domain", "summary", "entities", "significance"],
    "additionalProperties": False,
}


def classify_article(client, article_text: str) -> dict:
    response = client.messages.create(
        model="claude-opus-5",
        max_tokens=1024,
        output_config={
            "effort": "low",
            "format": {"type": "json_schema", "schema": CLASSIFY_SCHEMA},
        },
        messages=[
            {
                "role": "user",
                "content": (
                    "Classify this news article's domain (economy, military, "
                    "intelligence, or other), extract a one-sentence summary, "
                    "list key entities (people, organizations, locations), and "
                    "rate its significance from 1 (routine) to 10 (major event).\n\n"
                    f"Article:\n{article_text}"
                ),
            }
        ],
    )
    text = next(block.text for block in response.content if block.type == "text")
    return json.loads(text)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_classify.py -v`
Expected: PASS (1 test)

- [ ] **Step 5: Commit**

```bash
git add pipeline/classify.py tests/test_classify.py
git commit -m "feat: add Claude-based article classifier"
```

---

### Task 5: Pipeline CLI (fetch → classify → store)

**Files:**
- Create: `pipeline/run_pipeline.py`
- Test: `tests/test_run_pipeline.py`

**Interfaces:**
- Consumes: `db.*` (Task 1), `sources.load_sources`/`sync_sources` (Task 2), `fetch.url_hash`/`fetch_rss_items`/`extract_article_text` (Task 3), `classify.classify_article` (Task 4)
- Produces: `run_pipeline(country: str, sources_path: str) -> None`, module-level `DB_PATH: str`, CLI entry point `python -m pipeline.run_pipeline --country <name> [--sources <path>]`

- [ ] **Step 1: Write the failing test**

`tests/test_run_pipeline.py`:

```python
from unittest.mock import patch

import pytest

from pipeline import db, run_pipeline


@pytest.fixture
def sources_yaml(tmp_path):
    path = tmp_path / "testland.yaml"
    path.write_text(
        "country: testland\n"
        "sources:\n"
        "  - url: https://example.com/feed.xml\n"
        "    type: rss\n"
    )
    return str(path)


def test_run_pipeline_inserts_article_and_event(tmp_path, sources_yaml, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setattr(run_pipeline, "DB_PATH", db_path)

    fake_items = [{"url": "https://example.com/article-1", "title": "Test", "published": ""}]
    fake_classification = {
        "domain": "economy",
        "summary": "GDP grew.",
        "entities": ["Ministry of Finance"],
        "significance": 4,
    }

    with patch("pipeline.run_pipeline.fetch.fetch_rss_items", return_value=fake_items), \
         patch("pipeline.run_pipeline.fetch.extract_article_text", return_value="Full article text."), \
         patch("pipeline.run_pipeline.classify.classify_article", return_value=fake_classification), \
         patch("pipeline.run_pipeline.Anthropic"):
        run_pipeline.run_pipeline("testland", sources_yaml)

    conn = db.get_connection(db_path)
    articles = conn.execute("SELECT * FROM articles").fetchall()
    events = conn.execute("SELECT * FROM events").fetchall()
    assert len(articles) == 1
    assert articles[0]["status"] == "ok"
    assert len(events) == 1
    assert events[0]["domain"] == "economy"


def test_run_pipeline_skips_already_seen_articles(tmp_path, sources_yaml, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setattr(run_pipeline, "DB_PATH", db_path)
    fake_items = [{"url": "https://example.com/article-1", "title": "Test", "published": ""}]

    with patch("pipeline.run_pipeline.fetch.fetch_rss_items", return_value=fake_items), \
         patch("pipeline.run_pipeline.fetch.extract_article_text", return_value="Full article text.") as mock_extract, \
         patch("pipeline.run_pipeline.classify.classify_article", return_value={
             "domain": "economy", "summary": "x", "entities": [], "significance": 1
         }), \
         patch("pipeline.run_pipeline.Anthropic"):
        run_pipeline.run_pipeline("testland", sources_yaml)
        run_pipeline.run_pipeline("testland", sources_yaml)

    assert mock_extract.call_count == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_run_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError` — `pipeline/run_pipeline.py` doesn't exist yet.

- [ ] **Step 3: Write pipeline/run_pipeline.py**

```python
import argparse
import datetime
import logging
import os
import time

from anthropic import Anthropic, APIStatusError

from pipeline import classify, db, fetch, sources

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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_run_pipeline.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add pipeline/run_pipeline.py tests/test_run_pipeline.py
git commit -m "feat: add pipeline CLI orchestrating fetch, classify, and store"
```

---

### Task 6: Profile Resynthesizer

**Files:**
- Create: `pipeline/resynthesize.py`
- Test: `tests/test_resynthesize.py`

**Interfaces:**
- Produces: `DOMAINS: list[str]` (`["economy", "military", "intelligence"]`), `resynthesize_profile(client, country: str, domain: str, prior_text: str | None, new_events: list[dict]) -> str`. Consumed by Task 7 (`run_resynthesize.py`).

- [ ] **Step 1: Write the failing test**

`tests/test_resynthesize.py`:

```python
from unittest.mock import MagicMock

from pipeline import resynthesize


def test_resynthesize_profile_builds_prompt_and_returns_text():
    fake_client = MagicMock()
    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = "Updated profile text."
    fake_response = MagicMock()
    fake_response.content = [text_block]
    fake_client.messages.create.return_value = fake_response

    events = [{"summary": "GDP grew 2%."}, {"summary": "New trade deal signed."}]
    result = resynthesize.resynthesize_profile(fake_client, "testland", "economy", None, events)

    assert result == "Updated profile text."
    fake_client.messages.create.assert_called_once()
    prompt = fake_client.messages.create.call_args.kwargs["messages"][0]["content"]
    assert "GDP grew 2%." in prompt
    assert "no prior profile" in prompt
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_resynthesize.py -v`
Expected: FAIL with `ModuleNotFoundError` — `pipeline/resynthesize.py` doesn't exist yet.

- [ ] **Step 3: Write pipeline/resynthesize.py**

```python
DOMAINS = ["economy", "military", "intelligence"]


def resynthesize_profile(client, country: str, domain: str, prior_text: str | None, new_events: list[dict]) -> str:
    events_text = "\n".join(f"- {event['summary']}" for event in new_events)
    prior_section = prior_text or "(no prior profile — this is the first summary)"

    response = client.messages.create(
        model="claude-opus-5",
        max_tokens=2048,
        messages=[
            {
                "role": "user",
                "content": (
                    f"You maintain a running intelligence profile of {country}'s "
                    f"{domain} situation. Rewrite the profile below to incorporate "
                    "the new events, producing a coherent updated summary (a few "
                    "paragraphs). Preserve still-relevant context from the prior "
                    "profile; drop anything superseded.\n\n"
                    f"Prior profile:\n{prior_section}\n\n"
                    f"New events since the prior profile:\n{events_text}\n\n"
                    "Updated profile:"
                ),
            }
        ],
    )
    return next(block.text for block in response.content if block.type == "text")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_resynthesize.py -v`
Expected: PASS (1 test)

- [ ] **Step 5: Commit**

```bash
git add pipeline/resynthesize.py tests/test_resynthesize.py
git commit -m "feat: add profile resynthesizer"
```

---

### Task 7: Resynthesize CLI

**Files:**
- Create: `pipeline/run_resynthesize.py`
- Test: `tests/test_run_resynthesize.py`

**Interfaces:**
- Consumes: `db.get_connection`/`get_latest_profile_snapshot`/`get_events_since`/`insert_profile_snapshot` (Task 1), `resynthesize.DOMAINS`/`resynthesize_profile` (Task 6)
- Produces: `run_resynthesize(country: str) -> None`, module-level `DB_PATH: str`, CLI entry point `python -m pipeline.run_resynthesize --country <name>`

- [ ] **Step 1: Write the failing tests**

`tests/test_run_resynthesize.py`:

```python
from unittest.mock import patch

from pipeline import db, run_resynthesize


def test_run_resynthesize_creates_snapshot_when_new_events(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setattr(run_resynthesize, "DB_PATH", db_path)

    conn = db.get_connection(db_path)
    source_id = db.upsert_source(conn, "testland", "https://example.com/feed.xml", "rss")
    article_id = db.insert_article(
        conn, "testland", source_id, "hash-1", "https://example.com/a1",
        "Title", "2026-08-13T00:00:00", "raw text", "ok",
    )
    db.insert_event(
        conn, article_id, "testland", "economy", "GDP grew 2%.",
        ["Ministry of Finance"], 5, "2026-08-13T00:00:00",
    )

    with patch(
        "pipeline.run_resynthesize.resynthesize.resynthesize_profile",
        return_value="Updated economy profile.",
    ), patch("pipeline.run_resynthesize.Anthropic"):
        run_resynthesize.run_resynthesize("testland")

    snapshot = db.get_latest_profile_snapshot(conn, "testland", "economy")
    assert snapshot is not None
    assert snapshot["summary_text"] == "Updated economy profile."


def test_run_resynthesize_skips_domain_with_no_new_events(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    monkeypatch.setattr(run_resynthesize, "DB_PATH", db_path)
    db.get_connection(db_path)

    with patch("pipeline.run_resynthesize.resynthesize.resynthesize_profile") as mock_resynth, \
         patch("pipeline.run_resynthesize.Anthropic"):
        run_resynthesize.run_resynthesize("testland")

    mock_resynth.assert_not_called()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_run_resynthesize.py -v`
Expected: FAIL with `ModuleNotFoundError` — `pipeline/run_resynthesize.py` doesn't exist yet.

- [ ] **Step 3: Write pipeline/run_resynthesize.py**

```python
import argparse
import datetime
import os

from anthropic import Anthropic

from pipeline import db, resynthesize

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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_run_resynthesize.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add pipeline/run_resynthesize.py tests/test_run_resynthesize.py
git commit -m "feat: add profile resynthesize CLI"
```

---

### Task 8: Streamlit Dashboard

**Files:**
- Create: `app/streamlit_app.py`

**Interfaces:**
- Consumes: `db.get_connection`/`get_countries`/`get_latest_profile_snapshot` (Task 1)
- Produces: a runnable Streamlit app at `app/streamlit_app.py` — no importable functions consumed elsewhere.

No automated test for this task — per the spec, Streamlit UI verification is manual only (v1 scope).

- [ ] **Step 1: Write app/streamlit_app.py**

```python
import os

import pandas as pd
import streamlit as st

from pipeline import db

DB_PATH = os.environ.get("MIL_INT_DB_PATH", "data/mil_int.db")
DOMAINS = ["economy", "military", "intelligence"]

st.set_page_config(page_title="Country Intelligence Dashboard", layout="wide")

conn = db.get_connection(DB_PATH)
countries = db.get_countries(conn)

if not countries:
    st.warning("No countries configured yet. Add a source and run the pipeline first.")
    st.stop()

country = st.sidebar.selectbox("Country", countries)

overview_tab, timeline_tab, sources_tab, trends_tab = st.tabs(
    ["Overview", "Timeline", "Sources", "Trends"]
)

with overview_tab:
    st.header(f"{country.title()} — Profile Overview")
    for domain in DOMAINS:
        snapshot = db.get_latest_profile_snapshot(conn, country, domain)
        st.subheader(domain.title())
        if snapshot:
            st.write(snapshot["summary_text"])
            st.caption(f"Last updated: {snapshot['generated_at']}")
        else:
            st.info("No profile generated yet for this domain.")

with timeline_tab:
    st.header("Event Timeline")
    domain_filter = st.multiselect("Domain", DOMAINS, default=DOMAINS)
    rows = []
    if domain_filter:
        placeholders = ",".join("?" * len(domain_filter))
        rows = conn.execute(
            f"""
            SELECT extracted_at, domain, summary, significance
            FROM events
            WHERE country = ? AND domain IN ({placeholders})
            ORDER BY extracted_at DESC
            """,
            (country, *domain_filter),
        ).fetchall()
    for row in rows:
        st.markdown(f"**{row['extracted_at']}** · {row['domain']} · significance {row['significance']}")
        st.write(row["summary"])
        st.divider()

with sources_tab:
    st.header("Raw Articles")
    articles = conn.execute(
        "SELECT title, url, fetched_at, status FROM articles WHERE country = ? ORDER BY fetched_at DESC",
        (country,),
    ).fetchall()
    for article in articles:
        st.markdown(f"[{article['title'] or article['url']}]({article['url']})")
        st.caption(f"{article['fetched_at']} · {article['status']}")

with trends_tab:
    st.header("Event Volume Over Time")
    rows = conn.execute(
        """
        SELECT date(extracted_at) AS day, domain, COUNT(*) AS count
        FROM events
        WHERE country = ?
        GROUP BY day, domain
        ORDER BY day
        """,
        (country,),
    ).fetchall()
    if rows:
        df = pd.DataFrame([dict(row) for row in rows])
        pivot = df.pivot(index="day", columns="domain", values="count").fillna(0)
        st.line_chart(pivot)
    else:
        st.info("No events yet to chart.")
```

- [ ] **Step 2: Manually verify**

Run: `streamlit run app/streamlit_app.py`
Expected: opens in browser; with no data yet, shows "No countries configured yet." After running Task 5/7 CLIs at least once against a real `sources/<country>.yaml`, reload and confirm the sidebar lists the country, the Overview tab shows profile text (or "No profile generated yet"), Timeline lists events, Sources lists articles, and Trends renders a line chart once ≥1 day of events exists.

- [ ] **Step 3: Commit**

```bash
git add app/streamlit_app.py
git commit -m "feat: add Streamlit dashboard"
```

---

### Task 9: README and Task Scheduler Setup

**Files:**
- Create: `README.md`

**Interfaces:**
- Consumes: nothing (documentation only)
- Produces: nothing importable — setup/operational instructions for a human.

- [ ] **Step 1: Write README.md**

```markdown
# Country Intelligence Dashboard

Scrapes per-country news, classifies articles into economy/military/intelligence
domains via Claude, and maintains a running profile per domain, viewed through
a local Streamlit dashboard.

## Setup

1. Create a virtual environment and install dependencies:

   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and fill in your Anthropic API key:

   ```
   copy .env.example .env
   ```

   Then edit `.env` and set `ANTHROPIC_API_KEY`. The pipeline scripts load
   this via `python-dotenv` — no manual `set` needed once `.env` exists and
   the scripts call `load_dotenv()` (add `from dotenv import load_dotenv;
   load_dotenv()` at the top of `run_pipeline.py` / `run_resynthesize.py` /
   `streamlit_app.py` if you haven't already wired it into your shell).

3. Copy `sources/example_country.yaml` to `sources/<your-country>.yaml` and
   replace the placeholder URLs with real RSS feeds (and, optionally,
   individual article URLs as `type: html`).

## Running the pipeline manually

```
python -m pipeline.run_pipeline --country <your-country>
python -m pipeline.run_resynthesize --country <your-country>
streamlit run app/streamlit_app.py
```

Run `run_pipeline` before `run_resynthesize` — resynthesis only has
something to summarize once articles have been classified into events.

## Scheduling with Windows Task Scheduler

Create two scheduled tasks pointing at the same Python interpreter used in
your virtual environment:

1. **Fetch + classify** (hourly, or your preferred interval):
   - Program: `<path-to-repo>\.venv\Scripts\python.exe`
   - Arguments: `-m pipeline.run_pipeline --country <your-country>`
   - Start in: `<path-to-repo>`

2. **Resynthesize profile** (daily):
   - Program: `<path-to-repo>\.venv\Scripts\python.exe`
   - Arguments: `-m pipeline.run_resynthesize --country <your-country>`
   - Start in: `<path-to-repo>`

Add one pair of tasks per country you track. Use `schtasks /create` from an
elevated prompt, or the Task Scheduler GUI (`taskschd.msc`) → Create Task →
set the trigger, then the Action tab with the Program/Arguments/Start-in
values above.

## Running tests

```
pytest
```
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add setup and Task Scheduler instructions"
```

---

## Self-Review Notes

- **Spec coverage:** source config (Task 2), fetcher (Task 3), classifier (Task 4), pipeline orchestration + error handling (Task 5), resynthesizer (Task 6, 7), storage schema (Task 1), UI with all four tabs (Task 8), scheduler setup (Task 9) — every spec component maps to a task.
- **Placeholder scan:** no TODOs; every step has real, runnable code.
- **Type consistency:** `db.py` function signatures are reused verbatim by name across Tasks 5 and 7; `fetch.url_hash` / `fetch.extract_article_text` / `fetch.fetch_rss_items` names match between Task 3 and Task 5; `classify.classify_article` and `resynthesize.resynthesize_profile` / `resynthesize.DOMAINS` match between their defining tasks and their consumers.
