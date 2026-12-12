# The Cost of One Second

**After a Bitcoin price jump, should a buyer take the current ask or wait one second?**

Daniel Rivera and Youngjae Sim · UC Berkeley · IEOR 198: Introduction to Quantitative Finance

[Read the paper (PDF)](paper/the-cost-of-one-second.pdf) · [Worked example](docs/case-study.md) · [Run offline](#try-it-offline) · [Reproduce](docs/reproduce.md)

We adapted Gould and Bonart’s queue-imbalance model to Binance BTC/USDT spot, then tested a separate buy-or-wait rule against two fixed choices. Predicting which way the midpoint moves next is not the same as getting a cheaper ask one second later.

## What held up out of sample

| Held-out test | Sample | Result |
| --- | ---: | --- |
| [Next midpoint direction](research/paper_baseline/README.md) | 65,258 labeled moves | Brier **0.11383** vs. **0.25000** for a 50/50 forecast |
| [Buy now vs. wait one second](research/execution_timing/RESULTS.md) | 37 eligible jumps | **0.117 bps** cheaper vs. always buying now; **0.194 bps** vs. always waiting |
| [Add 50 ms to both buy times](research/execution_timing/RESULTS.md#quote-based-costs) | Same 36 eligible holdout jumps | **0.088 bps** cheaper vs. buying now; **0.150 bps** vs. waiting |

![Matched execution-cost savings for holdout and validation, at 0 and 50 ms of added delay](paper/execution-timing.png)

**The pooled result hides a difference across days.** With 50 ms added, the rule beat buying now on only one of three test dates. On validation, the delayed rule lost to always waiting. See the [per-session breakdown](docs/case-study.md#what-happened-on-the-real-test-dates) or Appendix A of the paper. These are quoted purchase costs, not verified fills or net P&L.

## Try it offline

From the repository root, with Python 3.12+:

```bash
python3 demo.py
```

The demo runs the actual replay on five **synthetic** quotes. You can see a quote that arrives after the original cutoff enter the comparison only when the cutoff moves by 50 ms. The demo then prints the recorded study results separately. It needs no data downloads, dependencies, or credentials.

## Reproduce the work

Run the project checks from the repository root:

```bash
python -m unittest discover -s tests -v
python -m unittest discover -s research/execution_timing -v
python research/paper_baseline/btc_midpoint_walkthrough.py
```

The checks require no quotes, credentials, or model refit. To repeat the historical analysis with your own authorized local archives, see the [data and reproduction guide](docs/reproduce.md). For the study design, see the [research protocol](PROTOCOL.md).

## Project files

- [Paper and LaTeX](paper/README.md)
- [Quote replay and audit](EXECUTION.md)
- [Prediction baseline and frozen results](research/paper_baseline/README.md)
- [Execution timing and frozen results](research/execution_timing/RESULTS.md)

## Authors and release

[Daniel Rivera](https://github.com/drivera-b) led the prediction baseline and frozen timing model. [Youngjae Sim](https://github.com/jimmy-sim) led the receipt-time replay, including jump detection, quote matching, and the 50 ms sensitivity check. Both authored the paper.

This repository is the publication snapshot of the completed Berkeley research project. It includes the study protocol and aggregate findings. The public paper and demo use an explicitly synthetic quote trace; the empirical results are unchanged.

## License and data

The [MIT license](LICENSE) covers original software, software documentation, tests, and synthetic fixtures. It does not cover the paper (PDF or LaTeX), research figures or results, or third-party market data. Raw archives, event-level exports, and fitted model parameters are not distributed. See the [data provider’s terms](https://docs.tardis.dev/legal/terms-of-service).
