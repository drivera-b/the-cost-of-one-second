"""Replay Tardis Binance spot quotes on development and validation dates."""
import argparse
import csv
import gzip
from collections import Counter, namedtuple
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from shutil import copyfileobj

SECOND = 1_000_000
DELAY = 50_000
SIZE = D("0.01")
DATES = [f"2025-{m:02}-01" for m in range(6, 13)] + [
    f"2026-{m:02}-01" for m in range(1, 9)
]
Quote = namedtuple("Quote", "received_at_us bid ask bid_size ask_size")
AUDIT = ["now_quote_at_us", "wait_quote_at_us", "ask_now", "ask_wait",
         "ask_size_now", "ask_size_wait", "pair_valid", "exclusion_reason",
         "wait_minus_now_usdt", "wait_minus_now_bps"]
FIELDS = ["session_utc", "decision_at_us", "jump_bps", "mid_t", "spread_bps_t",
          "imbalance_t", *AUDIT, *(key + "_50ms" for key in AUDIT)]


def midnight(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) * SECOND


def read_quotes(path, day):
    start = midnight(day)
    with gzip.open(path, "rt", newline="") as stream:
        rows = csv.reader(stream)
        header = next(rows)
        indices = [header.index(k) for k in (
            "exchange", "symbol", "local_timestamp", "bid_price", "ask_price",
            "bid_amount", "ask_amount")]
        for row in rows:
            exchange, symbol, stamp, *values = (row[i] for i in indices)
            stamp = int(stamp)
            if (exchange, symbol) != ("binance", "BTCUSDT") or not start <= stamp < start + 86400 * SECOND:
                raise ValueError(f"Wrong market or UTC session at line {rows.line_num}")
            yield Quote(stamp, *(D(value or "0") for value in values))


def snapshots(quotes, start, seconds=86400):
    """Emit the last source row at or before each whole second and +50 ms."""
    source = iter(quotes)
    current = None
    upcoming = next(source, None)
    if upcoming is None:
        raise ValueError("Empty quote archive")
    for t in range(start, start + seconds * SECOND, SECOND):
        for target in (t, t + DELAY):
            while upcoming and upcoming.received_at_us <= target:
                current = upcoming
                upcoming = next(source, None)
                if upcoming and upcoming.received_at_us < current.received_at_us:
                    raise ValueError("Receipt times out of order")
            yield target, current
    # Consume the remainder so gzip checks the archive trailer.
    for quote in source:
        if quote.received_at_us < upcoming.received_at_us:
            raise ValueError("Receipt times out of order")
        upcoming = quote


def problem(q, target, side, check_size=True):
    if q is None:
        return "missing_" + side
    if any(not x.is_finite() or x <= 0 for x in q[1:]) or q.bid > q.ask:
        return "invalid_" + side
    if target - q.received_at_us > 250_000:
        return "stale_" + side
    if check_size and q.ask_size < SIZE:
        return f"insufficient_{side}_size"
    return ""


def pair(book, t, mid):
    result = {}
    reasons = []
    for side, target in (("now", t), ("wait", t + SECOND)):
        q = book.get(target)
        result[side + "_quote_at_us"] = q.received_at_us if q else None
        result["ask_" + side] = q.ask if q else None
        result["ask_size_" + side] = q.ask_size if q else None
        reason = problem(q, target, side)
        if reason:
            reasons.append(reason)
    result.update(pair_valid=not reasons, exclusion_reason="|".join(reasons))
    if not reasons:
        delta = result["ask_wait"] - result["ask_now"]
        result.update(wait_minus_now_usdt=SIZE * delta, wait_minus_now_bps=10000 * delta / mid)
    return result


