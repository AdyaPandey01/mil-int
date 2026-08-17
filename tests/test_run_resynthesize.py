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
