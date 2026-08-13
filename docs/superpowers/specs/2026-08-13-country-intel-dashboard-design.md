# Country Intelligence Dashboard — Design

## Purpose

Personal, local-only tool that scrapes news sources per country, uses
Claude to classify/extract economic, military, and intelligence-relevant
events, and maintains a running per-country "profile" — a
Bloomberg-terminal-like view of a country's trajectory across those
three domains.

## Scope

- Multi-country from day 1 (source list is per-country, not hardcoded
  to one).
- Single user, local machine only. No auth, no multi-tenant.
- AI-synthesized profile (not just a tagged feed) is the core value.
- Sources: user-curated list, starting from scratch (no pre-existing
  API/feed commitments).
- Stack: Python. LLM: Claude API. Update cadence: scheduled batch
  (hourly/daily, configurable), not real-time streaming.

## Architecture

Decoupled pipeline + Streamlit dashboard:

- **Ingestion/analysis pipeline** — standalone Python script(s),
  triggered by Windows Task Scheduler on an interval. No shared
  process with the UI. Runnable and testable on its own.
- **Storage** — SQLite, single file, zero setup.
- **UI** — Streamlit app that reads SQLite only. No live compute in
  the UI process; it renders whatever the last pipeline run produced.

Rejected alternatives:
- Monolith (FastAPI + in-process scheduler) — couples scheduler
  lifecycle to web server; harder to debug pipeline independent of UI.
- Custom FastAPI/React frontend — more upfront frontend work than
  justified for a single personal user in v1. Revisit if Streamlit's
  look becomes the limiting factor; DB schema is UI-agnostic so this
  is a clean later upgrade.

## Components

1. **Source config** — `sources/{country}.yaml` per country: list of
   RSS feed URLs and/or plain HTML article-list URLs. No category
   pre-tagging at config time — the LLM classifies domain per article.

2. **Fetcher** — `feedparser` for RSS sources; `httpx` + `trafilatura`
   for HTML sources (fetch + extract readable article text). Dedup
   new items against existing DB rows by URL hash before any further
   processing.

3. **Classifier/Extractor** — one Claude API call per new article:
   - domain tag: `economy` / `military` / `intelligence` / `other`
   - extracted entities (people, orgs, locations)
   - short event summary
   - significance score (for later filtering/sorting)

   Result stored as one `articles` row (raw fetch metadata + extracted
   text) and one `events` row (structured extraction).

4. **Profile resynthesizer** — runs once per day (independent of the
   more frequent fetch cadence): for each country × domain, Claude
   reads the prior profile snapshot text plus all new `events` since
   the last snapshot, and produces a rewritten profile summary. Stored
   as a new append-only `profile_snapshots` row — history is
   preserved, not overwritten.

   Chosen over incremental per-article profile patching: fewer API
   calls, and a single coherent rewrite avoids the summary drifting
   or getting incoherent from many small independent edits.

5. **Storage (SQLite)**:
   - `sources` — country, url, type (rss/html), active flag
   - `articles` — id, country, source_id, url_hash, url, title,
     fetched_at, raw_text, status (`ok`/`failed`)
   - `events` — id, article_id, country, domain, summary, entities
     (JSON), significance, extracted_at
   - `profile_snapshots` — id, country, domain, summary_text,
     generated_at

6. **Scheduler** — Windows Task Scheduler runs `pipeline.py --country
   XX` on a configurable interval (hourly/daily). Resynthesis step
   runs on its own daily trigger, separate from fetch frequency.

7. **UI (Streamlit)**:
   - Sidebar: country selector.
   - **Overview** tab — latest profile summary per domain
     (economy/military/intelligence).
   - **Timeline** tab — event feed, filterable by domain and date
     range.
   - **Sources** tab — raw article list per source.
   - **Trends** tab — charts: event volume and significance over time,
     per domain.

## Data Flow

```
Task Scheduler
    -> pipeline.py --country XX
        -> fetch sources (RSS/HTML)
        -> dedup vs articles table
        -> extract article text
        -> Claude: classify + extract -> insert articles + events
    -> (daily) resynthesize.py --country XX
        -> Claude: prior snapshot + new events -> new profile text
        -> insert profile_snapshots row

Streamlit app
    -> read latest profile_snapshots + events + articles
    -> render Overview / Timeline / Sources / Trends
```

## Error Handling

- Per-source fetch failure: logged and skipped, does not abort the
  rest of the run.
- Malformed RSS/HTML: skipped with a log line, article not inserted.
- Claude API failure: retry with backoff; after N retries, article
  marked `status=failed` and revisited on the next pipeline run
  (not dropped).
- Resynthesis failure: prior snapshot remains the latest until a
  successful run produces a new one — UI never shows a partial/broken
  profile.

## Testing

- Unit tests: fetcher parsing (fixture RSS/HTML files → expected
  parsed output), dedup logic, DB layer (insert/query helpers).
- Integration test: full pipeline run against fixtures with a mocked
  Claude API, asserting expected articles/events/snapshot rows.
- Streamlit UI: manual verification only for v1 — no meaningful
  automated UI test at this scope.

## Out of Scope (v1)

- Auth / multi-user access.
- Real-time/streaming ingestion.
- Hosted deployment (cloud, Docker, etc.).
- Custom (non-Streamlit) frontend.
