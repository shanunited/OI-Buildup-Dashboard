# Upstox WebSocket research for granular OI data

Findings checked on 27 October 2026. This describes a proposed addition; the
deployed collector currently uses REST polling.

## Seven strikes: subscription counts

Here, seven strikes means ATM plus three strikes on each side, with both CE
and PE contracts. Each option contract has its own instrument key. For U
underlyings and E expiries, the proposed key count is:

```text
Option keys = U * E * 7 strikes * 2 sides
Spot/futures keys = U * 2 (one spot and one nearest future per underlying)
Total keys = U * (14 * E + 2)
```

| Coverage | Options | Spot + futures | Total keys |
| --- | ---: | ---: | ---: |
| One underlying, one expiry | 14 | 2 | 16 |
| NIFTY, BANK NIFTY and SENSEX, one expiry each | 42 | 6 | 48 |
| Ten underlyings, one expiry each | 140 | 20 | 160 |
| One underlying, three expiries | 42 | 2 | 44 |
| Three indexes, three expiries each | 126 | 6 | 132 |
| All 216 underlyings, one expiry each | 3,024 | 432 | 3,456 |
| All 216 underlyings, three expiries each | 9,072 | 432 | 9,504 |

These calculations assume distinct contracts and one nearest future per
underlying. More futures maturities or retained old strikes add more keys.
The small-watchlist examples fit comfortably within the Full-mode allowance;
the full-universe examples exceed the published Full-mode subscription count.

## Published V3 limits and data fields

Upstox documents these subscription allowances:

| Mode | Used alone | Allowance when mixing modes |
| --- | ---: | ---: |
| Full | 2,000 keys | 1,500 Full keys |
| Option Greeks | 3,000 keys | 2,000 Option Greeks keys |
| LTPC | 5,000 keys | 2,000 LTPC keys |

Mixed-mode allowances refer to each category; the Full figure is not a stated
global total across all categories. Do not assume opening extra connections
multiplies the subscription budget.

Standard access allows two connections per user; Plus allows five. Plus also
offers Full D30, with 50 instruments per connection for 30-level depth.

Full includes OI, price, traded volume, Greeks and five-level market depth.
LTPC does not provide OI. The documented Option Greeks example includes OI,
volume and best bid/ask despite its short mode description saying only Greeks.
Verify that lighter mode with a live payload before relying on it for OI.

V3 uses Protobuf messages and supports subscribe, unsubscribe and mode changes.

Sources: [V3 feed documentation][v3], [Plus announcement][plus].

## Granularity and OI freshness

The feed provides an initial snapshot followed by live updates. The page does
not promise a fixed OI update interval or every individual exchange event.
Price changes and OI changes therefore need separate freshness handling.
One-second sampling can repeat an unchanged OI value. See [feed behavior][v3].

For this app, record reception time, provider event time and trade time
separately where available. A fresh price/trade timestamp should not be treated
as evidence that OI changed. Daily OI change still needs a previous-close OI
baseline for the same contract; display conversion still uses its lot size.

## Proposed setup for this application

Keep the broad REST collector and add a shared WebSocket collector on the VM
for a small watchlist. An initial scope of the three indexes, seven strikes
each, one expiry, requires 48 keys including spot and nearest futures.

```text
Upstox V3 WebSocket
    -> VM subscription manager and decoder
    -> latest values in memory
    -> raw incoming updates for watched contracts
    -> one-second / five-second chart views
    -> browser updates through the app backend
```

Use one upstream connection for the shared watchlist, with browser tabs served
by our backend. Build bars from the retained updates so a granular chart does
not require a new REST request at each display refresh.

Keep selected contracts subscribed throughout the session when full-session
granular history is needed. Starting a subscription only when a stock is opened
starts its captured history at that time. REST backfills cannot be assumed to
recreate the missing WebSocket events.

Choose an explicit strike policy: either pin the seven strikes for the session,
or move the window with ATM. A moving window should preserve prior observations
and decide whether departed strikes stay subscribed; retaining them grows the
key count. Reconnects need re-subscription, a refreshed snapshot and visible gap
tracking. Avoid creating repeated stored rows solely because cached OI did not
change.

This watchlist design has not been implemented. Current REST collection keeps
the nearest option expiry at five minutes, expiry #2 at 30 minutes and expiry #3
at 40 minutes, with the later polls staggered across targets. Detailed REST
request estimates are in [UPSTOX_COLLECTOR_RATE_STATS.txt](UPSTOX_COLLECTOR_RATE_STATS.txt).

[v3]: https://upstox.com/developer/api-documentation/v3/get-market-data-feed/
[plus]: https://upstox.com/developer/api-documentation/announcements/websocket-plus/
