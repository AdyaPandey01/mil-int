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
        model="claude-sonnet-5",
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


SENTIMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "entities": {"type": "array", "items": {"type": "string"}},
        "significance": {"type": "integer"},
    },
    "required": ["summary", "entities", "significance"],
    "additionalProperties": False,
}


def classify_sentiment(client, post_text: str) -> dict:
    response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=1024,
        output_config={
            "effort": "low",
            "format": {"type": "json_schema", "schema": SENTIMENT_SCHEMA},
        },
        messages=[
            {
                "role": "user",
                "content": (
                    "This is a Reddit post and its top comments discussing current "
                    "events. Summarize the prevailing public sentiment and mood "
                    "(e.g. supportive, critical, anxious, mixed) and the main "
                    "themes raised, list key entities (people, organizations, "
                    "locations) mentioned, and rate how significant this "
                    "discussion is as a signal of public opinion from 1 (routine) "
                    "to 10 (major shift in public mood).\n\n"
                    f"Reddit thread:\n{post_text}"
                ),
            }
        ],
    )
    text = next(block.text for block in response.content if block.type == "text")
    return json.loads(text)
