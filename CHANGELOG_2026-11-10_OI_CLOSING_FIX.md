# Upstox OI dashboard: closing OI and trading-calendar changes

Implemented and deployed on 10 November 2026. This document describes the completed futures and options changes at a higher level, with file references for maintenance.

## 1. What changed for the user

The dashboard now distinguishes a **published broker daily closing OI** from the **last observed intraday OI**. Those values can differ substantially.

- Futures closing summaries use the broker's daily historical record.
- CE and PE closing summaries, the options table, and its aggregate analytics use date-specific broker closing OI.
- Daily OI change uses the previous trading session's closing OI for the same contract.
- Intraday charts retain the observations actually collected during that session. Their final point is not relabelled as an official daily close.
- Closing values show the session date and source. Unavailable closing values remain pending rather than being replaced with a minute candle.
- Exchange holidays no longer create a displayed trading session from repeated quotes. The latest actual session is shown instead.

The active application is `/opt/upstox-oi-dashboard` on the VM. Its two services are:

| Service | Responsibility |
| --- | --- |
| `upstox-dashboard.service` | FastAPI backend and browser dashboard, served on port 8501 |
| `upstox-collector.service` | Background market-data collection and scheduled closing-data refreshes |

## 2. Closing data and calculations

### Futures

Previously, the prior day's last stored snapshot, or the final available minute candle, could become the next day's closing-OI baseline. That is now replaced with a broker daily record.

Current contracts use Upstox V3 historical candles with `days/1`. Expired contracts use the expired-instrument historical endpoint with interval `day`, qualifying the instrument key with the expiry date. Daily OI is read from the seventh candle element.

Daily records are checked for the requested date range, a valid daily timestamp, and a nonnegative whole OI quantity. Zero is valid; missing, fractional, negative, or malformed quantities are rejected.

### Options

Options closing data use `GET /v2/market/oi`, with the exact underlying, expiry and trading date. A response returns call and put OI across many strikes, so the application can refresh an expiry in one request rather than making a request for every CE and PE contract.

The response expiry is checked before values are mapped to stored contract keys. Missing strikes or missing sides are not assumed to have zero OI. Individual daily historical endpoints were used to cross-check representative bulk values.

For intraday option changes, broker `prev_oi` remains an eligible source. When a stored daily baseline is available, history calculations use that verified daily record. Option backfill also obtains its baseline from daily records rather than minute candles.

### Shared storage and formulas

An additive PostgreSQL table, `daily_closing_oi`, stores:

| Field | Meaning |
| --- | --- |
| `instrument_key`, `trading_date` | Composite primary key: exact contract and session |
| `oi` | Broker quantity before lot conversion |
| `close_price`, `volume` | Optional fields supplied by historical candles; not supplied by the bulk options OI response |
| `source` | `UPSTOX_DAILY`, `UPSTOX_EXPIRED_DAILY`, or `UPSTOX_OPTION_DAILY` |
| `fetched_at` | Retrieval time, separate from the trading date |

Refreshes upsert by contract/date, allowing broker revisions to replace a previous daily record. Intraday OI observations are preserved separately.

```text
Daily OI change = current OI - previous trading-session closing OI
Displayed lots = broker quantity / verified contract lot size
```

Whole-lot conversion must be exact. Unknown lot sizes and non-divisible quantities remain unavailable instead of being rounded. Expiry and contract identity prevent baselines from being borrowed across contract rollovers.

## 3. Trading dates, holidays and refresh schedules

The application now reads the broker market calendar and caches its public data in `output/market-calendar.json`. The cache is refreshed after six hours when needed. Trading decisions use the relevant equity-derivatives exchange calendar, including special opening and closing times.

This fixed two observed cases:

- **8 November:** Sunday Muhurat trading counts as a session and can be the previous-close baseline for Monday.
- **10 November:** Diwali-Balipratipada is a trading holiday. Existing repeated quotes stamped with this date are retained in storage but excluded from the default displayed session. Explicit requests for that closed day return a closed-session result.

Collection and manual capture/backfill are blocked on closed days. The intraday scheduler now considers every calendar day, with the session check deciding whether collection is allowed. Its existing regular scheduling range remains 09:15–15:40 IST; special sessions outside that range would require a scheduling adjustment.

Closing refreshes run at **08:45, 18:45 and 21:45 IST**, every calendar day. The combined job refreshes futures and options. Futures normally revisit the recent 20-calendar-day window; options normally revisit the latest two trading sessions. A selected view can fetch missing option closes on demand.

The application uses **18:30 IST as its current-day publication eligibility policy**. This is an application choice, not a guaranteed broker publication time. A missing record remains pending and can be picked up by a later refresh.

## 4. API and browser behavior

