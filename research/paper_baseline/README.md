# BTC paper baseline: frozen model and results

We adapted [Gould and Bonart's Table 5](https://arxiv.org/pdf/1512.03492#page=21) to Binance BTC/USDT spot. The one input is displayed queue imbalance: bid size minus ask size, divided by their sum. On each eligible midpoint change, we record the imbalance available at that time. The label is whether the **next distinct** midpoint move is up. We use chronological date splits and a one-second quote-feed gap rule for this run, not the paper's Nasdaq sample construction.

We fit one unpenalized logistic regression on **414,930 observations from 12 development sessions**. It estimates `p(up) = sigmoid(intercept + slope * imbalance)`. The two constant forecasts are 0.50 and the development up rate, 0.49504. No parameter or constant was refit on the final test dates.

| Evaluation | Labeled moves | Logistic Brier | 50/50 Brier | Development-rate Brier |
| --- | ---: | ---: | ---: | ---: |
| Validation, pooled | 85,701 | 0.12970987 | 0.25000000 | 0.24988834 |
| Holdout: 2026-09-01 | 29,727 | 0.11749265 | 0.25000000 | 0.25041061 |
| Holdout: 2026-10-01 | 28,253 | 0.11586325 | 0.25000000 | 0.25010566 |
| Holdout: 2026-11-01 | 7,278 | 0.09096009 | 0.25000000 | 0.24950485 |
| **Holdout, pooled** | **65,258** | **0.11382813** | **0.25000000** | **0.25017756** |

Brier error is mean squared probability error; lower is better. Holdout error fell by 54.47% relative to the coin-flip forecast and 54.50% relative to the development-rate forecast. This is a result on three sampled BTC spot sessions, not 65,258 independent dates. The next distinct quote-midpoint move is not a fixed one-second horizon. Better probabilities do not establish better ask prices, fills, or trading profit.

## Evidence and reproduction

- [Development archive fingerprints](development_checksums.json) and [exact holdout scores](holdout_results.json).
- [Label construction and synthetic checks](btc_midpoint_walkthrough.py), [fit and validation reference](btc_logistic_validation_walkthrough.py), and [held-out scoring code](btc_paper_holdout_run.py).

The original run used Python 3 and NumPy. Source files are the first-of-month [Binance spot quote downloads](https://docs.tardis.dev/historical-data-details/binance), kept locally as `data/raw/BTCUSDT_YYYY-MM-DD_quotes.csv.gz`. The dates are listed in the [protocol](../../PROTOCOL.md). From the repository root:

```bash
python3 research/paper_baseline/btc_midpoint_walkthrough.py \
  data/raw/BTCUSDT_2025-06-01_quotes.csv.gz
python3 research/paper_baseline/btc_logistic_validation_walkthrough.py data/raw
```

To check the already-scored holdout against the recorded aggregates:

```bash
python3 verify_results.py prediction data/raw
```

See the [reproduction guide](../../docs/reproduce.md). The public verifier refits on development sessions instead of distributing the fitted original model. A revised prediction model needs fresh test dates. The separate execution targets are not scored here.
