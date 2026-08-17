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
