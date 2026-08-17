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


def test_get_reddit_token_uses_httpx_post():
    mock_response = MagicMock()
    mock_response.json.return_value = {"access_token": "fake-token-123"}
    mock_response.raise_for_status = MagicMock()
    with patch("pipeline.fetch.httpx.post", return_value=mock_response) as mock_post:
        token = fetch.get_reddit_token("client-id", "client-secret", "test-agent/0.1")
    mock_post.assert_called_once()
    call_kwargs = mock_post.call_args.kwargs
    assert call_kwargs["auth"] == ("client-id", "client-secret")
    assert call_kwargs["data"]["grant_type"] == "client_credentials"
    assert token == "fake-token-123"


def test_fetch_reddit_comments_extracts_bodies():
    comments_json = [
        {"data": {"children": []}},
        {
            "data": {
                "children": [
                    {"data": {"body": "This is a great development."}},
                    {"data": {"body": "[deleted]"}},
                    {"data": {"body": "I'm skeptical about this."}},
                ]
            }
        },
    ]
    mock_response = MagicMock()
    mock_response.json.return_value = comments_json
    mock_response.raise_for_status = MagicMock()
    with patch("pipeline.fetch.httpx.get", return_value=mock_response):
        text = fetch.fetch_reddit_comments("/r/ukraine/comments/abc123/some_post/", "fake-token", "test-agent/0.1")
    assert "This is a great development." in text
    assert "I'm skeptical about this." in text
    assert "[deleted]" not in text


def test_fetch_reddit_posts_combines_post_and_comments():
    listing_json = {
        "data": {
            "children": [
                {
                    "data": {
                        "title": "Big news today",
                        "selftext": "Some details about the news.",
                        "permalink": "/r/ukraine/comments/abc123/big_news_today/",
                    }
                }
            ]
        }
    }
    comments_json = [
        {"data": {"children": []}},
        {"data": {"children": [{"data": {"body": "Great news!"}}]}},
    ]
    listing_response = MagicMock()
    listing_response.json.return_value = listing_json
    listing_response.raise_for_status = MagicMock()
    comments_response = MagicMock()
    comments_response.json.return_value = comments_json
    comments_response.raise_for_status = MagicMock()

    with patch("pipeline.fetch.httpx.get", side_effect=[listing_response, comments_response]):
        posts = fetch.fetch_reddit_posts("ukraine", "fake-token", "test-agent/0.1")

    assert len(posts) == 1
    assert posts[0]["title"] == "Big news today"
    assert posts[0]["url"] == "https://www.reddit.com/r/ukraine/comments/abc123/big_news_today/"
    assert "Big news today" in posts[0]["text"]
    assert "Some details about the news." in posts[0]["text"]
    assert "Great news!" in posts[0]["text"]
