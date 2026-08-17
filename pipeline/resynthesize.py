DOMAINS = ["economy", "military", "intelligence"]


def resynthesize_profile(client, country: str, domain: str, prior_text: str | None, new_events: list[dict]) -> str:
    events_text = "\n".join(f"- {event['summary']}" for event in new_events)
    prior_section = prior_text or "(no prior profile — this is the first summary)"

    response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=2048,
        messages=[
            {
                "role": "user",
                "content": (
                    f"You maintain a running intelligence profile of {country}'s "
                    f"{domain} situation. Rewrite the profile below to incorporate "
                    "the new events, producing a coherent updated summary (a few "
                    "paragraphs). Preserve still-relevant context from the prior "
                    "profile; drop anything superseded.\n\n"
                    f"Prior profile:\n{prior_section}\n\n"
                    f"New events since the prior profile:\n{events_text}\n\n"
                    "Updated profile:"
                ),
            }
        ],
    )
    return next(block.text for block in response.content if block.type == "text")
