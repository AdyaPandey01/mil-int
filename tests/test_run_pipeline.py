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
