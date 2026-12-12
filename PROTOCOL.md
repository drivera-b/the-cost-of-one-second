# Research protocol

Design of the reported study. The specifications and dates are recorded alongside the aggregate results. The published holdout has already been scored and is not a fresh test for revised rules.

## A. Paper baseline: predict the next distinct midpoint move

Source: [Gould and Bonart, Queue Imbalance as a One-Tick-Ahead Price Predictor](https://arxiv.org/pdf/1512.03492#page=21), especially Section 5 and Table 5.

- Use the best bid price, ask price, bid size and ask size on Binance BTC/USDT spot. The midpoint is the average of the bid and ask; queue imbalance is `(bid_size - ask_size) / (bid_size + ask_size)`.
- Use ordinary quote observations, not only jumps. At each valid observed midpoint change, take the available imbalance as the feature and ask whether the *following distinct midpoint move* is up. This observation rule is knowable at the time; it differs from the authors' retrospective sample construction. Do not carry outcome labels across UTC days or explicitly flagged feed breaks. Document the feed-break rule before the test.
- Fit an imbalance-only logistic regression on development dates. The primary metric is mean squared probability error (Brier score) on held-out dates. Compare against the paper's fixed 0.5 forecast and, as a check, a constant estimated from the development set's fraction of up moves. Report the event count and score by date. A random row split is not the primary test.
- Keep this as a distinct prediction result: it does not tell us which ask a buyer will pay one second later.

## B. Original experiment: buy now or wait one second

Use UTC and the Tardis `local_timestamp` (receipt time, in microseconds). At a decision or evaluation timestamp, the available quote is the latest recorded update at or before that timestamp. For ties, use the last update in source order at that timestamp. Do not backfill from the next update or carry a quote through an invalid top of book.

1. At each whole UTC second `t`, detect an upward jump if the midpoint is at least 5 basis points higher than the midpoint at `t - 1 second`. Require both input quotes to be valid and no more than 250 ms old. A valid book has positive prices and sizes and bid no higher than ask. Keep events at least 30 seconds apart, using only information available by `t` to select candidates.
2. For each candidate, record the ask available at `t` and at `t + 1 second`. Both must be valid, at most 250 ms old, and display at least 0.01 BTC on the ask to contribute to the primary paired comparison. Report how many candidates lack either usable endpoint and why. This is a comparison of observed quotes when both are usable, not an estimate of missing fills.
3. Compare **always buy now**, **always wait one second**, and a **conditional timing rule**. For the initial rule, fit a small ridge regression on development events to predict the signed cost difference `wait minus now` in basis points using only the imbalance and spread at `t`. Standardize features on development dates only; start with penalty 1 and choose wait only when the predicted difference is negative. Use validation to debug and verify the locked rule; assess it on the holdout once. If the training sample or feature coverage is too limited, report the fixed baselines first and label the conditional result exploratory.
4. On the same eligible events, report mean paired savings in basis points relative to each fixed policy, the daily breakdown, and how often waiting was cheaper, dearer, or tied. Use the event midpoint as the common basis-point denominator. Also report one worked example in USDT: `0.01 * (ask_wait - ask_now)`. A negative result means waiting was cheaper in that pair; no policy is assumed to win.
5. Sensitivity: apply the **same assumed 50 ms delay** to both candidate execution times, retaining the original decision at `t`, and recompute the comparison on pairs available under both latency scenarios. Do not double-charge the spread: the purchase cost already uses the ask. Base results exclude fees; label any later fee scenario as an assumption. There are no actual broker fills, market-impact estimates, or round-trip P&L claims.

### Shared event rows

The local replay uses one row per candidate jump and keeps unmatched rows with a reason code. Column families:

- Identity: `session_utc`, `decision_at_us`.
- Decision inputs: `jump_bps`, `mid_t`, `spread_bps_t`, `imbalance_t`.
- Quote audit: `now_quote_at_us`, `wait_quote_at_us`, `ask_now`, `ask_wait`, `ask_size_now`, `ask_size_wait`.
- Labels and exclusions: `pair_valid`, `exclusion_reason`, `wait_minus_now_usdt`, `wait_minus_now_bps`.

Keep decision features separate from future quotes and labels. The replay supplies matching fields with a `_50ms` suffix. See the [synthetic fixture](tests/fixtures/replay_cases.json).

## Dates and limits

Use UTC first-of-month Binance BTC/USDT quote files, available from [Tardis](https://docs.tardis.dev/historical-data-details/binance).

| Stage | Dates |
| --- | --- |
| Development | First of each month from June 2025 through May 2026 |
| Validation | June 1, July 1, and August 1, 2026 |
| Final holdout | September 1, October 1, and November 1, 2026 |

The pilot inspected execution costs on six dates outside the final holdout; only file availability and event counts were examined for the holdout before the freeze. The pilot applied eligibility before spacing events. The final replay selects candidates first, then checks whether both quotes are usable. Report results by day: three final sessions support a descriptive comparison, not a broad claim about market regimes.

Do not train on the holdout or treat a posted quote as a fill. A revised rule needs a fresh evaluation.