`/api/history` now exposes separate closing-state payloads for futures and options. It also supplies the latest futures snapshot independently of chart sampling. Switching between 5-, 15- and 30-minute charts therefore does not change the closing value or accidentally hide the latest summary.

The default history date skips closed days. `/api/market/overview` identifies whether the OI is intraday or daily-close data and provides the actual OI trading date and a market-status explanation.

The browser uses those fields to:

- display broker closing OI in the futures and ATM CE/PE summaries after the session;
- replace options-table OI and daily changes with daily closing values after the session, including its OI aggregates and PCR calculations;
- label the options table with the closing session date;
- explain a holiday and disable live capture;
- label quote retrieval time separately from the OI session date;
- identify the time-series charts as intraday observations.

The JavaScript asset version was updated so browsers request the revised UI code.

## 5. Code changes by file

| File | Higher-level change |
| --- | --- |
| [database/models.py](database/models.py) | Added the `DailyClosingOI` model and separate daily-closing storage. |
| [services/closing_oi.py](services/closing_oi.py) — new | Fetches and validates daily futures/expired-contract records; stores daily closes; resolves previous closes; builds closing-state responses. |
| [services/option_closing_oi.py](services/option_closing_oi.py) — new | Fetches bulk CE/PE daily OI, validates expiry, maps strikes to contracts, loads missing closes and prepares option closing states. |
| [services/market_calendar.py](services/market_calendar.py) — new | Caches the broker calendar and resolves trading days, special sessions and the previous trading day. |
| [services/market_session.py](services/market_session.py) | Applies calendar closures and special-session times to collection eligibility. |
| [services/snapshot_collector.py](services/snapshot_collector.py) | Replaced the futures final-snapshot baseline with a daily-close baseline; missing baselines can be retried and stored revisions are picked up. |
| [services/backfill_service.py](services/backfill_service.py) | Uses daily closing OI for futures and options backfill baselines and persists the retrieved daily records. |
| [services/historical_oi.py](services/historical_oi.py) | Recalculates daily-change history against daily baselines and includes contract/source/baseline metadata. Intraday observations remain separate. |
| [services/oi_units.py](services/oi_units.py) | Includes previous-close OI in the existing exact lot-conversion response handling. |
| [sync_closing_oi.py](sync_closing_oi.py) — new | CLI and scheduled futures refresh; combined futures/options refresh entry point. |
| [sync_option_closing_oi.py](sync_option_closing_oi.py) — new | Groups option contracts by underlying/expiry and refreshes their closing OI by trading date. |
| [collector.py](collector.py) | Loads/checks the calendar, skips unverified or closed sessions, and schedules combined closing refreshes. |
| [api/server.py](api/server.py) | Supplies closing data, correct session selection and holiday guards; applies closing values to options overview analytics. |
| [web/app.js](web/app.js), [web/index.html](web/index.html) | Renders the revised summaries, table labels, pending states and market-date explanation; updates the asset version. |
| [test_closing_oi.py](test_closing_oi.py), [test_option_closing_oi.py](test_option_closing_oi.py) — new | Regression coverage for closing/intraday disagreement, source validation, missing/zero values, expiry identity and holiday handling. |
| [test_api.py](test_api.py), [test_backfill.py](test_backfill.py), [test_historical_oi.py](test_historical_oi.py) | Updated fixtures and assertions for real daily baselines; added API closing/sampling/holiday coverage. |
| [README.md](README.md) | Operational summary, source references and refresh commands; links to this detailed change record. |

The request pacing and retry code in `api/upstox_client.py` **already existed**. It was inspected and reused, not introduced by this fix. Similarly, the existing `sync_lot_sizes.py` repair routine was run; its code was not changed.

## 6. Refresh size, requests and rate limits

The progress messages counted **closing-record upserts**, not HTTP requests. A record means a contract/date pair processed for storage; it is not necessarily a newly inserted row.

| Completed batch | Reported result |
| --- | --- |
| Futures, 1 October–10 November requested window | 431 contracts checked; 9,472 daily-record upserts; zero final fetch failures |
| Options, 8–9 November | 36,622 discovered contracts, grouped into 640 underlying/expiry groups; 47,250 closing-record upserts; zero final request failures |

For the options batch, 640 groups across two sessions corresponds to approximately **1,280 primary bulk OI requests**, before any expired-date skips. Calendar, metadata, validation calls and HTTP retries are additional. A complete HTTP-attempt counter was not recorded, so this is an explanation of the request plan, not an exact wire-level count.

The existing client spaces initial requests by **0.2 seconds**, approximately **5 requests/second per client instance**. Its HTTP adapter retries eligible GET failures, including 429 responses, with backoff and support for `Retry-After`.

