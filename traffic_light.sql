-- =============================================================================
-- MarketPulse - Stage 2: SQL Traffic Light Analytics Engine
-- =============================================================================
-- Purpose:
--   Evaluate the 6 Israeli tech companies on the most recent trading day
--   relative to the QQQ (Nasdaq-100) benchmark and their own historical volume.
--
-- Output:
--   One row per company (excluding QQQ), tagged with a `signal_color`
--   ('RED', 'YELLOW', or 'GREEN') and a human-readable `trigger_reason`.
-- =============================================================================

-- A Common Table Expression (CTE) pipeline lets us break a complex calculation
-- into small, readable steps using WITH ... AS (...).

WITH latest_day AS (
    -- Step 1: Find the most recent trade_date stored in daily_market_data.
    -- MAX(trade_date) works reliably because dates are stored as 'YYYY-MM-DD'.
    SELECT MAX(trade_date) AS max_date
    FROM daily_market_data
),

qqq_benchmark AS (
    -- Step 2: Pull QQQ's daily_change_pct on that exact latest trade_date.
    -- We will subtract this from each company's return to isolate company-
    -- specific movement from broader market movement.
    SELECT
        d.trade_date,
        d.daily_change_pct AS qqq_change_pct
    FROM daily_market_data AS d
    INNER JOIN latest_day AS ld
        ON d.trade_date = ld.max_date
    WHERE d.ticker = 'QQQ'
),

historical_volume AS (
    -- Step 3: Compute each ticker's average daily trading volume across all
    -- available days in daily_market_data (our ~23-day historical baseline).
    -- GROUP BY ticker collapses all dates for a ticker into one summary row.
    SELECT
        ticker,
        AVG(volume) AS avg_volume
    FROM daily_market_data
    GROUP BY ticker
),

combined_metrics AS (
    -- Step 4: Combine latest-day metrics for the 6 Israeli tech companies with:
    --   - `companies` table for company_name and sector
    --   - `qqq_benchmark` for the Nasdaq benchmark return on the same date
    --   - `historical_volume` for each stock's baseline average volume
    SELECT
        d.trade_date,
        d.ticker,
        c.company_name,
        c.sector,
        d.close_price AS latest_close,
        d.daily_change_pct,
        q.qqq_change_pct,
        -- Excess return = company's % change minus QQQ's % change.
        ROUND(d.daily_change_pct - q.qqq_change_pct, 2) AS excess_return_pct,
        d.volume AS latest_volume,
        ROUND(hv.avg_volume, 0) AS avg_volume,
        -- Cast volume to REAL so SQLite performs floating-point division
        -- instead of integer division; NULLIF guards against divide-by-zero.
        ROUND(
            CAST(d.volume AS REAL) / NULLIF(hv.avg_volume, 0),
            2
        ) AS volume_ratio
    FROM daily_market_data AS d
    -- Keep only rows from the most recent trading day.
    INNER JOIN latest_day AS ld
        ON d.trade_date = ld.max_date
    -- Attach descriptive metadata from the companies reference table.
    INNER JOIN companies AS c
        ON d.ticker = c.ticker
    -- Attach QQQ's return for that same day.
    INNER JOIN qqq_benchmark AS q
        ON d.trade_date = q.trade_date
    -- Attach each company's average historical volume.
    INNER JOIN historical_volume AS hv
        ON d.ticker = hv.ticker
    -- Exclude QQQ itself from the final company report.
    WHERE d.ticker != 'QQQ'
)

-- Step 5: Apply deterministic Traffic Light rules using CASE WHEN.
-- Note: SQLite evaluates WHEN clauses from top to bottom and stops at the
-- first match, so RED thresholds are checked before YELLOW thresholds.
SELECT
    trade_date,
    ticker,
    company_name,
    sector,
    latest_close,
    daily_change_pct,
    qqq_change_pct,
    excess_return_pct,
    latest_volume,
    CAST(avg_volume AS INTEGER) AS avg_volume,
    volume_ratio,
    CASE
        WHEN ABS(excess_return_pct) >= 3.0 OR volume_ratio >= 1.8 THEN 'RED'
        WHEN ABS(excess_return_pct) >= 1.5 OR volume_ratio >= 1.3 THEN 'YELLOW'
        ELSE 'GREEN'
    END AS signal_color,
    -- Summarize which threshold(s) triggered the assigned signal color.
    CASE
        WHEN ABS(excess_return_pct) >= 3.0 AND volume_ratio >= 1.8
            THEN 'Sharp move vs QQQ & high volume'
        WHEN ABS(excess_return_pct) >= 3.0
            THEN 'Sharp move vs QQQ'
        WHEN volume_ratio >= 1.8
            THEN 'Very high trading volume'
        WHEN ABS(excess_return_pct) >= 1.5 AND volume_ratio >= 1.3
            THEN 'Moderate move vs QQQ & elevated volume'
        WHEN ABS(excess_return_pct) >= 1.5
            THEN 'Moderate move vs QQQ'
        WHEN volume_ratio >= 1.3
            THEN 'High trading volume'
        ELSE 'Normal market movement'
    END AS trigger_reason
FROM combined_metrics
-- Sort so RED alerts appear first, then YELLOW, then GREEN,
-- ordered by largest absolute excess return within each color tier.
ORDER BY
    CASE
        WHEN ABS(excess_return_pct) >= 3.0 OR volume_ratio >= 1.8 THEN 1
        WHEN ABS(excess_return_pct) >= 1.5 OR volume_ratio >= 1.3 THEN 2
        ELSE 3
    END,
    ABS(excess_return_pct) DESC,
    ticker ASC;
