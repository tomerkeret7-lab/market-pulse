"""
MarketPulse - Stage 1: Data Ingestion Script
--------------------------------------------
This script sets up a local SQLite database (`market_pulse.db`),
seeds the `companies` table with 6 Israeli tech stocks plus the QQQ benchmark,
fetches the last 35 calendar days of daily market data via `yfinance`,
cleans and processes the metrics with `pandas`, and stores the results safely
without creating duplicate records.
"""

from datetime import date, timedelta
from pathlib import Path
import sqlite3

import pandas as pd
import yfinance as yf


# ---------------------------------------------------------------------------
# Configuration & Constants
# ---------------------------------------------------------------------------

# Store the SQLite database in the same folder as this script.
DB_PATH = Path(__file__).resolve().parent / "market_pulse.db"

# Fetch 35 calendar days so that after dropping the first day (which has no
# previous day for calculating daily percentage change) and weekends/holidays,
# we retain roughly 20-25+ trading days (~30 calendar days) of complete data.
LOOKBACK_DAYS = 35

# Seed list of companies: (ticker, company_name, sector, founded_year)
COMPANIES = [
    ("MNDY", "Monday.com", "SaaS", 2012),
    ("WIX", "Wix.com", "Web & Cloud", 2006),
    ("S", "SentinelOne", "Cybersecurity", 2013),
    ("LMND", "Lemonade", "InsurTech", 2015),
    ("FVRR", "Fiverr", "Marketplace", 2010),
    ("GLBE", "Global-E", "E-commerce", 2013),
    ("QQQ", "Invesco QQQ", "Benchmark Index", 1999),
]


# ---------------------------------------------------------------------------
# Database Helper Functions
# ---------------------------------------------------------------------------

