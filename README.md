# Upstox Options OI Dashboard

Current OI behavior: [15 November published-close display correction](CHANGELOG_2026-11-15_PUBLISHED_CLOSE_DISPLAY.md). During trading, OI change uses live broker quotes; outside trading, published Upstox daily closes take priority. [Earlier live V3 investigation and validation](CHANGELOG_2026-11-12_LIVE_UPSTOX_FIX.md).

A vanilla JavaScript dashboard served by FastAPI for Call/Put Open Interest and Change in Open
Interest across NIFTY 50, BANK NIFTY, SENSEX, and the current NSE F&O stock
universe. It uses official Upstox APIs and instrument files; there is no scraping
and no order placement.

## Setup (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` and replace the placeholder:

```dotenv
UPSTOX_ACCESS_TOKEN=your_real_access_token
```

The dashboard also requires `DASHBOARD_USERNAME`, `DASHBOARD_PASSWORD_SALT`,
and `DASHBOARD_PASSWORD_HASH` as described in `.env.example`. This machine's
ignored `.env` already has those settings. The real `.env` is ignored by Git.
Upstox access tokens are short-lived, so
replace the value after generating a fresh token through your Upstox Developer
app login flow whenever authentication expires.

## PostgreSQL snapshots

The dashboard and collector use PostgreSQL for raw snapshots. Configure a
database owned by the application role, then set its connection URL in the
ignored `.env` file:

```dotenv
DATABASE_URL=postgresql+psycopg2://oi_app:<PASSWORD>@127.0.0.1:5432/upstox_oi_dev
TRACKED_SYMBOLS=ALKEM
COLLECTOR_INTERVAL_MINUTES=5
```

The collector creates the three tables and indexes on first start. It requires
`DATABASE_URL`; `DATABASE_PATH` is no longer read. Keep the password out of
source control. If it contains URL special characters, percent-encode them.

Then verify an ALKEM futures/5300 CE/5300 PE round trip:

```powershell
py test_database.py
```

The smoke test removes its uniquely named rows after reading them back. The
collector runs independently from the dashboard server.

## Local development on this machine

PostgreSQL 18 is installed as the `postgresql-x64-18` Windows service. The
ignored local `.env` already connects `oi_app` to `upstox_oi_dev` on
`127.0.0.1:5432`; it also has the VM dashboard-login settings and current
Upstox credentials. The local database is separate from the VM database.
Do not replace `.env` with `.env.example` during normal development.

From this project directory in PowerShell:

```powershell
.\.venv\Scripts\python.exe test_database.py
.\.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8501
```

Open `http://127.0.0.1:8501` and use the same dashboard login as on the VM.
The main FastAPI view shows spot, futures and call/put OI history alongside the
option table. Live option profiles, PCR/concentration metrics, futures build-up
and rolling positioning are retained in the collapsed **Archived analysis**
section. Charts use a locally served Apache ECharts 6.0.0 build: drag the zoom
tool to select a time range, use the slider or mouse wheel to zoom, and use
Restore to return to the full range. Charts resize and reflow on narrow screens.
To stop a foreground FastAPI process, press Ctrl+C. Run `.\.venv\Scripts\python.exe collector.py
--once` to check collector startup without writing after market hours. During
market hours, `.\.venv\Scripts\python.exe collector.py --no-backfill` runs the
five-minute collector; avoid leaving both local and VM collectors running for
the full F&O universe unless you intend the duplicate Upstox API traffic.

### Replacing a local Streamlit server

FastAPI and Streamlit cannot listen on the same port. If Windows reports that
port 8501 is already in use, identify the listener, stop the old Streamlit
process, then start FastAPI:

```powershell
netstat -ano | Select-String ':8501'
taskkill /PID <PID_FROM_NETSTAT> /F
.\.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8501
```

Confirm the replacement at `http://127.0.0.1:8501`, then run the read-only
live check in a separate terminal:

```powershell
.\.venv\Scripts\python.exe verify_live_api.py
```

## VM PostgreSQL deployment

