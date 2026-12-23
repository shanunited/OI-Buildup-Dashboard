# 12 November 2026: missing futures OI change

**Superseded for the live dashboard:** [Live Upstox correction and source investigation](CHANGELOG_2026-11-12_LIVE_UPSTOX_FIX.md). The automatic NSE imports and main-summary substitution described below were removed later on 12 November. This file records the earlier approach and its validation, not the current live behavior.

The futures summary hid OI change whenever the current daily closing record was unavailable. On 12 November, Upstox V2 and V3 daily-history endpoints returned no current-day candle, although live quotes and the last stored snapshot contained OI. The UI therefore showed Pending and a dash for the change.

## Confirmed source values

Sagility November futures (`NSE_FO|61701`, expiry 23 November, lot size 12,000):

| Source | OI, units | OI, lots | Change from 11 November, lots |
| --- | ---: | ---: | ---: |
| Previous daily close, 11 November | 118,704,000 | 9,892 | — |
| Latest broker observation, 12 November | 118,824,000 | 9,902 | +10 |
| NSE final bhavcopy, 12 November | 118,404,000 | 9,867 | -25 |

NSE's published `ChngInOpnIntrst` was -300,000 units, independently confirming -25 lots. The difference between the broker observation and the exchange close is real; the application must retain the source distinction.

## Changes

- Added `services/exchange_closing_oi.py` to fetch NSE's final F&O UDiFF bhavcopy. It checks trading date, segment, instrument type, token, symbol, expiry, lot size and quantity before accepting a futures record. It handles stock and index futures; BSE contracts continue using their existing broker source.
- Added source `NSE_FO_FINAL` to the existing daily-closing table. The table schema is unchanged. A broker refresh cannot overwrite a verified NSE record. A later NSE record can replace an earlier NSE record.
- The history API fetches the current and previous NSE daily records on demand when eligible records are missing. It recalculates the daily-change baseline after loading them.
- The scheduled futures refresh also imports NSE records for its latest two trading sessions.
- NSE archives are cached on disk for six hours. Failed download attempts are limited to once per date per five minutes in a process. Unavailable exchange data leaves the existing broker/observed paths usable.
- The futures UI uses the actual closing source label. If an official daily close is pending, it displays observed OI and observed change with a provisional label instead of hiding both values. An observed value is never saved as an official closing record.
- Bumped the JavaScript asset version while retaining the existing stock-search changes.

Files: `services/exchange_closing_oi.py`, `services/closing_oi.py`, `api/server.py`, `sync_closing_oi.py`, `web/app.js`, `web/index.html`, and `test_exchange_closing_oi.py`.

## Verification

The final archive for 12 November was downloaded successfully from NSE. Its Sagility OI and change matched the user's NSE screenshot. The previous 11 November record provides the 9,892-lot baseline.

35 automated tests passed. New regression checks cover the -25 exchange result versus the separate +10 observed result, exchange-source precedence over a lagging broker write, valid zero OI, invalid quantities/dates, mismatched contract identity and unavailable exchange data. An additional execution of the real JavaScript rendering function verified that the pending case retains the labelled +10 observation and the published case shows 9,867 / -25.

No intraday OI observations are rewritten by this fix. Broker daily history may still lag; exchange availability is checked separately rather than substituting the last minute candle as an official close.

Official archive: https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_20261112_F_0000.csv.zip
