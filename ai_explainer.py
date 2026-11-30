"""
MarketPulse - Stage 3: AI Explainer Engine (Google GenAI)
---------------------------------------------------------
Uses the official `google-genai` SDK to generate concise, plain-Hebrew
explanations for stocks flagged as YELLOW or RED by our SQL Traffic Light
engine.

Optimizations & Resilience:
- GREEN stocks bypass the Gemini API completely to save quota and latency.
- Uses a short 10-second HTTP timeout (`10_000` ms) and single-attempt HTTP
  requests so transient 503 spikes fail fast into fallback models.
- Runs all flagged Gemini API calls concurrently via `ThreadPoolExecutor`
  so all tickers finish in a few seconds instead of waiting sequentially.
- If `GEMINI_API_KEY` is missing, still set to the placeholder, or all models
  fail, clean Hebrew fallback messages are returned instead of crashing.
"""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types


# ---------------------------------------------------------------------------
# Configuration & Constants
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

# Load environment variables from `.env` in the project root (if present).
load_dotenv(dotenv_path=ENV_PATH)

# Primary and fallback Gemini Flash models (`gemini-2.5-flash` is retired for
# new API keys). Using a fallback list keeps the pipeline resilient if one
# model experiences temporary 503 high-demand spikes.
MODEL_NAME = "gemini-3.6-flash"
FALLBACK_MODELS = (
    MODEL_NAME,
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
)

# Short 10-second HTTP timeout (google-genai expects milliseconds).
HTTP_TIMEOUT_MS = 10_000
MAX_WORKERS = 5
PLACEHOLDER_API_KEY = "your_api_key_here"

# Standard Hebrew messages used when skipping or falling back from the API.
GREEN_INSIGHT = "יום מסחר רגיל — המניה נעה בהתאם למגמת השוק הכללית."
MISSING_KEY_INSIGHT = "ממתין למפתח Gemini API להפקת הסבר חכם."
API_ERROR_INSIGHT = "לא ניתן היה להפיק הסבר חכם כרגע עקב שגיאת תקשורת מול Gemini API."


# ---------------------------------------------------------------------------
# Client & Prompt Helpers
# ---------------------------------------------------------------------------

def get_api_key() -> str:
    """Return the configured Gemini API key, or an empty string if unset."""
    return os.getenv("GEMINI_API_KEY", "").strip()


def has_valid_api_key() -> bool:
    """Check whether a non-placeholder GEMINI_API_KEY is available."""
    api_key = get_api_key()
    return bool(api_key) and api_key != PLACEHOLDER_API_KEY


def create_genai_client() -> genai.Client | None:
    """
    Initialize the official Google GenAI client if a valid key is configured.
    Configures a 10-second timeout and 1 retry attempt so 503 errors fail fast
    to the fallback model list rather than stalling the app.
    """
    if not has_valid_api_key():
        return None

    try:
        # `genai.Client()` automatically picks up GEMINI_API_KEY from os.environ.
        return genai.Client(
            http_options=types.HttpOptions(
                timeout=HTTP_TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(attempts=1),
            )
        )
    except Exception:
        return None


def build_prompt(company_row: dict[str, Any]) -> str:
    """
    Build a clear, structured prompt asking Gemini to act as a friendly
    financial analyst and explain today's anomaly in 1-2 short Hebrew sentences.
    """
    return (
        "אתה אנליסט פיננסי ידידותי שמסביר נתוני שוק למשקיעים מתחילים.\n"
        "כתוב הסבר קצר, ברור ופשוט בעברית (משפט אחד עד שניים לכל היותר, ללא ז'רגון מקצועי מסובך) "
        "המסביר מדוע המניה בלטה היום ביחס לשוק.\n\n"
        "נתוני המניה ליום המסחר האחרון:\n"
        f"- חברה: {company_row['company_name']} ({company_row['ticker']})\n"
        f"- סקטור: {company_row['sector']}\n"
        f"- שינוי יומי במניה: {company_row['daily_change_pct']:+.2f}%\n"
        f"- שינוי יומי במדד QQQ (נאסד\"ק): {company_row['qqq_change_pct']:+.2f}%\n"
        f"- תשואה עודפת מול QQQ: {company_row['excess_return_pct']:+.2f}%\n"
        f"- יחס מחזור מסחר לממוצע: {company_row['volume_ratio']:.2f}x\n"
        f"- רמת התראה: {company_row['signal_color']} ({company_row['trigger_reason']})\n\n"
        "התמקד במשמעות של הפער מול QQQ ובמחזור המסחר אם הוא חריג. החזר רק את הטקסט בעברית."
    )


# ---------------------------------------------------------------------------
# Public Insight Functions
# ---------------------------------------------------------------------------

def generate_insight(
    company_row: dict[str, Any],
    client: genai.Client | None = None,
) -> str:
    """
    Generate a Hebrew insight string for a single company row.

    - GREEN rows return a fixed Hebrew message without calling Gemini.
    - YELLOW / RED rows query Gemini Flash via `google-genai`.
    - Missing/placeholder API keys or API failures return a graceful fallback.
    """
    signal_color = str(company_row.get("signal_color", "")).upper()

    # Step 1: Short-circuit GREEN days to save API quota and latency.
    if signal_color == "GREEN":
        return GREEN_INSIGHT

    # Step 2: Ensure an API key is configured before attempting a network call.
    if not has_valid_api_key():
        return MISSING_KEY_INSIGHT

    # Step 3: Initialize a client if one wasn't passed in by the caller.
    active_client = client if client is not None else create_genai_client()
    if active_client is None:
        return MISSING_KEY_INSIGHT

    # Step 4: Call Gemini Flash (trying fallback models if one hits a temporary
    # demand spike or timeout) and handle any API or network errors safely.
    prompt = build_prompt(company_row)
    for model_name in FALLBACK_MODELS:
        try:
            response = active_client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            insight_text = (response.text or "").strip()
            if insight_text:
                return insight_text
        except Exception:
            # Fail fast to the next fallback model before returning the fallback message.
            continue

    return API_ERROR_INSIGHT


def enrich_with_ai_insights(
    market_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Take the list of dictionaries produced by `run_traffic_light_analysis()`
    and concurrently enrich each dictionary with an `ai_insight` key.
    """
    if not market_rows:
        return []

    # Create one shared GenAI client (if configured) for all worker threads.
    client = create_genai_client()

    def _enrich_row(row: dict[str, Any]) -> dict[str, Any]:
        enriched_row = dict(row)
        enriched_row["ai_insight"] = generate_insight(enriched_row, client=client)
        return enriched_row

    # Run all rows concurrently in a thread pool while preserving original order.
    worker_count = min(MAX_WORKERS, len(market_rows))
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        return list(executor.map(_enrich_row, market_rows))
