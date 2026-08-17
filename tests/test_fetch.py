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
