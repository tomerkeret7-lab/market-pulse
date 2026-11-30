"""
MarketPulse - Stage 4: Flask Web Dashboard Showcase
---------------------------------------------------
Serves a responsive RTL Hebrew web dashboard displaying the Traffic Light
analytics from SQLite alongside Gemini AI insights, with a one-click refresh
button to pull fresh market data.
"""

from flask import Flask, redirect, render_template, url_for

from ai_explainer import enrich_with_ai_insights
from analyze_market import run_traffic_light_analysis
import fetch_data


# ---------------------------------------------------------------------------
# Flask Application Setup
# ---------------------------------------------------------------------------

app = Flask(__name__)

# Explicit urgency order so RED alerts always appear first, then YELLOW, then GREEN.
SIGNAL_PRIORITY = {
    "RED": 0,
    "YELLOW": 1,
    "GREEN": 2,
}


def sort_by_urgency(rows: list[dict]) -> list[dict]:
    """Sort company rows by signal urgency, then largest move vs QQQ."""
    return sorted(
        rows,
        key=lambda row: (
            SIGNAL_PRIORITY.get(row.get("signal_color", "GREEN"), 3),
            -abs(float(row.get("excess_return_pct", 0.0))),
            row.get("ticker", ""),
        ),
    )


# ---------------------------------------------------------------------------
# Web Routes
# ---------------------------------------------------------------------------

@app.route("/", methods=["GET"])
def index():
    """
    Render the MarketPulse dashboard:
    1. Run Stage 2 SQL Traffic Light analysis against `market_pulse.db`.
    2. Enrich flagged stocks concurrently with Stage 3 Gemini AI insights.
    3. Pass summary header metadata and sorted cards to `templates/index.html`.
    """
    market_rows = run_traffic_light_analysis()
    enriched_rows = sort_by_urgency(enrich_with_ai_insights(market_rows))

    # Extract shared latest trade date and QQQ benchmark return for the header.
    trade_date = enriched_rows[0]["trade_date"] if enriched_rows else "אין נתונים"
    qqq_change_pct = enriched_rows[0]["qqq_change_pct"] if enriched_rows else None

    return render_template(
        "index.html",
        companies=enriched_rows,
        trade_date=trade_date,
        qqq_change_pct=qqq_change_pct,
    )


@app.route("/refresh", methods=["POST"])
def refresh():
    """
    Pull the latest daily market data via `fetch_data.py` into SQLite,
    then redirect back to the home dashboard (`GET /`).
    """
    fetch_data.main()
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Local Development Server Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # Run on localhost:5000 without the reloader so background execution stays clean.
    app.run(host="127.0.0.1", port=5000, debug=False)
