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
    assert call_kwargs["model"] == "claude-sonnet-5"


def test_classify_sentiment_parses_json_response():
    fake_client = MagicMock()
    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = json.dumps({
        "summary": "Prevailing mood is cautiously optimistic about the ceasefire talks.",
        "entities": ["Zelensky"],
        "significance": 4,
    })
    fake_response = MagicMock()
    fake_response.content = [text_block]
    fake_client.messages.create.return_value = fake_response

    result = classify.classify_sentiment(fake_client, "Post: Some Reddit thread text.")

    assert "optimistic" in result["summary"]
    assert result["significance"] == 4
    fake_client.messages.create.assert_called_once()
    call_kwargs = fake_client.messages.create.call_args.kwargs
    assert call_kwargs["model"] == "claude-sonnet-5"
