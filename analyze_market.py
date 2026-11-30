"""
MarketPulse - Stage 2: SQL Traffic Light Analytics Runner
---------------------------------------------------------
Reads the analytical query in `traffic_light.sql`, executes it against
`market_pulse.db`, prints a clean summary table in the terminal, and returns
the rows as a list of dictionaries for downstream stages (e.g., Stage 3 AI
briefings).
"""

from pathlib import Path
import sqlite3
from typing import Any


# ---------------------------------------------------------------------------
# Configuration & File Paths
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "market_pulse.db"
SQL_PATH = BASE_DIR / "traffic_light.sql"


# ---------------------------------------------------------------------------
# Database & Query Helpers
# ---------------------------------------------------------------------------

def load_sql_query(sql_path: Path = SQL_PATH) -> str:
    """Read the standalone SQL query text from disk."""
    return sql_path.read_text(encoding="utf-8")


def run_traffic_light_analysis(
    db_path: Path = DB_PATH,
    sql_path: Path = SQL_PATH,
) -> list[dict[str, Any]]:
    """
    Execute `traffic_light.sql` against `market_pulse.db` and return the
    results as a list of dictionaries (one dict per company).
    """
    query = load_sql_query(sql_path)

    # Connect to SQLite and set row_factory to sqlite3.Row so each fetched row
    # acts like a dictionary (accessible by column name instead of numeric index).
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    try:
        cursor = conn.execute(query)
        rows = cursor.fetchall()
        # Convert sqlite3.Row objects into plain Python dicts so they are easy
        # to serialize to JSON or pass to Gemini AI in Stage 3.
        return [dict(row) for row in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Terminal Formatting Helpers
# ---------------------------------------------------------------------------

def format_pct(value: float) -> str:
    """Format a percentage with an explicit '+' or '-' sign."""
    return f"{value:+.2f}%"


def print_summary_table(results: list[dict[str, Any]]) -> None:
    """Print a clean, aligned terminal report of the traffic light results."""
    if not results:
        print("No market data found to analyze. Run `fetch_data.py` first.")
        return

    # Extract shared latest trade date and QQQ benchmark return from row 0.
    trade_date = results[0]["trade_date"]
    qqq_change = results[0]["qqq_change_pct"]

    print("=" * 98)
    print(f"MarketPulse Traffic Light Report | Trade Date: {trade_date} | QQQ Benchmark: {format_pct(qqq_change)}")
    print("=" * 98)

    # Column headers and fixed widths for clean alignment in any terminal.
    header = (
        f"{'Ticker':<7} "
        f"{'Company':<14} "
        f"{'Close':>8} "
        f"{'Chg %':>8} "
        f"{'vs QQQ':>8} "
        f"{'Vol Ratio':>10} "
        f"{'Signal':<8} "
        f"{'Trigger Reason'}"
    )
    print(header)
    print("-" * 98)

    # Optional visual badges alongside the signal text for quick scanning.
    signal_badges = {
        "RED": "[RED]",
        "YELLOW": "[YLW]",
        "GREEN": "[GRN]",
    }

    for row in results:
        signal_label = signal_badges.get(row["signal_color"], row["signal_color"])
        line = (
            f"{row['ticker']:<7} "
            f"{row['company_name']:<14} "
            f"${row['latest_close']:>7.2f} "
            f"{format_pct(row['daily_change_pct']):>8} "
            f"{format_pct(row['excess_return_pct']):>8} "
            f"{row['volume_ratio']:>9.2f}x "
            f"{signal_label:<8} "
            f"{row['trigger_reason']}"
        )
        print(line)

    print("=" * 98)


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------

def main() -> list[dict[str, Any]]:
    """Run the Traffic Light analysis, print the report, and return the rows."""
    results = run_traffic_light_analysis()
    print_summary_table(results)
    return results


if __name__ == "__main__":
    main()
