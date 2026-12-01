import os
import sys
from pathlib import Path

# Ensure the repo root (parent of this app/ dir, where the `pipeline`
# package lives) is importable regardless of how this script is invoked.
# `streamlit run app/streamlit_app.py` only puts app/ on sys.path, which
# breaks `from pipeline import db` — notably on Streamlit Community Cloud,
# which always runs the script this way (not via `python -m streamlit`).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from pipeline import db

DB_PATH = os.environ.get("MIL_INT_DB_PATH", "data/mil_int.db")
DOMAINS = ["economy", "military", "intelligence", "sentiment"]

st.set_page_config(page_title="Country Intelligence Dashboard", layout="wide")

conn = db.get_connection(DB_PATH)
countries = db.get_countries(conn)

if not countries:
    st.warning("No countries configured yet. Add a source and run the pipeline first.")
    st.stop()

country = st.sidebar.selectbox("Country", countries)

overview_tab, timeline_tab, sources_tab, trends_tab = st.tabs(
    ["Overview", "Timeline", "Sources", "Trends"]
)

with overview_tab:
    st.header(f"{country.title()} — Profile Overview")
    for domain in DOMAINS:
        snapshot = db.get_latest_profile_snapshot(conn, country, domain)
        st.subheader(domain.title())
        if snapshot:
            st.write(snapshot["summary_text"])
            st.caption(f"Last updated: {snapshot['generated_at']}")
        else:
            st.info("No profile generated yet for this domain.")

with timeline_tab:
    st.header("Event Timeline")
    domain_filter = st.multiselect("Domain", DOMAINS, default=DOMAINS)
    rows = []
    if domain_filter:
        placeholders = ",".join("?" * len(domain_filter))
        rows = conn.execute(
            f"""
            SELECT extracted_at, domain, summary, significance
            FROM events
            WHERE country = ? AND domain IN ({placeholders})
            ORDER BY extracted_at DESC
            """,
            (country, *domain_filter),
        ).fetchall()
    for row in rows:
        st.markdown(f"**{row['extracted_at']}** · {row['domain']} · significance {row['significance']}")
        st.write(row["summary"])
        st.divider()

with sources_tab:
    st.header("Raw Articles")
    articles = conn.execute(
        "SELECT title, url, fetched_at, status FROM articles WHERE country = ? ORDER BY fetched_at DESC",
        (country,),
    ).fetchall()
    for article in articles:
        st.markdown(f"[{article['title'] or article['url']}]({article['url']})")
        st.caption(f"{article['fetched_at']} · {article['status']}")

with trends_tab:
    st.header("Event Volume Over Time")
    rows = conn.execute(
        """
        SELECT date(extracted_at) AS day, domain, COUNT(*) AS count
        FROM events
        WHERE country = ?
        GROUP BY day, domain
        ORDER BY day
        """,
        (country,),
    ).fetchall()
    if rows:
        df = pd.DataFrame([dict(row) for row in rows])
        pivot = df.pivot(index="day", columns="domain", values="count").fillna(0)
        st.line_chart(pivot)
    else:
        st.info("No events yet to chart.")
