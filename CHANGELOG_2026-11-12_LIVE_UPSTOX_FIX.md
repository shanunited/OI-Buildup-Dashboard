# Live Upstox OI correction — 12 November 2026

**15 November correction:** The live-market checks below remain historical evidence. The subsequent [published-close display fix](CHANGELOG_2026-11-15_PUBLISHED_CLOSE_DISPLAY.md) corrects the after-market preference for stale last quotes when a broker daily close is available.

The live dashboard now calculates futures change from the current and previous OI in the same Upstox V3 quote. It does not wait for a daily candle or an NSE file. Published closing OI is a separate measurement and must not silently replace live or last-quoted OI.

## Market-open verification — 13 November, 11:35 IST

Both VM services were active during trading. The actual dashboard API returned Sagility November futures OI **9,925 lots**, broker previous OI **9,867 lots**, and live change **+58 lots**. NIFTY November futures returned **186,896 - 185,531 = +1,365 lots**. Both responses used `UPSTOX_QUOTE_V3` / `UPSTOX_QUOTE_PREVIOUS_OI`, the current 13 November quote session, and the 12 November baseline. Both current option views had zero lot-conversion issues; Sagility ATM 44 CE/PE changes were +16/+13 lots at that check.

Upstox's own daily endpoint now publishes the 12 November Sagility record: **118,404,000 units = 9,867 lots**, versus 11 November's **118,704,000 = 9,892 lots**, giving **-25 lots**. This matches the previously verified NSE final record. Today's V3 `previous_oi` also equals 118,404,000. Thus yesterday's difference was specifically between the broker's last live quote (9,902) and its subsequently published daily record (9,867); the current live baseline correctly uses the latter. The broker-side reason for that late difference is still not established.

Today's collection already covered **221 futures contracts** and **38,778 option contracts**, with **zero missing lot sizes or daily-change baselines** in 6,262 futures and 541,584 option snapshot rows checked. The latest completed 11:30 futures batch contained all 221 contracts; the 11:35 batch was still being collected. The dashboard's fresh quote was newer than its stored 5-minute chart snapshot, as intended. The running service's frontend matched the deployed JavaScript exactly.

This is an actual market-open check against Upstox, superseding the earlier after-hours-only verification limit. No new code change or restart was needed. A contemporaneous NSE live quote was not queried. Evidence: `output/live-market-check-20261113.json`.

## What was wrong

1. The application used `/v2/market-quote/quotes`. That version supplies current `oi`, but not the broker's `previous_oi`. The collector fetched daily historical candles separately for its baseline. That created an unnecessary dependency on the publication and availability of daily records during live collection.
2. The UI treated a missing current-day closing record as a reason to hide OI change. This caused “Pending” and a dash even though current broker OI existed.
3. The subsequent NSE fallback solved a different problem: obtaining an exchange final close. It did not solve live calculation and replaced the main quote summary with a different source. That automatic substitution has been removed from both the history API and scheduled futures refresh.
4. The current-state panel used the latest stored 5-minute snapshot. It now uses a fresh broker request on every dashboard refresh; the time-series charts remain stored snapshots.
5. Option contract metadata was cached indefinitely in the long-running collector. Newly added strikes could therefore have OI but no lot size. History also returned duplicate metadata rows when the same contract had both missing and populated lot sizes, allowing a missing value to overwrite a valid conversion. Both paths have been corrected.
6. Login always selected NIFTY 50. The selected instrument and expiry now persist locally across reload/login. Credentials are not stored. The futures panel explicitly shows the underlying, contract name and futures expiry; options expiry is labelled separately.

## Verified source numbers

These are actual VM requests on the evening of 12 November, after trading closed. They are not a market-open observation.

| Measurement | Sagility November futures | NIFTY November futures |
| --- | ---: | ---: |
| Exact instrument key | `NSE_FO\|61701` | `NSE_FO\|61471` |
| Expiry | 2026-11-23 | 2026-11-23 |
| Units per lot | 12,000 | 65 |
| Upstox V3 current `oi`, units | 118,824,000 | 12,300,405 |
| Upstox V3 `previous_oi`, units | 118,704,000 | 11,455,275 |
| Upstox current OI, lots | 9,902 | 189,237 |
| Upstox previous OI, lots | 9,892 | 176,235 |
| **Upstox quote change, lots** | **+10** | **+13,002** |
| NSE published final OI, lots | 9,867 | 185,531 |
| NSE published final change, lots | -25 | +9,296 |

The screenshot showing +9,296 was NIFTY 50, as confirmed by its instrument card, spot price and futures contract. Its calculation was `185,531 - 176,235`. It was not Sagility's change.

For Sagility, the previous baseline is not the source of the current discrepancy: Upstox V3 `previous_oi`, Upstox 11 November daily history, and NSE's previous close all equal 118,704,000 units. The **current** Upstox quote is 420,000 units / 35 lots above NSE's final record. Both V2 and V3 quotes return the same current OI. Changing to V3 does not turn +10 into -25.

The broker's reason for this current-OI discrepancy has not been established. The evidence proves that the source values differ; it does not prove whether the difference is a feed issue, final reconciliation or another broker-side process. The app must not manufacture -25 from the broker's +10 inputs or label a final exchange value as live broker data.

Upstox's [V3 full quote documentation](https://upstox.com/developer/api-documentation/get-full-market-quote-v3/) defines `previous_oi` as the prior-session OI and documents the 500-instrument batch limit. The [September 2026 announcement](https://upstox.com/developer/api-documentation/announcements/market-quote-v3-full-quotes/) confirms that the field is available throughout the session.

