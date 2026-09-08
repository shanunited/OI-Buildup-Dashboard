# Upstox Options OI Dashboard

A read-only Streamlit dashboard for Call/Put Open Interest and Change in Open
Interest across NIFTY 50, BANK NIFTY, SENSEX, and the current NSE F&O stock
universe. It uses official Upstox APIs and instrument files; there is no scraping
and no order placement.

## Setup (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and replace the placeholder:

```dotenv
UPSTOX_ACCESS_TOKEN=your_real_access_token
```

The real `.env` is ignored by Git. Upstox access tokens are short-lived, so
replace the value after generating a fresh token through your Upstox Developer
app login flow whenever authentication expires.

## PostgreSQL snapshot foundation

Create a PostgreSQL database (for example, `upstox_oi`) and add its SQLAlchemy
connection URL to `.env`:

```dotenv
DATABASE_URL=postgresql+psycopg2://postgres:your_password@localhost:5432/upstox_oi
TRACKED_SYMBOLS=ALKEM
COLLECTOR_INTERVAL_MINUTES=5
```

Alternatively, omit `DATABASE_URL` and use split settings. This is easier when
the password contains characters such as `@` because no URL encoding is needed:

```dotenv
DB_HOST=localhost
DB_PORT=5432
DB_NAME=upstox_oi
DB_USER=postgres
DB_PASSWORD=your_postgres_password
```

Then create the schema and verify an ALKEM futures/5300 CE/5300 PE round trip:

```powershell
py test_database.py
```

The smoke test removes only its uniquely named test snapshot rows after reading
them back. The three tables and their indexes remain. The collector is
run independently from Streamlit.

## Snapshot collector

Set `TRACKED_SYMBOLS=ALKEM` and `COLLECTOR_INTERVAL_MINUTES=5` in `.env`.
During market hours, start the continuous collector with:

```powershell
python collector.py
```

Run one session-aware cycle with `python collector.py --once`. Outside the NSE
session it exits without collecting. `--force` is available only for explicit
connectivity testing and stores the latest available quote in the current
five-minute bucket. The collector never depends on a Streamlit refresh.

To verify two five-minute database buckets without writing fake production
history, run `python test_collector.py`; its uniquely named rows are removed at
the end of the test.

## Rolling historical calculations

`services/historical_oi.py` calculates database-derived 5m, 15m, 30m, 60m, or
Since Open option OI changes and futures price/OI changes. It uses the closest
snapshot at or before the requested baseline within a six-minute tolerance.
Missing history returns `None`, never a fabricated zero. Verify the 5m and 15m
calculations with `python test_historical_oi.py`.

## Run

```powershell
py phase1_test.py
streamlit run app.py
```

Use **Refresh Data** to fetch a fresh spot and option-chain snapshot. Instrument
data is cached for six hours and contract lists for 15 minutes; live market data
is not cached.

The interface is optimized as a compact dark trading terminal. Its default view
shows ATM ±3 strikes, with optional ±5 and ±10 ranges and automatic refresh at
one, three, or five-minute intervals.

## Data semantics and API limitation

The documented Upstox option-chain API returns `oi` and `prev_oi`, so the app
uses `change_oi = oi - prev_oi`. It never infers OI change from price movement.
The current documented REST API does not provide arbitrary historical/intraday
Change OI intervals, so Date is fixed to today and the interval is explicitly
shown as **Previous close → current** rather than presenting misleading choices.

Official resources used:

- `GET /v2/option/contract`
- `GET /v2/option/chain`
- `GET /v3/market-quote/ltp`
- Daily NSE JSON instrument master from Upstox Assets

PCR and maximum-strike metrics are calculated over the currently displayed
strike range. OI concentrations are contextual observations, not guaranteed
support or resistance.

## Structure

```text
app.py                    Streamlit UI and caching
api/upstox_client.py      HTTP client and API error handling
services/instruments.py   Index keys and NSE F&O stock universe
services/option_chain.py  Expiry extraction
services/oi_analysis.py   OI parsing, ATM window and calculations
components/charts.py      Plotly charts
components/metrics.py     Metrics and interpretation panel
utils/helpers.py          Number/time formatting
phase1_test.py            Retained Phase 1 connectivity proof
```
