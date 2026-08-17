# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

Implemented and running, covering 8 countries (ukraine, china, russia, turkiye, iran, usa, pakistan, iraq). Tests: `pytest` (25 tests as of this writing).

- `docs/superpowers/specs/2026-08-13-country-intel-dashboard-design.md` — the original approved design (RSS/HTML sources, economy/military/intelligence domains only — Reddit and the sentiment domain were added after, see below).
- `docs/superpowers/plans/2026-08-13-country-intel-dashboard.md` — the original task-by-task implementation plan. Function signatures/file paths from it are still authoritative for the RSS/HTML/economy-military-intelligence path; the Reddit/sentiment addition follows the same TDD pattern but isn't in that doc.

## What this project is

A personal, local-only tool that scrapes per-country news and (optionally) Reddit discussion, uses the Claude API to classify content into `economy` / `military` / `intelligence` / `sentiment` domains and extract structured events, and maintains a Claude-resynthesized running "profile" per country/domain — viewed through a local Streamlit dashboard. Single user, no auth, no hosting.

The `sentiment` domain is distinct from the other three: it's always assigned (never LLM-chosen) to content from `type: reddit` sources, and captures prevailing public mood/themes from a subreddit's hot posts + top comments, rather than a reported news event.

## Architecture

Two independent processes sharing one SQLite file — never merge them:

- **Pipeline** (`pipeline/`) — standalone CLI scripts triggered by Windows Task Scheduler. `run_pipeline.py` fetches sources, dedupes by URL hash, classifies new articles via Claude, and writes `articles`/`events` rows. `run_resynthesize.py` runs on its own (typically daily) trigger, independent of fetch frequency: for each country × domain it reads the prior profile snapshot text plus new events since then, asks Claude to rewrite the profile, and appends a new `profile_snapshots` row (append-only — history is preserved, never overwritten).
- `type: reddit` sources are handled differently from `rss`/`html` inside `run_pipeline.py`: `fetch.fetch_reddit_posts()` returns post text + top comments already assembled (no separate `extract_article_text` call), and classification goes through `classify.classify_sentiment()` instead of `classify.classify_article()`, always writing `domain="sentiment"` rather than letting the LLM pick a domain. Requires `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET` in `.env` (free Reddit "script" app) — sources of this type are silently skipped if credentials are missing, per the same per-source-failure-doesn't-abort-the-run philosophy as everything else.
- **UI** (`app/streamlit_app.py`) — reads the SQLite file only. No live compute, no shared process with the pipeline; it renders whatever the last pipeline/resynthesize run produced. Sidebar country selector; Overview / Timeline / Sources / Trends tabs.

This split is deliberate (see the spec's "Rejected alternatives"): it keeps the pipeline debuggable and testable independent of the UI, and avoids coupling a scheduler's lifecycle to a web server.

### Data flow

```
Task Scheduler → run_pipeline.py --country XX
    → fetch sources (RSS via feedparser; HTML via httpx+trafilatura)
    → dedup against articles.url_hash
    → Claude: classify + extract → insert articles + events rows

Task Scheduler (daily) → run_resynthesize.py --country XX
    → per domain: Claude(prior snapshot text + new events) → new profile text
    → insert profile_snapshots row (append-only)

streamlit_app.py → reads latest profile_snapshots + events + articles → renders
```

### Storage (SQLite, one file)

- `sources` — country, url, type (`rss`/`html`/`reddit` — for `reddit`, `url` holds a subreddit name, not a URL), active flag. `sync_sources()` only upserts entries present in the YAML; it never deactivates a URL that's been removed from the config — do that manually (`UPDATE sources SET active=0 ...`) if you swap a source out.
- `articles` — country, source_id, url_hash (dedup key), url, title, fetched_at, raw_text, status (`ok`/`failed`).
- `events` — article_id, country, domain, summary, entities (JSON), significance, extracted_at.
- `profile_snapshots` — country, domain, summary_text, generated_at (one row per resynthesis, never updated in place).

### Error handling (load-bearing, not incidental)

- Per-source fetch failure is logged and skipped — never aborts the rest of a pipeline run.
- Claude API failures retry with backoff; after retries are exhausted the article is marked `status="failed"` and is picked up again on the *next* pipeline run rather than being dropped.
- A resynthesis failure leaves the prior `profile_snapshots` row as the latest — the UI never shows a partial/broken profile.

## Out of scope (v1)

No auth/multi-tenant, no real-time streaming ingestion, no hosted deployment, no non-Streamlit frontend. These are explicit non-goals in the spec, not gaps to fill in opportunistically.
