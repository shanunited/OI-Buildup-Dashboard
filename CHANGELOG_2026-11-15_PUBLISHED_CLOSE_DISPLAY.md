# Published Upstox closing OI display — 15 November 2026

The closed-market dashboard now uses the broker's published daily closing OI when it exists for the exact contract and session. During trading it continues using live quotes. This corrects the ALKEM screenshot showing +773 despite a published -300 daily change.

## Confirmed cause

At 23:19 IST on Sunday 15 November, Upstox returned the following for ALKEM November futures, key `NSE_FO|61482`, expiry 23 November, lot size 125:

| Broker source for 13 November | OI, units | OI, lots | Previous OI, lots | Change, lots |
| --- | ---: | ---: | ---: | ---: |
| V3 last quote | 1,928,375 | 15,427 | 14,654 | +773 |
| Published daily candle | 1,794,250 | 14,354 | 14,654 | **-300** |

The previous published daily OI for 12 November was 1,831,750 units / 14,654 lots. Both the broker daily endpoint and the local broker closing table already contained the correct 13 November record. The daily close was therefore available; this was not a missing broker update. The application's preference for the last quote after hours was wrong. The preceding live-market validation verified the live calculation only and did not establish correct after-market display behavior.

The V3 quote and daily endpoint still differ in current OI. The app now chooses the appropriate broker record for its operating state. No explanation of the broker's internal feed processing is assumed.

## Resulting behavior

- During the trading session: use V3 `oi - previous_oi` for futures and option-chain `oi - prev_oi` for options. Published records do not override live values.
- Outside the trading session, including weekends and before the next open: use published Upstox daily records for the most recent trading session, by exact instrument key and date.
- If a closing record is unavailable: retain the last quote with an explicit provisional label. Retry the broker daily endpoint on later closed-market refreshes. Never relabel a last quote as a published close.
- Daily change requires the immediately preceding trading session's published broker baseline. Missing prior data produces an unavailable daily change instead of a multi-day difference.
- The main futures summary, daily-change cards, option table, and option analytics use the selected source consistently. Raw quotes remain available in the API; stored intraday charts retain observed snapshots.
- Published futures closing price is used with published futures OI. Last-quoted spot and option LTP remain labelled quote values. A current retrieval timestamp is labelled as a data check, not a fresh market update.
- No NSE download or exchange fallback is involved. No raw historical snapshot is rewritten.

## Code changes

| File | Purpose |
| --- | --- |
| `services/oi_display.py` | Shared futures source-selection policy; validates broker source and previous-session baseline, refreshes missing broker records after hours, and preserves provisional quotes if unavailable. |
| `api/server.py` | Returns canonical `futures_display` separately from raw `futures_quote`; selects published option OI after hours; keeps raw/lot summaries consistent; exposes per-side source modes for partial publication. |
| `web/app.js` | Uses the canonical futures state, labels closing/provisional values, shows the selected option source, and applies matching labels to analytics. |
| `web/index.html` | Loads asset version `20261115-broker-close-1`. |
| `test_oi_display.py`, `test_api.py` | Regression checks for ALKEM -300 versus live +773, market-open behavior, new daily publication, weekend session selection, missing prior data, zero OI, wrong dates, broker errors and prohibited NSE substitution. |

The collector's live calculations and database schema are unchanged. Both VM services are restarted after the guarded deployment; changed files are backed up first. Regression and real API/browser evidence is stored under `output/`.

## Completed validation

- **53 automated tests passed** locally and on the VM. The live-selection tests explicitly exercise cached published records during trading and confirm they do not override quotes.
- The deployed API returned ALKEM **14,354 - 14,654 = -300 lots**, preserving the raw quote's +773 separately. Sagility returned published **9,980 - 9,867 = +113**, versus raw quote +130. NIFTY returned published **181,390 - 185,531 = -4,141**, versus raw quote -1,193.
- For all three instruments, the displayed option OI/change matched the broker daily closing records for the selected strikes, and conversion issue counts were zero. The live-selection branch was also checked using the actual quote responses with a simulated open-market flag; this Sunday check is not a new market-open observation.
- All **221 current futures contracts** had published 13 November OI and 12 November broker baselines, with exact valid lot conversion and no missing records.
- Playwright rendered captured real API responses: ALKEM showed -300 in both summary and daily card, never +773; the option table had the published-close label; Sagility showed +113. Desktop and 390-pixel mobile screenshots were visually inspected; no page overflow occurred.
- The running VM served the new frontend asset byte-for-byte. Both `upstox-dashboard` and `upstox-collector` were active after restart at 23:26 IST on 15 November.

Backup: `/home/ubuntu/backups/oi-before-published-display-20261115-232559.tar.gz`.

Evidence: `output/published-close-api-fixtures-20261115.json`, `output/published-close-contract-audit-20261115.json`, and `output/playwright/alkem-published-close-20261115.png` / `alkem-published-close-mobile-20261115.png`. The unrelated IDE script `oi_baseline_check.py` was read for context and was not edited or run.
