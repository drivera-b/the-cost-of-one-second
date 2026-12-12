# Reproduce the study

The [paper](../paper/the-cost-of-one-second.pdf) reports two experiments using first-of-month Binance BTC/USDT spot quote archives from [Tardis](https://docs.tardis.dev/historical-data-details/binance). The three published holdout dates are September 1, October 1, and November 1, 2026. Replaying them reproduces an existing result; a revised model needs fresh test data.

## 1. Check the code without market data

Use Python 3.12+ at the repository root:

```bash
python -m unittest discover -s tests -v
python -m unittest discover -s research/execution_timing -v
python research/paper_baseline/btc_midpoint_walkthrough.py
```

These tests cover quote timing, size and stale-quote filters, paired costs, model behavior, and consistency of the reported aggregates. They do not download archives or rescore the holdout.

## 2. Obtain the inputs locally

Download the Binance **spot** BTCUSDT **quotes** archives, not trades or futures data. See [the protocol](../PROTOCOL.md) for the 12 development, three validation, and three holdout dates. Keep the compressed files unmodified.

The two original entry points use different local filenames:

| Entry point | Local path |
| --- | --- |
| Replay CLI, development and validation | `data/raw/YYYY-MM-DD.csv.gz` |
| Public verification command | `data/raw/BTCUSDT_YYYY-MM-DD_quotes.csv.gz` |

They refer to the same archive for a given date, so a local link or copy under the expected name is enough. Raw archives, event-level outputs, and scratch results are not part of the repository.

## 3. Recheck the published results

With the 12 development archives and the three archived September, October, and November 2026 test sessions in `data/raw`:

```bash
# Execution uses only the standard library.
python3 verify_results.py execution data/raw
# Prediction requires NumPy. Install the requirements in a virtual environment.
python3 -m pip install -r requirements.txt
python3 verify_results.py prediction data/raw
```

The verifier checks compressed archive SHA-256 fingerprints, fits the documented model on the development sessions only, and compares the resulting session and pooled test aggregates with those recorded in the paper. The fit is held fixed when scoring. This is an independent rerun of the original recipes, not reuse of the original serialized fits. The release excludes fitted parameters and individual quotes, in keeping with the [data provider’s terms](https://docs.tardis.dev/legal/terms-of-service#9-licence). The verification command does not modify the published reports or persist individual events.

For development and validation, see the [replay guide](../EXECUTION.md), [execution model](../research/execution_timing/README.md), and [prediction fit](../research/paper_baseline/README.md#evidence-and-reproduction).

**Paper.** The [paper source and build instructions](../paper/README.md) are independent of the data download. The PDF can be rebuilt from the included LaTeX and vector figure.