## Code map

| File | Change and purpose |
| --- | --- |
| `api/upstox_client.py` | Switch full quote requests to V3. Expire option-contract cache after one hour and permit a forced refresh for missing strikes. |
| `services/live_oi.py` | Validate contract identity and quote-session date; calculate raw `oi - previous_oi`; convert exactly using the contract lot size. Missing/invalid prior OI remains unavailable; valid zero remains zero. |
| `services/snapshot_collector.py` | Persist native V3 futures change and native option-chain change. Do not fetch historical daily candles for live futures baselines. Refresh missing contract metadata. Reject OI from a different quote session. |
| `services/historical_oi.py` | Preserve the baseline recorded with new `LIVE_V3` futures and `LIVE_V3_CHAIN` options, rather than recomputing them from potentially different daily records. Existing legacy/backfilled records retain their previous interpretation. |
| `services/option_closing_oi.py` | Combine metadata by exact contract and recover missing lot sizes from the instrument record. |
| `services/closing_oi.py` | Remove the previous NSE-source write lock so a broker daily refresh can publish its own record normally. |
| `api/server.py` | Include a fresh V3 futures state in the overview. Keep option-chain OI in the quote view after hours too, clearly labelled as the last quote. Remove automatic NSE downloads. Recover missing history lot sizes using exact broker contract keys and expiry. |
| `sync_closing_oi.py` | Stop automatically importing NSE files. Broker daily refresh remains available separately. |
| `web/app.js`, `web/index.html` | Render broker quote change in the main futures and ATM-option summaries, identify the contract, retain selection, validate history/overview identity, and update the asset version. Broker-published daily closing OI may appear separately in the note when available. |
| `inspect_live_oi.py` | Read-only runnable example using the same code as the dashboard; prints source quantities, contract identity and derived lots without credentials. |
| `test_live_oi.py`, `test_api.py` | Cover native baselines, collector persistence, missing/zero OI, stale-session rejection, contract mismatch, metadata cache refresh, duplicate lot metadata and quote/closing separation. |

No database schema change is needed. New source tags fit the existing snapshot source field. The earlier fallback's six imported `NSE_FO_FINAL` rows (Sagility/NIFTY/360ONE, 11/12 November) were backed up as JSON, then removed from the broker closing table. The three available 11 November broker daily records were restored from Upstox; 12 November remained unpublished in its daily endpoint. Zero NSE rows remain in that table. The optional exchange import utility remains outside the runtime path for historical audit use. Raw historical snapshots were not rewritten.

## Reproduce the calculation

On the VM, from `/opt/upstox-oi-dashboard`:

```bash
.venv/bin/python inspect_live_oi.py --symbol SAGILITY
.venv/bin/python inspect_live_oi.py --kind index --symbol 'NIFTY 50'
```

The calculation itself is:

```python
quote = client.full_quotes(['NSE_FO|61701'])['NSE_FO|61701']
current_oi = int(quote['oi'])
previous_oi = int(quote['previous_oi'])
change_lots = (current_oi - previous_oi) // 12000
```

Production code additionally validates integer quantities, exact divisibility, contract metadata and the quote's session date. It does not round fractional lots or substitute zero for missing values.

## Validation and deployment

The pre-deployment broker audit covered all **221 futures contracts actually collected on 12 November**. All 221 returned V3 current and previous OI with valid exact lot conversion; there were no missing responses or invalid baselines. This is a current-day universe check, not a claim that every historical/expired contract in earlier refreshes remains quoteable.

Automated regression checks and deployment verification are recorded in `output/upstox-live-v3-validation-20261112.txt`. The detailed current-contract audit is `output/upstox-v3-live-contract-audit-20261112.json`. Tests cover simulated market-open code paths, but the actual broker verification on this date was after hours. A real market-open comparison remains to be observed during the next trading session.

Both `upstox-dashboard` and `upstox-collector` must run the deployed code. The deploy script checks prior file hashes, saves changed files in a timestamped backup under `/home/ubuntu/backups/`, runs regression checks, then restarts and verifies both services. No order or trading endpoint is called.

Deployment checks passed: **43 automated tests**, the existing retry-policy check, real API responses for Sagility and NIFTY at 5/15/30-minute chart sampling, zero OI-conversion issues in both current quote views, and a byte-for-byte match between the new frontend and the running service's asset. Playwright rendered captured real API responses and verified both instrument views, populated ATM option changes, selection persistence after reload/login, and mobile layout. Screenshots are in `output/playwright/live-v3-*.png`. Both services were active after restart. Code backups include `oi-before-live-v3-20261112-224951.tar.gz` and the later formatting correction backup `oi-before-live-v3-20261112-225116.tar.gz`.

Final source-lock cleanup backup: `/home/ubuntu/backups/oi-before-live-v3-20261112-225610.tar.gz`. The six imported daily rows are preserved in `/home/ubuntu/backups/nse-fallback-daily-rows-20261112-225639.json`. Both APIs and the served frontend were checked again after restoring broker-only daily records.

## Rate limits

The existing client spaces initial requests by 0.2 seconds per client and retries HTTP 429/transient failures with backoff and Retry-After support. This is not a claim that Upstox has no rate limits. Counts of published option records are not counts of HTTP requests: each bulk option request returns many contracts. Prior “no failures” reports referred to exhausted/terminal request failures and did not establish zero transient 429 responses.
