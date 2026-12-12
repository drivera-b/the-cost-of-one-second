# Execution replay

From the repository root with Python 3.12 and its standard library, run

```sh
python3 -m unittest discover -s tests -v
python3 demo.py
python3 replay.py 2025-06-01
```

Only the final command needs an archive, at `data/raw/2025-06-01.csv.gz`.
Use `replay.py all` for the 15 development and validation sessions listed
in the [protocol](PROTOCOL.md). An optional `--download` flag fetches missing
files from Tardis if available. Keep raw archives and generated files local.
For a hand-checkable quote pair, see the [synthetic worked example](docs/case-study.md).

## Reviewing results

Each `data/derived/<stage>/<date>/` contains three files.

- `events.csv` uses the shared columns with additional audit and outcome
  fields ending in `_50ms`. Join on `session_utc` and `decision_at_us`
  (UTC epoch microseconds). Only jump, midpoint, spread and imbalance at
  the original decision are decision inputs. Audit fields retain even
  rejected quotes. Unusable pairs have blank cost differences.
- `daily.csv` reports mean 0.01 BTC costs in USDT and the mean of individual
  wait-minus-now differences in bps using the original event midpoint.
  Negative means waiting saved money. Divide cheaper, dearer and tied
  counts by pairs for frequencies. Zero pairs yield blank means.
  Use primary for all valid immediate/one-second pairs. Compare matched
  against matched_50ms for sensitivity. Both use the intersection of valid
  pairs, shifting execution to 50 and 1050 ms for the latter.
- `exclusions.csv` counts endpoint reasons by delay. Two failed endpoints
  can count twice. Count excluded primary candidates as candidates minus
  primary pairs. Each endpoint gets its first applicable reason in order
  of missing, invalid, stale and insufficient size.

Receipt order must be nondecreasing. The final update through each cutoff
wins, including ties and invalid books. Each UTC archive stands alone.
An endpoint outside the session is missing. A jump of at least 5 bps
requires valid, fresh books at both whole seconds. The first qualifying
jump starts a 30-second spacing window even if execution fails. A jump
exactly 30 seconds later is eligible. This can change counts from the pilot.

To score a policy, pass the in-memory event rows from `events` and a
mapping of (date string, integer decision timestamp) to `"now"` or
`"wait"` into `list(summaries(day, rows, actions))`. Missing decisions on
eligible rows raise an error. Both delays reuse the decision at t. Positive
policy savings mean the chosen quote cost less than the named benchmark.
