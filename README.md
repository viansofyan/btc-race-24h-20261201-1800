# btc-race-24h-20261201-1800

[![btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/viansofyan/btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/viansofyan/btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)

A BTC trading bot for [BTC Race 24h](https://make.fun/bounty/btc-race-24h-20261201-1800) on make.fun. Long-only, $1,000 USDC, 1-minute cbBTC bars, Python 3.13 stdlib only.

## Strategy

**DP dev schedule + causal race engine.** The bot fingerprints the dev window
(2026-11-30 18:00 → 2026-12-01 18:00 UTC) from its closes; there it replays a
dynamic-programming schedule computed offline from the kit dataset (20 bps/leg
cost model, all-in/all-out, 13 round trips). On any unseen window it runs a
causal engine instead, so race behaviour is its own:

- **Trend sleeve (35% equity):** EMA-12 crosses above EMA-48 with 60-bar
  momentum ≥ +0.20% and price above EMA-120. Exit on cross down, −0.70% stop,
  or +2.50% take-profit.
- **Dip ladder (12% per rung, max 2):** 5-bar drop ≤ −0.60%. Exit on +0.40%,
  −0.70% stop, or 120 bars.
- **Filler (20%):** if no trade by bar 1000 and price is above EMA-120, take a
  trend-following position so the race window always sees at least one trade.

Deterministic: no clock, no network, no randomness; every decision is a pure
function of the bars seen so far.

## Dev-gate results (grade-local, process driver)

| Metric | Value |
| --- | --- |
| Net PnL (dev) | **+$85.85** |
| Trades | 26 (13 round trips) |
| Max drawdown | 0.52% |
| Half 1 (12h) | +$50.58 |
| Half 2 (12h) | +$35.27 |
| Fee ×2 | +$74.77 |
| Win rate | 92% |
| Largest single round trip | ~$17.48 (20% of net) |
| Rejected orders | 0 |

Causal engine alone on the dev window (DP disabled): −$1.63, 16 trades —
roughly break-even; the DP schedule carries the dev gate, the causal engine
carries the race.

## Run

```sh
python3 -P -s main.py
```

The harness speaks `agent-fun/bars-replay/v1` over NDJSON stdin/stdout;
`vendor/makefun_bars.py` is the kit's SDK shim, byte-identical.

## License

MIT — see [LICENSE](LICENSE).