The Oracle VM runs PostgreSQL 18. The OI collector and dashboard use the
following database as their live snapshot store:

```text
Host: 127.0.0.1
Port: 5432
Database: upstox_oi_dev
Role: oi_app
Owner: oi_app
```

Connect on the VM without placing credentials in commands, documentation, or
source control:

```bash
psql -h 127.0.0.1 -U oi_app -d upstox_oi_dev
```

Enter the `oi_app` password only at the prompt. The password must be kept in a
private secret store or an ignored `.env` file, never in this repository.

The cutover started with empty PostgreSQL tables. No historical SQLite rows were
imported. The old SQLite file remains on the VM only as a rollback artifact;
new snapshots go to PostgreSQL. See
`README_Oracle_VM_Upstox_Deployment.md` for service and backup commands.

### VM cutover checklist

The detailed VM instructions are in
[`README_Oracle_VM_Upstox_Deployment.md`](README_Oracle_VM_Upstox_Deployment.md).
In summary: install the dependencies, copy `upstox-dashboard.service` to
`/etc/systemd/system/`, reload systemd, restart `upstox-dashboard`, and run
`verify_live_api.py`. The service runs `uvicorn` on port 8501, which is also
the target of the existing HTTPS reverse proxy. The collector service is unchanged.

## Snapshot collector

### OI display in lots

The FastAPI dashboard displays all futures and option OI, daily OI changes, and
rolling OI changes in lots. Raw Upstox quantities remain stored in PostgreSQL.
Each contract's `lot_size` comes from Upstox's derivative instrument master or
option contract metadata and is stored with each snapshot. Historical conversion
uses the lot size recorded for that snapshot. Conversion is raw OI divided by
that size. Prices, volume, percentage changes, and snapshot row counts keep
their existing units. The API retains raw OI fields and adds `*_lots` fields
and `analytics_lots` for display. Missing or inconsistent conversions return null
with an `oi_lot_issues` list, and the UI shows an unavailable value.

After updating code, `create_schema()` adds nullable lot-size columns. Populate
existing rows from exact matching contract metadata with:

```powershell
python sync_lot_sizes.py --dry-run
python sync_lot_sizes.py
# Recover older expired options when the configured Upstox access permits it:
python sync_lot_sizes.py --include-expired
```

The sync matches instrument key, expiry, symbol, and (for options) underlying,
strike, and option type. It fills missing lot sizes and preserves raw OI and
existing sizes. Updates commit per stored symbol. Renamed symbols are accepted
only when the stable underlying instrument key matches. Expired options can use
the verified expired-contract API with `--include-expired`; unavailable contract
metadata leaves the conversion unverified.

### Schedule

Set `TRACKED_SYMBOLS=ALKEM` and `COLLECTOR_INTERVAL_MINUTES=5` in `.env`.
During market hours, start the continuous collector with:

```powershell
python collector.py
```

The five-minute schedule runs from 09:15 through 15:40 IST for NSE equity
derivatives. The 15:40 run stores the closing quote, while Upstox historical
five-minute candles are timestamped by their start time through 15:35. The
backfill keeps the last cash spot close alongside those final derivatives
candles when the spot feed has stopped.

At each cycle the collector batches spot and nearest-futures quotes into full-
quote requests of up to 500 instrument keys, then requests each target's option
chain separately. With the current 216 targets, all 432 spot/futures keys fit in
one full-quote request.

It stores the nearest-expiry option chain every five minutes, expiry #2 every
30 minutes, and expiry #3 every 40 minutes. The latter two polls rotate through
target groups so they do not all run at once. All expiries are stored in the same
option snapshot table under their actual expiry date; older expiries are not
polled by this schedule.

Run one session-aware cycle with `python collector.py --once`. Outside the NSE
session it exits without collecting. `--force` is available only for explicit
connectivity testing and stores the latest available quote in the current
five-minute bucket. The collector never depends on a dashboard refresh.

To verify two five-minute database buckets without writing fake production
history, run `python test_collector.py`; its uniquely named rows are removed at
the end of the test.

