"""Trace a synthetic jump, then display the already-recorded study results.

This is an offline demo of receipt-time matching, not a new model score.
It neither downloads data nor reads an archive.
"""

import json
from pathlib import Path

import replay


ROOT = Path(__file__).resolve().parent
TIMING = ROOT / "research" / "execution_timing" / "results"


def synthetic_event():
    """Return one event with quotes on either side of both purchase cutoffs."""
    size = replay.D("1")

    def quote(receipt_us, ask):
        ask = replay.D(ask)
        return replay.Quote(receipt_us, ask - replay.D("0.02"), ask, size, size)

    stream = [
        quote(0, "100000.01"),
        quote(920_000, "100060.01"),
        quote(1_015_000, "100045.01"),
        quote(1_920_000, "100045.01"),
        quote(2_015_000, "100055.01"),
    ]
    book = dict(replay.snapshots(stream, start=0, seconds=3))
    (event,) = replay.events("synthetic", book)
    return event


def show_synthetic():
    event = synthetic_event()
    print("SYNTHETIC EXAMPLE · buy 0.01 BTC after a 6 bp jump")
    print("Times are relative to the start of the toy stream.")
    print("Cutoff       Time (ms)   Receipt (ms)   Ask (USDT/BTC)   Cost (USDT)")

    for delay, suffix in ((0, ""), (replay.DELAY, "_50ms")):
        for side, offset in (("now", 0), ("wait", replay.SECOND)):
            cutoff = event["decision_at_us"] + offset + delay
            receipt = event[side + "_quote_at_us" + suffix]
            ask = event["ask_" + side + suffix]
            label = f"{side} +{delay // 1000} ms"
            print(f"{label:<12} {cutoff / 1000:>9.0f} {receipt / 1000:>14.0f}"
                  f" {ask:>16,.2f} {replay.SIZE * ask:>13,.4f}")

    before = event["wait_minus_now_usdt"]
    after = event["wait_minus_now_usdt_50ms"]
    print(f"Wait minus now: {before:+.4f} USDT at 0 ms; {after:+.4f} USDT at 50 ms.")
    print("The quote received at 1015 ms is unavailable at the 1000 ms cutoff.")
    print("This demonstrates quote matching only; it is not a holdout event.")


def show_recorded():
    def load(name):
        return json.loads((TIMING / name).read_text(encoding="utf-8"))

    holdout = load("holdout_results.json")["holdout_pooled"]
    validation = load("validation_results.json")["validation_pooled"]["matched_50ms"]
    print("\nRECORDED STUDY · frozen artifacts, not recomputed")
    for name, key in (("Primary holdout", "primary"),
                      ("Matched holdout at +50 ms", "matched_50ms")):
        row = holdout[key]
        print(f"{name} ({row['pairs']} events): {row['savings_vs_now_bps']:+.3f} bps vs. buying now,"
              f" {row['savings_vs_wait_bps']:+.3f} bps vs. waiting.")
    print(f"Matched validation at +50 ms ({validation['pairs']} events):"
          f" {validation['savings_vs_wait_bps']:+.3f} bps vs. waiting.")
    print("Positive favors the rule. These are quoted costs, not realized fills or P&L.")


if __name__ == "__main__":
    show_synthetic()
    show_recorded()
