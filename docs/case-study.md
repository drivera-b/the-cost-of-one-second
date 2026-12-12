# Worked example: which quote can the buyer see?

Suppose the BTC midpoint rises 6 basis points in one second. We already need to buy 0.01 BTC. Do we take the ask now or wait one second?

The quotes below are **synthetic**, from [the offline demo](../demo.py). The empirical results in the next section use real Binance data.

| Timing choice | Cutoff | Latest receipt by cutoff | Ask (USDT/BTC) |
| --- | ---: | ---: | ---: |
| Buy now | 1,000 ms | 920 ms | 100,060.01 |
| Wait one second | 2,000 ms | 1,920 ms | 100,045.01 |
| Buy now, +50 ms | 1,050 ms | 1,015 ms | 100,045.01 |
| Wait one second, +50 ms | 2,050 ms | 2,015 ms | 100,055.01 |

At the original cutoffs, wait minus now is `0.01 × (100,045.01 − 100,060.01) = −0.1500 USDT`. Waiting is cheaper. The receipt at 1,015 ms is **not** available at 1,000 ms. After shifting both cutoffs by 50 ms, waiting costs **0.1000 USDT more**. No model had to change for that comparison to flip.

## What happened on the real test dates?

We fit a separate timing rule using only spread and queue imbalance at the jump, then froze it before the execution holdout. It chose between buying now and waiting a second. On **37** held-out jumps, it saved **0.117 bps** versus always buying now and **0.194 bps** versus always waiting.

For the latency check, we moved **both** purchase cutoffs 50 ms later, kept the original decisions, and compared the same **36** holdout events eligible at both delays. Positive numbers below mean the rule's quoted cost was lower than the benchmark's.

| Held-out session (+50 ms) | Matched jumps | vs. always buy now (bps) | vs. always wait (bps) |
| --- | ---: | ---: | ---: |
| Sep 1, 2026 | 11 | 0.000 | +0.162 |
| Oct 1, 2026 | 21 | +0.151 | +0.024 |
| Nov 1, 2026 | 4 | 0.000 | +0.782 |
| **Pooled** | **36** | **+0.088** | **+0.150** |

**All of the delayed holdout savings versus buying now came from October 1.** And on **85 matched validation jumps**, adding the delay turned a **+0.126 bps** advantage over always waiting into a **−0.035 bps** disadvantage. The pooled holdout win doesn't erase either finding.

The order book helped predict the next midpoint move. That doesn't establish that the same information reliably gets a buyer a cheaper ask. This replay measures displayed quotes, not fills or trading profits. The next research step is to keep the rule unchanged and test it on **new sessions** to see whether the savings repeat across days.

[Replay mechanics](../EXECUTION.md) · [Per-date holdout results](../research/execution_timing/results/holdout_results.json) · [Validation results](../research/execution_timing/results/validation_results.json) · [Read the paper](../paper/the-cost-of-one-second.pdf)
