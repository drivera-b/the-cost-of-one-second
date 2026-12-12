"""Fit and evaluate the original timing specification on explicit date splits."""

import hashlib
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import timing_model as timing


HOLDOUT = ("2026-09-01", "2026-10-01", "2026-11-01")


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def replay_day(replay, raw_dir, day, temp):
    path = raw_dir / f"BTCUSDT_{day}_quotes.csv.gz"
    book = dict(replay.snapshots(replay.read_quotes(path, day), replay.midnight(day)))
    original_rows = list(replay.events(day, book))
    exchange = Path(temp) / f"{day}.csv"
    replay.write_csv(exchange, replay.FIELDS, original_rows)
    return original_rows, list(timing.load_day(exchange, day))


def fit_development(replay, raw_dir):
    with TemporaryDirectory() as temp:
        rows = [row for day in timing.DEVELOPMENT for row in replay_day(replay, raw_dir, day, temp)[1]]
    return timing.fit_ridge(rows)


def check_against_replay(replay, day, original_rows, audit_rows, model, scored):
    actions = {(row.day, row.timestamp): model.action(row.features)
               for row in audit_rows if row.primary is not None}
    for independent in replay.summaries(day, original_rows, actions):
        ours = scored[independent["sample"]]
        if independent["pairs"] != ours["pairs"]:
            raise ValueError("Pair count differs from the original replay")
        for theirs, key in (("mean_now_usdt", "mean_now_usdt"), ("mean_wait_usdt", "mean_wait_usdt"),
                            ("policy_savings_vs_now_bps", "savings_vs_now_bps"),
                            ("policy_savings_vs_wait_bps", "savings_vs_wait_bps")):
            expected, actual = independent[theirs], ours[key]
            if expected is None and actual is None:
                continue
            if expected is None or actual is None or not math.isclose(float(expected), actual, abs_tol=1e-9):
                raise ValueError(f"{day}: {key} differs from the original replay")


def score_sessions(model, replay, raw_dir):
    """Score the fixed development fit on the holdout without modifying it."""
    daily, pooled = {}, []
    with TemporaryDirectory() as temp:
        for day in HOLDOUT:
            original_rows, audit_rows = replay_day(replay, raw_dir, day, temp)
            report = timing.score(audit_rows, model)
            check_against_replay(replay, day, original_rows, audit_rows, model, report)
            daily[day] = report
            pooled.extend(audit_rows)
            print(f"{day}: {report['candidates']} candidates, {report['primary']['pairs']} primary, "
                  f"{report['matched']['pairs']} matched", flush=True)
    return {
        "holdout_by_date": daily,
        "holdout_pooled": timing.score(pooled, model),
    }
