"""Construct next-distinct-midpoint labels and check them on synthetic quotes."""

import argparse
import csv
import gzip
from decimal import Decimal
from itertools import groupby
from typing import NamedTuple


SECOND_US = 1_000_000
DAY_US = 86_400 * SECOND_US


class Quote(NamedTuple):
    time_us: int
    bid: Decimal
    ask: Decimal
    bid_size: Decimal
    ask_size: Decimal

    @property
    def mid(self):
        return (self.bid + self.ask) / 2

    @property
    def imbalance(self):
        return (self.bid_size - self.ask_size) / (self.bid_size + self.ask_size)

    @property
    def valid(self):
        values = self[1:]
        return all(value.is_finite() and value > 0 for value in values) and self.bid <= self.ask


class Observation(NamedTuple):
    decision_at_us: int
    imbalance: Decimal
    label_at_us: int
    y_up: int


def read_quotes(file_name):
    """Read the compressed CSV without unpacking it to disk."""
    with gzip.open(file_name, mode="rt", newline="") as quotes_file:
        for row in csv.DictReader(quotes_file):
            yield Quote(
                int(row["local_timestamp"]),
                Decimal(row["bid_price"]),
                Decimal(row["ask_price"]),
                Decimal(row["bid_amount"]),
                Decimal(row["ask_amount"]),
            )


def distinct_times(quotes):
    """In a timestamp tie, keep the last update in source order."""
    last_time = None
    for time_us, same_time in groupby(quotes, key=lambda quote: quote.time_us):
        if last_time is not None and time_us <= last_time:
            raise ValueError("Receipt times must be in chronological order")
        for last_quote in same_time:
            pass
        yield last_quote
        last_time = time_us


def make_observations(quotes, gap_us=SECOND_US):
    """Use only the pending quote for features; use a later quote for its label."""
    previous = None
    pending = None
    for current in distinct_times(quotes):
        if not current.valid:
            previous = pending = None
            continue
        if (
            previous is None
            or current.time_us // DAY_US != previous.time_us // DAY_US
            or current.time_us - previous.time_us > gap_us
        ):
            # This quote establishes a reference price but is not an observed move.
            pending = None
        elif current.mid != previous.mid:
            if pending is not None:
                yield Observation(
                    pending.time_us, pending.imbalance, current.time_us,
                    int(current.mid > pending.mid),
                )
            pending = current
        # Update the previous *quote* even on size-only updates. It is used for
        # continuity. Only a price move can replace the pending *prediction*.
        previous = current
    # A pending prediction with no later move has no known outcome.


def self_test():
    def q(t, p, bid_size=3, ask_size=1):
        return Quote(t, Decimal(p), Decimal(p + 2), Decimal(bid_size), Decimal(ask_size))

    # A size-only update must not overwrite the earlier feature or create a label.
    rows = [q(0, 100), q(10, 101), q(15, 101, 1, 3), q(20, 100), q(30, 102)]
    assert list(make_observations(rows)) == [
        Observation(10, Decimal("0.5"), 20, 0),
        Observation(20, Decimal("0.5"), 30, 1),
    ]
    # Source-order last quote wins at the same receipt time.
    tied = [q(0, 100), q(10, 101, 1, 3), q(10, 101), q(20, 102)]
    assert list(make_observations(tied)) == [Observation(10, Decimal("0.5"), 20, 1)]
    # An unfinished prediction cannot cross a feed gap or UTC midnight.
    assert not list(make_observations([q(0, 100), q(10, 101), q(SECOND_US + 11, 108)]))
    assert not list(make_observations([q(DAY_US - 2, 100), q(DAY_US - 1, 101), q(DAY_US, 102)]))
    # An invalid top of book breaks the segment.
    bad = Quote(15, Decimal(105), Decimal(103), Decimal(1), Decimal(1))
    assert not list(make_observations([q(0, 100), q(10, 101), bad, q(20, 102)]))
    print("5 teaching checks passed: frozen feature, timestamp ties, gap, UTC midnight, invalid book.")


def inspect_day(file_name):
    number_of_rows = up_moves = 0
    for example in make_observations(read_quotes(file_name)):
        assert example.decision_at_us < example.label_at_us
        number_of_rows += 1
        up_moves += example.y_up
    print(f"Observations: {number_of_rows:,} ({up_moves:,} up, {number_of_rows - up_moves:,} down)")
    print("This is one development day with a provisional 1 s quote-gap rule; no model was fitted.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quote_file", nargs="?")
    args = parser.parse_args()
    self_test()
    if args.quote_file:
        inspect_day(args.quote_file)
