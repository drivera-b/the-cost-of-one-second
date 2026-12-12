# Execution timing: held-out result

The prediction result and the execution result answer different questions. The paper baseline predicts the next midpoint direction. Here, a separate two-feature ridge regression estimates whether a 0.01 BTC purchase costs less at the ask now or one second later. We trained it on **446 eligible development pairs** and used **92 validation pairs** to check it. We then locked the coefficients, features, standardization, and wait-if-negative action before scoring the three predeclared execution test dates. There was no refit on holdout.

## Quote-based costs

There were **42 candidate jumps** across September 1, October 1, and November 1, 2026. Five had too little displayed size at one endpoint, leaving **37 eligible pairs**. The rule chose to wait on **six**. On each row, positive savings mean the rule paid less than that fixed choice. Bps use the original event midpoint as the common denominator.

| Comparison | Eligible pairs | Rule savings vs. always buy now (bps) | Rule savings vs. always wait (bps) |
| --- | ---: | ---: | ---: |
| Primary, no added delay | 37 | +0.11669 | +0.19394 |
| Matched subset, no added delay | 36 | +0.11993 | +0.19929 |
| Same matched pairs, 50 ms added | 36 | +0.08798 | +0.15047 |

On the primary sample this is roughly **0.0096 USDT** per 0.01 BTC purchase versus buying now or **0.0155 USDT** versus always waiting, before fees. For the delay comparison, the rule's actions do not change; only the quote cutoff shifts from now/one second to 50/1,050 ms. Use the last quote received by each cutoff. The comparison holds the event set fixed at 36 pairs.

The pooled rule was cheaper than both fixed policies with and without the assumed delay on this holdout. It did **not** beat both on every day: for example, on November 1 it never waited, so it tied buying now. On validation, adding 50 ms made the rule **0.03484 bps dearer than always waiting** on the matched sample. This makes the evidence for a persistent execution improvement weaker than a headline from the holdout alone would suggest.

## What the result supports

- Quote imbalance improved next-midpoint probability forecasts in the separate paper test. That did not mechanically give us a better entry price; the timing rule had to earn its own result against two fixed policies.
- In the specific test above, the frozen timing rule modestly reduced displayed purchase costs. This is a descriptive three-session result, not proof of a robust edge across regimes.
- The study does not verify fills or include fees, market impact or exit prices. The time delay is a sensitivity assumption, not measured trading latency. Only qualifying upward jumps on one spot venue are in scope. The 37 events are not 37 independent trading days.

## Reproduce the published result

- [Validation aggregates](results/validation_results.json) and [exact holdout results by date and pooled](results/holdout_results.json).
- The verifier refits the original specification on development only. It uses the public replay and cross-checks per-day counts and savings against its independent summary function. Fitted coefficients and receipt-time debug traces are omitted from the public copy.
- Recheck with your own local `data/raw/BTCUSDT_YYYY-MM-DD_quotes.csv.gz` files. This repeats an already-used test, not a fresh evaluation.

```bash
python3 verify_results.py execution data/raw
```

Do not change the rule after seeing these execution results and reuse the same dates as an untouched test.