def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open a connection to the SQLite database with foreign keys enabled."""
    conn = sqlite3.connect(db_path)
    # SQLite disables foreign-key checks by default; turn them on explicitly.
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def create_tables(conn: sqlite3.Connection) -> None:
    """Create the `companies` and `daily_market_data` tables if missing."""
    cursor = conn.cursor()

    # Table 1: Static reference information about each company / ETF.
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS companies (
            ticker TEXT PRIMARY KEY,
            company_name TEXT NOT NULL,
            sector TEXT NOT NULL,
            founded_year INTEGER NOT NULL
        );
        """
    )

    # Table 2: Daily OHLCV-derived market metrics linked to `companies`.
    # The UNIQUE(ticker, trade_date) constraint prevents duplicate rows if this
    # script is executed multiple times on overlapping dates.
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_market_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            trade_date DATE NOT NULL,
            close_price REAL NOT NULL,
            daily_change_pct REAL NOT NULL,
            volume INTEGER NOT NULL,
            FOREIGN KEY (ticker) REFERENCES companies (ticker),
            UNIQUE (ticker, trade_date)
        );
        """
    )

    conn.commit()


def seed_companies(conn: sqlite3.Connection) -> None:
    """Insert the 7 tracked tickers into `companies`, ignoring existing rows."""
    # INSERT OR IGNORE skips rows whose PRIMARY KEY (`ticker`) already exists.
    conn.executemany(
        """
        INSERT OR IGNORE INTO companies (ticker, company_name, sector, founded_year)
        VALUES (?, ?, ?, ?);
        """,
        COMPANIES,
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Market Data Fetching & Cleaning Helpers
# ---------------------------------------------------------------------------

def fetch_stock_history(ticker: str, days: int = LOOKBACK_DAYS) -> pd.DataFrame:
    """
    Download daily price and volume history for a single ticker over the
    last `days` calendar days.
    """
    # `end` in yfinance is exclusive, so add 1 day to include today's bar if available.
    end_date = date.today() + timedelta(days=1)
    start_date = date.today() - timedelta(days=days)

    # Ticker.history returns a DataFrame indexed by trading date with columns
    # like Open, High, Low, Close, Volume, Dividends, and Stock Splits.
    stock = yf.Ticker(ticker)
    history_df = stock.history(
        start=start_date.isoformat(),
        end=end_date.isoformat(),
        interval="1d",
        auto_adjust=False,
    )
    return history_df


def transform_market_data(ticker: str, raw_df: pd.DataFrame) -> list[tuple]:
    """
    Clean raw yfinance DataFrame and convert rows into tuples ready for SQLite.

    Returns a list of tuples:
        (ticker, trade_date, close_price, daily_change_pct, volume)
    """
    if raw_df.empty:
        return []

    # Work on a copy of the relevant columns so we don't mutate the input.
    df = raw_df[["Close", "Volume"]].copy()

    # Ensure rows are sorted chronologically before computing daily % changes.
    df = df.sort_index()

    # Calculate percentage change vs. the previous trading day and round to 2 decimals.
    df["daily_change_pct"] = (df["Close"].pct_change() * 100).round(2)

    # Drop the first row (whose daily_change_pct is NaN) and any incomplete rows.
    df = df.dropna(subset=["Close", "daily_change_pct", "Volume"])

    # Round close price to 2 decimal places and cast volume to standard Python int.
    df["close_price"] = df["Close"].round(2)
    df["volume"] = df["Volume"].astype(int)

    # Convert the DatetimeIndex into clean 'YYYY-MM-DD' strings for SQLite DATE.
    trade_dates = pd.to_datetime(df.index).strftime("%Y-%m-%d")

    # Build a list of tuples matching the INSERT statement column order.
    records = [
        (
            ticker,
            trade_date,
            float(close_price),
            float(daily_change_pct),
            int(volume),
        )
        for trade_date, close_price, daily_change_pct, volume in zip(
            trade_dates,
            df["close_price"],
            df["daily_change_pct"],
            df["volume"],
        )
    ]
    return records


def insert_market_data(conn: sqlite3.Connection, records: list[tuple]) -> int:
    """
    Insert cleaned market records into `daily_market_data` without duplicates.
    Returns the number of new rows actually inserted.
    """
    if not records:
        return 0

    # Track total changes before and after executemany so we know exactly how
    # many new rows were inserted (rows skipped by OR IGNORE aren't counted).
    changes_before = conn.total_changes
    conn.executemany(
        """
        INSERT OR IGNORE INTO daily_market_data (
            ticker, trade_date, close_price, daily_change_pct, volume
        )
        VALUES (?, ?, ?, ?, ?);
        """,
        records,
    )
    conn.commit()
    return conn.total_changes - changes_before


# ---------------------------------------------------------------------------
# Main Orchestration
# ---------------------------------------------------------------------------

def main() -> None:
    """Initialize the database, fetch market data for all tickers, and report results."""
    print(f"Connecting to database: {DB_PATH}")
    conn = get_connection()

    try:
        # Step 1: Ensure tables exist and seed the companies reference table.
        create_tables(conn)
        seed_companies(conn)

        # Step 2: Fetch, transform, and insert daily market data for each ticker.
        inserted_summary: dict[str, int] = {}
        for ticker, company_name, _, _ in COMPANIES:
            print(f"Fetching data for {ticker} ({company_name})...")
            raw_df = fetch_stock_history(ticker)
            records = transform_market_data(ticker, raw_df)
            inserted_count = insert_market_data(conn, records)
            inserted_summary[ticker] = inserted_count

        # Step 3: Print a clear summary of inserted rows per ticker.
        print("\n--- Ingestion Summary ---")
        total_inserted = 0
        for ticker, count in inserted_summary.items():
            print(f"  {ticker:<6}: {count} row(s) inserted")
            total_inserted += count
        print(f"  Total : {total_inserted} row(s) inserted")
        print("-------------------------")

    finally:
        # Always close the database connection, even if an error occurs.
        conn.close()


if __name__ == "__main__":
    main()
