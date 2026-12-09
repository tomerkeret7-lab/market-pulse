# MarketPulse — Smart Traffic Light Analytics for Israeli Tech Stocks

**MarketPulse** is an end-to-end Product & Data Analytics portfolio project that monitors **6 Israeli tech companies listed on US exchanges** (`MNDY`, `WIX`, `S`, `LMND`, `FVRR`, `GLBE`) against the **Nasdaq-100 (`QQQ`) benchmark**, flags abnormal daily moves using deterministic SQL rules, explains *why* flagged stocks stood out in plain Hebrew using **Google Gemini AI**, and serves everything on a clean RTL web dashboard.

---

## סקירה קצרה (Hebrew Overview)

**MarketPulse** היא מערכת אנליטיקה מקצה לקצה שעוקבת אחרי 6 מניות טכנולוגיה ישראליות הנסחרות בארה"ב מול מדד הייחוס **QQQ**:
- **שליפת נתונים וניקוי:** הורדת נתוני מסחר יומיים בעזרת `yfinance` ו־`pandas` ושמירה בטבלאות מנורמלות ב־SQLite ללא כפילויות.
- **מנוע רמזור ב־SQL:** השוואת הביצועים היומיים של כל מניה למדד QQQ ולנפח המסחר הממוצע שלה, וסיווג לאותות `RED` (חריגה חדה), `YELLOW` (שווה הצצה) ו־`GREEN` (יום רגיל).
- **הסברים חכמים בעברית:** הפקת תובנות קצרות וברורות בעברית באמצעות **Google Gemini API** רק עבור מניות שקיבלו התראת `RED` או `YELLOW` (כדי לחסוך בעלויות ובזמן ריצה).
- **לוח בקרה (Dashboard):** ממשק ווב רספונסיבי ב־Flask + Tailwind CSS עם תמיכה מלאה ב־RTL וכפתור רענון נתונים בלחיצה אחת.

---

## The Problem Solved

Looking at raw daily stock percentages in isolation can be misleading:
- A stock rising `+3.4%` on a day when the Nasdaq (`QQQ`) rose `+2.7%` is just moving with the broader market.
- A stock staying flat (`+0.1%`) when `QQQ` surges `+2.7%` actually underperformed the market by `-2.6%`.

**MarketPulse** separates **company-specific anomalies** from **market-wide moves** by computing **excess return vs. `QQQ`** and **volume ratio vs. historical average**, then translates those signals into plain-language insights.

---

## System Architecture

```text
+-----------------------------------+
| 1. Data Ingestion (fetch_data.py) |
|    yfinance + pandas              |
+-----------------+-----------------+
                  |
                  v
+-----------------------------------+
| 2. Storage (market_pulse.db)      |
|    SQLite: companies,             |
|    daily_market_data              |
+-----------------+-----------------+
                  |
                  v
+-----------------------------------+
| 3. SQL Analytics Engine           |
|    traffic_light.sql +            |
|    analyze_market.py              |
|    (RED / YELLOW / GREEN)         |
+-----------------+-----------------+
                  |
                  v
+-----------------------------------+
| 4. AI Explainer (ai_explainer.py) |
|    google-genai (Gemini Flash)    |
|    Concurrent Hebrew insights     |
+-----------------+-----------------+
                  |
                  v
+-----------------------------------+
| 5. Web Showcase (app.py)          |
|    Flask + Tailwind CSS (RTL)     |
+-----------------------------------+
```

### Tracked Companies
| Ticker | Company | Sector |
| :--- | :--- | :--- |
| `MNDY` | Monday.com | SaaS |
| `WIX` | Wix.com | Web & Cloud |
| `S` | SentinelOne | Cybersecurity |
| `LMND` | Lemonade | InsurTech |
| `FVRR` | Fiverr | Marketplace |
| `GLBE` | Global-E | E-commerce |
| `QQQ` | Invesco QQQ | Benchmark Index |

### Traffic Light Rules (`traffic_light.sql`)
- **`RED` (חריגה חדה):** `ABS(excess_return_pct) >= 3.0` OR `volume_ratio >= 1.8`
- **`YELLOW` (שווה הצצה):** `ABS(excess_return_pct) >= 1.5` OR `volume_ratio >= 1.3`
- **`GREEN` (יום רגיל):** All other trading days (skips Gemini API calls to save quota & latency)

---

## AI Agent Skill (Agensi.io)

In addition to the Flask web dashboard, MarketPulse's core SQL Traffic Light engine is packaged and published live as an **AI Agent Skill** (**Market Pulse Israeli Tech**) on Agensi.io:

- **Creator Profile & Skill Listing:** [https://www.agensi.io/creators/tomer-keret](https://www.agensi.io/creators/tomer-keret)
- **Self-Contained Architecture:** Uses an in-memory SQLite database (`:memory:`), embedded company metadata, and the CTE Traffic Light query to output structured JSON signals (`RED`, `YELLOW`, `GREEN`) directly for AI agent consumption.

---

## Project Structure

```text
market-pulse/
├── fetch_data.py          # Stage 1: Fetches 35 days of market data & seeds SQLite
├── traffic_light.sql      # Stage 2: CTE-based SQLite query computing traffic light signals
├── analyze_market.py      # Stage 2: Executes traffic_light.sql & formats terminal summary
├── ai_explainer.py        # Stage 3: Concurrent Gemini AI Hebrew insights + safe fallbacks
├── run_pipeline.py        # Stage 3: CLI runner combining SQL analytics + AI insights
├── app.py                 # Stage 4: Flask web server (GET /, POST /refresh)
├── templates/
│   └── index.html         # Stage 4: Responsive RTL Tailwind CSS dashboard
├── requirements.txt       # Python dependencies
├── .env.example           # Template for GEMINI_API_KEY
└── .gitignore             # Excludes .env, .venv/, __pycache__/, and *.db
```

---

## Setup & Run Instructions

### 1. Clone the repository & create a virtual environment
```powershell
git clone <your-repo-url>
cd market-pulse
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure your Gemini API key
Copy `.env.example` to `.env` and paste your Google AI Studio API key:
```powershell
Copy-Item .env.example .env
```
Edit `.env`:
```env
GEMINI_API_KEY=your_api_key_here
```
*(If no API key is configured, the pipeline still runs cleanly and displays a Hebrew placeholder message.)*

### 3. Populate the local SQLite database
```powershell
python fetch_data.py
```

### 4. Run the CLI analytics pipeline (optional)
```powershell
python analyze_market.py   # SQL Traffic Light table only
python run_pipeline.py     # SQL Traffic Light + Gemini AI Hebrew insights
```

### 5. Launch the Web Dashboard
```powershell
python app.py
```
Open **http://127.0.0.1:5000** in your browser. Use the **רענן נתונים (Refresh Data)** button at the top right to pull fresh market data on demand.