def events(day, book):
    last = None
    for t in sorted(book):
        if t % SECOND or (last is not None and t - last < 30 * SECOND):
            continue
        prev, now = book.get(t - SECOND), book[t]
        if problem(prev, t - SECOND, "prev", False) or problem(now, t, "now", False):
            continue
        base = (prev.bid + prev.ask) / 2
        mid = (now.bid + now.ask) / 2
        if (mid - base) * 10000 < 5 * base:
            continue
        last = t
        row = dict(session_utc=day, decision_at_us=t, jump_bps=(mid-base)*10000/base,
                   mid_t=mid, spread_bps_t=(now.ask-now.bid)*10000/mid,
                   imbalance_t=(now.bid_size-now.ask_size)/(now.bid_size+now.ask_size))
        row.update(pair(book, t, mid))
        row.update({k + "_50ms": v for k, v in pair(book, t + DELAY, mid).items()})
        yield row


def summaries(day, rows, actions=None):
    """Optionally score frozen actions keyed by (session_utc, decision_at_us)."""
    primary = [r for r in rows if r["pair_valid"]]
    matched = [r for r in primary if r["pair_valid_50ms"]]
    for label, sample, suffix in [("primary", primary, ""), ("matched", matched, ""),
                                  ("matched_50ms", matched, "_50ms")]:
        differences = [r["wait_minus_now_bps"+suffix] for r in sample]
        result = dict(session_utc=day, sample=label, candidates=len(rows), pairs=len(sample),
                      cheaper=sum(x < 0 for x in differences), dearer=sum(x > 0 for x in differences),
                      tied=differences.count(0))
        for side in ("now", "wait"):
            costs = [SIZE*r["ask_"+side+suffix] for r in sample]
            result["mean_"+side+"_usdt"] = mean(costs) if costs else None
        result["mean_wait_minus_now_bps"] = mean(differences) if differences else None
        if actions is not None:
            savings_now = []
            savings_wait = []
            for row, delta in zip(sample, differences, strict=True):
                key = (day, row["decision_at_us"])
                action = actions[key]
                if action not in ("now", "wait"):
                    raise ValueError(f"Unknown action for {key}")
                savings_now.append(-delta if action == "wait" else D(0))
                savings_wait.append(delta if action == "now" else D(0))
            result["policy_savings_vs_now_bps"] = mean(savings_now) if sample else None
            result["policy_savings_vs_wait_bps"] = mean(savings_wait) if sample else None
        yield result


def exclusions(day, rows):
    for suffix, delay in [("", 0), ("_50ms", 50)]:
        counts = Counter(reason for row in rows
                         for reason in row["exclusion_reason"+suffix].split("|") if reason)
        for reason, count in sorted(counts.items()):
            yield dict(session_utc=day, delay_ms=delay, reason=reason, count=count)


def write_csv(path, fields, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(day, download):
    if day not in DATES:
        raise ValueError("Outside development and validation")
    raw = Path("data/raw") / (day + ".csv.gz")
    if not raw.exists():
        if not download:
            raise FileNotFoundError(raw)
        raw.parent.mkdir(parents=True, exist_ok=True)
        url = "https://datasets.tardis.dev/v1/binance/quotes/" + day.replace("-", "/") + "/BTCUSDT.csv.gz"
        with TemporaryDirectory(dir=raw.parent) as tmp:
            archive = Path(tmp) / raw.name
            with urlopen(url, timeout=90) as response, archive.open("wb") as output:
                copyfileobj(response, output)
            book = dict(snapshots(read_quotes(archive, day), midnight(day)))
            archive.rename(raw)
    else:
        book = dict(snapshots(read_quotes(raw, day), midnight(day)))
    rows = list(events(day, book))
    daily = list(summaries(day, rows))
    stage = "development" if day < "2026-06-01" else "validation"
    directory = Path("data/derived") / stage / day
    directory.mkdir(parents=True, exist_ok=True)
    write_csv(directory/"events.csv", FIELDS, rows)
    write_csv(directory/"daily.csv", daily[0].keys(), daily)
    write_csv(directory/"exclusions.csv", ["session_utc", "delay_ms", "reason", "count"],
              exclusions(day, rows))
    print(directory, len(rows), "candidates,", daily[0]["pairs"], "primary,", daily[1]["pairs"], "matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day", choices=[*DATES, "all"])
    parser.add_argument("--download", action="store_true", help="fetch missing daily archives")
    args = parser.parse_args()
    for day in DATES if args.day == "all" else [args.day]:
        run(day, args.download)