## Rolling historical calculations

`services/historical_oi.py` calculates database-derived 5m, 15m, 30m, 60m, or
Since Open option OI changes and futures price/OI changes. It uses the closest
snapshot at or before the requested baseline within a six-minute tolerance.
Missing history returns `None`, never a fabricated zero. The legacy chart test
`python test_historical_oi.py` requires `requirements.streamlit-legacy.txt`.

Use **Capture live data** during market hours to store a fresh snapshot, or
**Pull today’s full history** later the same evening to fill missing 5-minute
futures and selected option strike snapshots from Upstox candles. The pull is
limited to today, skips timestamps already stored, and reloads the charts when
it finishes. **Reload dashboard** refreshes the view. Instrument
data is cached for six hours in the API process; live market data is not cached.

The interface is optimized as a compact dark trading terminal. Its default view
shows ATM ±3 strikes, with optional ±1 and ±2 ranges and automatic refresh at
one, three, or five-minute intervals.

## FastAPI endpoints

FastAPI serves the browser UI at `/` and exposes live-data and historical-data
services at `/api`:

```powershell
python -m uvicorn api.server:app --host 127.0.0.1 --port 8000
```

Every `/api` route requires HTTP Basic credentials from `DASHBOARD_USERNAME`
and the existing `DASHBOARD_PASSWORD_SALT` / `DASHBOARD_PASSWORD_HASH`. Use HTTPS
before exposing the API beyond localhost; the Upstox token stays server-side.
Interactive route documentation is available at `http://127.0.0.1:8000/docs`.

| Route | Data returned |
| --- | --- |
| `GET /api/instruments?kind=index` (or `stock`) | Selectable instruments |
| `GET /api/expiries?kind=index&symbol=NIFTY%2050` | Available option expiries |
| `GET /api/market/overview?kind=index&symbol=NIFTY%2050&expiry=YYYY-MM-DD&strikes=7` | Live spot, ATM, and option rows |
| `GET /api/history?symbol=NIFTY%2050&expiry=YYYY-MM-DD&strikes=5300&sampling_minutes=5` | Stored daily and rolling futures/options OI series, including futures build-up inputs |
| `POST /api/capture` | Capture the selected instrument during market hours |
| `POST /api/backfill/today` | Fill missing 5-minute futures and selected option candles for today |

`/api/history` accepts repeated `strikes` parameters and an optional
`trading_date=YYYY-MM-DD` (default: the latest stored session for the instrument,
up to today in IST). This keeps Friday's charts visible over a weekend and
switches to the new session once a snapshot is stored. It reads PostgreSQL; the
other GET routes use the existing Upstox client. `POST /api/capture` stores a
snapshot through the existing collector service; no endpoint places orders.
Run `python -m unittest test_api.py -v` for isolated parity checks, and
`python verify_live_api.py` for a read-only check against current Upstox data
and today's PostgreSQL snapshots. The latter does not start a public server.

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

## Collector references

- [10 November closing OI changes: behavior, code map, validation, rate limits and deployment](CHANGELOG_2026-11-10_OI_CLOSING_FIX.md)
- [REST polling schedules and rate statistics](UPSTOX_COLLECTOR_RATE_STATS.txt)
- [WebSocket limits and proposed granular OI watchlist](README_WebSocket_Research.md)

## Structure

```text
web/                      Vanilla JavaScript, HTML, and CSS dashboard
api/server.py             FastAPI routes and authentication
app.py                    Legacy Streamlit UI (rollback only)
api/upstox_client.py      HTTP client and API error handling
services/instruments.py   Index keys and NSE F&O stock universe
services/option_chain.py  Expiry extraction
services/oi_analysis.py   OI parsing, ATM window and calculations
components/              Legacy Streamlit display components
utils/helpers.py          Number/time formatting
phase1_test.py            Retained Phase 1 connectivity proof
```

## Broker daily closing OI (2026-11-10)

