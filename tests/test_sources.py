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
