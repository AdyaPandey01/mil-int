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


def test_resynthesize_profile_uses_readable_label_for_sentiment_domain():
    fake_client = MagicMock()
    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = "Updated sentiment profile."
    fake_response = MagicMock()
    fake_response.content = [text_block]
    fake_client.messages.create.return_value = fake_response

    events = [{"summary": "Reddit users are largely supportive of the ceasefire."}]
    resynthesize.resynthesize_profile(fake_client, "testland", "sentiment", None, events)

    prompt = fake_client.messages.create.call_args.kwargs["messages"][0]["content"]
    assert "public sentiment" in prompt.lower()


def test_domains_includes_sentiment():
    assert "sentiment" in resynthesize.DOMAINS
