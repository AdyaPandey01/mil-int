# Country Intelligence Dashboard

Scrapes per-country news, classifies articles into economy/military/intelligence
domains via Claude, and maintains a running profile per domain, viewed through
a local Streamlit dashboard.

## Setup

1. Create a virtual environment and install dependencies:

   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and fill in your Anthropic API key:

   ```
   copy .env.example .env
   ```

   Then edit `.env` and set `ANTHROPIC_API_KEY`. The pipeline scripts load
   this via `python-dotenv` — no manual `set` needed once `.env` exists and
   the scripts call `load_dotenv()` (add `from dotenv import load_dotenv;
   load_dotenv()` at the top of `run_pipeline.py` / `run_resynthesize.py` /
   `streamlit_app.py` if you haven't already wired it into your shell).

3. Copy `sources/example_country.yaml` to `sources/<your-country>.yaml` and
   replace the placeholder URLs with real RSS feeds (and, optionally,
   individual article URLs as `type: html`).

## Running the pipeline manually

```
python -m pipeline.run_pipeline --country <your-country>
python -m pipeline.run_resynthesize --country <your-country>
streamlit run app/streamlit_app.py
```

Run `run_pipeline` before `run_resynthesize` — resynthesis only has
something to summarize once articles have been classified into events.

## Scheduling with Windows Task Scheduler

Create two scheduled tasks pointing at the same Python interpreter used in
your virtual environment:

1. **Fetch + classify** (hourly, or your preferred interval):
   - Program: `<path-to-repo>\.venv\Scripts\python.exe`
   - Arguments: `-m pipeline.run_pipeline --country <your-country>`
   - Start in: `<path-to-repo>`

2. **Resynthesize profile** (daily):
   - Program: `<path-to-repo>\.venv\Scripts\python.exe`
   - Arguments: `-m pipeline.run_resynthesize --country <your-country>`
   - Start in: `<path-to-repo>`

Add one pair of tasks per country you track. Use `schtasks /create` from an
elevated prompt, or the Task Scheduler GUI (`taskschd.msc`) → Create Task →
set the trigger, then the Action tab with the Program/Arguments/Start-in
values above.

## Running tests

```
pytest
```