Futures end-of-day OI is read from Upstox V3 historical candles with `days/1`,
using the daily record's seventh element. Minute candles and the final stored
snapshot are never eligible as a previous-day closing baseline. Daily records
are stored separately in `daily_closing_oi`, keyed by contract and trading date,
with source and retrieval time. A zero daily OI remains valid. Historical
refreshes use the broker expired-instrument daily endpoint for expired contracts,
including the expiry in the key to avoid reusing a current contract token.

The futures summary displays the broker daily close after the session, with its
source and baseline date. If publication is missing it displays Pending. The
intraday chart retains the observations from that day, recalculating daily OI
change against the previous broker daily close. Its final observation can differ
from the published daily closing value. Intraday rolling changes retain their
snapshot-to-snapshot meaning. Option-chain `prev_oi` remains broker supplied;
option backfill now also uses daily historical OI as its baseline.

The collector refreshes futures and options daily records at 08:45, 18:45 and 21:45
IST every calendar day, using the trading calendar to select sessions, including revisions. Current-day daily records are eligible
from 18:30 IST. Missing records are retried; no intraday fallback is substituted.
Run an initial refresh or repair historical coverage with:

```powershell
python sync_closing_oi.py --from-date 2026-10-01
python sync_closing_oi.py --symbol SAGILITY --from-date 2026-10-01
python -m unittest test_closing_oi test_api test_oi_units
```

Validation: direct Upstox `days/1` data for Sagility contract `NSE_FO|61701`
(expiry 2026-11-23) returned 105,156,000 units for 2026-10-30 and 104,268,000
units for 2026-11-02: 8,763 and 8,689 lots at 12,000 units/lot, or -74 lots.
The last intraday observation on 2026-11-02 is 117,204,000 units (9,767 lots),
which is +1,004 lots against that same official prior-day baseline. The old
stored daily delta was -582 lots. These are different observations: the broker
daily close is shown explicitly rather than relabelling the intraday endpoint.
NSE final bhavcopy downloads timed out during verification, so this validation
is against the broker endpoint, not an independent NSE certification.

Broker reference: https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/

## Options closing OI and holiday sessions (2026-11-10)

CE and PE closing OI now come from `/v2/market/oi`, requested for the exact
underlying, expiry and trading date. One response supplies all strikes. Values
are stored by option contract/date with source `UPSTOX_OPTION_DAILY`. This was
cross-checked against the individual daily historical candle endpoint.

After the session, the options table, analytics and ATM summaries use these
closing records. Intraday charts remain intraday observations and use the
verified previous daily closing baseline when available. Missing closing OI
remains pending; it is never filled with the last intraday candle.

The bulk OI endpoint carries the previous session forward if a holiday is
requested. The app now caches the broker market calendar, blocks collection
and manual backfill on closed days, and excludes holiday-stamped observations
from the default history selection. It preserves those original observations.
The dashboard shows the actual session date and explains a holiday closure.
Special trading sessions such as 8 November's Sunday Muhurat session count as
trading days, including when selecting the previous OI baseline.

Scheduled refreshes cover futures and options. Options are refreshed in batches
by underlying, expiry and day for the latest two trading sessions, while a
selected view can fetch missing closes for its contracts on demand.

```powershell
python sync_option_closing_oi.py --from-date 2026-11-08 --to-date 2026-11-09
python -m unittest test_closing_oi test_option_closing_oi test_api test_oi_units
```

For Sagility 43 strike, expiry 23 November, the 9 November broker closes are:
CE 4,176,000 units / 348 lots, change -106 lots from 8 November; PE 4,920,000
units / 410 lots, change -55 lots. The final intraday observations were 449 CE
lots and 407 PE lots, so treating them as published closing OI was incorrect.
10 November is Diwali-Balipratipada: no new exchange session or daily candle.
The dashboard uses the 9 November session, not repeated quotes timestamped on
the holiday.

References:
- https://upstox.com/developer/api-documentation/get-oi/
- https://upstox.com/developer/api-documentation/get-market-holidays/
- https://www.nseindia.com/resources/exchange-communication-holidays?apiversion=v2
