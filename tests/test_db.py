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
