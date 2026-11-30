"""
MarketPulse - Stage 3: End-to-End Pipeline Runner
-------------------------------------------------
Connects Stage 2 (SQL Traffic Light Analytics) with Stage 3 (Gemini AI
Explainer) to produce a complete daily market briefing in the terminal.
"""

import sys
from typing import Any

from ai_explainer import enrich_with_ai_insights
from analyze_market import format_pct, run_traffic_light_analysis


def configure_utf8_output() -> None:
    """Ensure Windows terminals/pipes can print Hebrew characters cleanly."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def print_ai_briefing(enriched_rows: list[dict[str, Any]]) -> None:
    """Print each company's signal color, key metrics, and Hebrew AI insight."""
    if not enriched_rows:
        print("No market data found. Run `fetch_data.py` first.")
        return

    trade_date = enriched_rows[0]["trade_date"]
    qqq_change = enriched_rows[0]["qqq_change_pct"]

    print("=" * 80)
    print(
        f"MarketPulse AI Daily Briefing | Trade Date: {trade_date} | "
        f"QQQ Benchmark: {format_pct(qqq_change)}"
    )
    print("=" * 80)

    for row in enriched_rows:
        print(
            f"[{row['signal_color']:<6}] {row['ticker']} - {row['company_name']} "
            f"({row['sector']})"
        )
        print(
            f"         Close: ${row['latest_close']:.2f} | "
            f"Daily: {format_pct(row['daily_change_pct'])} | "
            f"vs QQQ: {format_pct(row['excess_return_pct'])} | "
            f"Vol Ratio: {row['volume_ratio']:.2f}x"
        )
        print(f"         Trigger: {row['trigger_reason']}")
        print(f"         AI Insight: {row['ai_insight']}")
        print("-" * 80)


def main() -> list[dict[str, Any]]:
    """Run SQL analytics, enrich with AI insights, and display the briefing."""
    configure_utf8_output()

    # Step 1: Run Stage 2 SQL Traffic Light analysis against market_pulse.db.
    market_rows = run_traffic_light_analysis()

    # Step 2: Enrich each row with an `ai_insight` field from Stage 3.
    enriched_rows = enrich_with_ai_insights(market_rows)

    # Step 3: Print the combined report in the terminal.
    print_ai_briefing(enriched_rows)
    return enriched_rows


if __name__ == "__main__":
    main()
