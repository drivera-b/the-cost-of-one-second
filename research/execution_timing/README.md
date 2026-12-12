# Predict the cost of waiting

The paper baseline forecasts the next midpoint direction. This second model answers a different question: for the same 0.01 BTC purchase, is the quoted ask cheaper now or one second later?

## Fit and score

- Use the replay's `imbalance_t` and `spread_bps_t`, both known at the jump. The target is the replay's `wait_minus_now_bps`, not the midpoint direction. The adapter checks the cost sign and magnitude against the two asks and checks receipt times, quoted size, and uniqueness.
- Fit the protocol's ridge regression with penalty 1 on eligible development pairs. Standardize using development data only, and don't penalize the intercept. Read the estimate like this: predicted **negative** cost means wait; otherwise, buy now.
- Score the same eligible validation events for the rule and the two fixed choices. Savings are measured as baseline cost minus rule cost, so positive savings favor the rule. Compare the 0 ms and 50 ms sensitivity results on the intersection of valid pairs, keeping the original decisions fixed.

From the repository root, with Python 3.10+ (standard library only):

```bash
python3 -m unittest discover -s research/execution_timing -v
python3 research/execution_timing/timing_model.py data/derived
```

The second command expects the execution replay's `development/<UTC date>/events.csv` and `validation/<UTC date>/events.csv` outputs. It prints the development coefficients, counts and exclusions, and pooled and per-day validation results. It fails if an expected session is missing. This runner cannot load an execution holdout through its command-line interface.

For the completed run, [see the results and public verification command](RESULTS.md). The verifier checks the archive hashes, fits the original specification on the development sessions, then compares the later aggregates without changing the fit. A revised rule needs fresh test dates.