Upstox's published standard-API limits, checked on 10 November, are **50/second, 500/minute and 2,000/30 minutes**, enforced per API and per user. See the [official rate-limit documentation](https://upstox.com/developer/api-documentation/rate-limiting/).

Two qualifications matter:

1. Zero final failures does **not** prove zero temporary 429 responses. Individual retry attempts were not logged in the validation evidence.
2. The existing limiter is per client instance and does not maintain shared per-user minute/30-minute budgets. Adapter retries also do not re-enter its initial-request pacing method. Multiple processes and long sustained runs must not be treated as having unlimited capacity. A shared rolling-window limiter and retry telemetry remain future improvements; they were not added in this change.

## 7. Data repair and validation evidence

The bulk options endpoint was observed returning the previous session's values when asked for 10 November. Calendar validation now prevents those carried-forward values from being stored as a new holiday close.

Missing SENSEX lot metadata was also discovered during index checks. The existing repair routine matched broker contract key, expiry, underlying, strike and option type before filling **36,068 snapshot lot-size fields across 374 matched contracts**. Raw OI values were not changed. At that repair's completion, 2,496 historical SENSEX option snapshots still lacked verified metadata; those values were not guessed.

Fresh broker checks for Sagility, expiry 23 November:

| Session / contract | Broker closing OI, lots | Daily change, lots |
| --- | ---: | ---: |
| 2 November futures | 8,689 | -74 |
| 9 November futures | 9,742 | +757 |
| 9 November 43 CE | 348 | -106 |
| 9 November 43 PE | 410 | -55 |

For comparison, 9 November's last observed 43 CE/PE OI was 449/407 lots. Those observations are preserved, but are not used as the published daily closing values.

The 9 November option baseline is 8 November's special trading session. CE and PE spot checks for NIFTY, BANK NIFTY and SENSEX also matched their individual broker daily historical endpoints, including verified lot conversion.

Validation completed:

- 30 automated tests passed locally and on the VM using `python -m unittest test_closing_oi test_option_closing_oi test_api test_oi_units -q`.
- Python compilation and JavaScript syntax checks passed.
- Browser checks covered desktop/mobile rendering, closing values, holiday messaging and disabled live capture, with no browser console errors.
- Fresh broker requests matched the selected stored values and API results.
- Both VM services were active and the dashboard returned HTTP 200 after deployment.

Inspectable local evidence:

- [Initial futures validation](output/closing-oi-validation.txt)
- [Yesterday/today and Sagility options validation](output/options-yesterday-today-validation.txt)
- [Index CE/PE validation](output/index-options-closing-validation.txt)
- [Desktop holiday/closing UI](output/playwright/options-closing-holiday.png)
- [Mobile closing UI](output/playwright/options-closing-mobile.png)

These broker checks are not an independent NSE certification. NSE archive downloads timed out during the original validation. Also, a successful batch does not mean every discovered strike had a published closing record; missing values remain pending.

## 8. Deployment and maintenance

Code changes were prepared locally, copied to the VM, checked against the previously inspected files, backed up, tested on the VM and activated by restarting the dashboard and collector. The new table was created through the existing schema-creation path.

Code backups on the VM:

- `/home/ubuntu/backups/oi-before-closing-fix-20261110-215631.tar.gz`
- `/home/ubuntu/backups/oi-before-expired-daily-20261110.tar.gz`
- `/home/ubuntu/backups/oi-before-options-closing-20261110-224334.tar.gz`

These are incremental code backups, not full database backups. A rollback needs the backup corresponding to the component being restored. The additive daily-closing table can remain when reverting application code. Review the archive contents and restore only the intended application files before restarting the services.

On the VM, from `/opt/upstox-oi-dashboard`:

```bash
# Refresh recent futures closing records, including broker revisions.
.venv/bin/python sync_closing_oi.py

# Refresh the latest two trading sessions for CE and PE options.
.venv/bin/python sync_option_closing_oi.py

# Targeted options refresh.
.venv/bin/python sync_option_closing_oi.py --symbol SAGILITY --from-date 2026-11-08 --to-date 2026-11-09

# Service state and collector logs.
systemctl is-active upstox-dashboard upstox-collector
journalctl -u upstox-collector -n 50 --no-pager
```

The historical options refresh did not populate every date back to October. The completed broad options batch covered 8–9 November; other selected dates can request missing closes on demand. The broker calendar endpoint supplies the current year's calendar, so older-year holiday-aware backfills require the corresponding calendar data.

Source references: [daily candles](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/), [expired daily candles](https://upstox.com/developer/api-documentation/get-expired-historical-candle-data/), [bulk options OI](https://upstox.com/developer/api-documentation/get-oi/), [broker market calendar](https://upstox.com/developer/api-documentation/get-market-holidays/), [NSE holidays](https://www.nseindia.com/resources/exchange-communication-holidays?apiversion=v2).
