"""Validate replay exports, fit the agreed timing rule, and score validation only."""

import argparse
import csv
import json
import math
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import fmean, pstdev

SECOND = 1_000_000
DELAY = 50_000
MAX_AGE = 250_000
SIZE = Decimal("0.01")
FEATURES = ("imbalance_t", "spread_bps_t")
DEVELOPMENT = tuple(f"2025-{m:02d}-01" for m in range(6, 13)) + tuple(
    f"2026-{m:02d}-01" for m in range(1, 6)
)
VALIDATION = ("2026-06-01", "2026-07-01", "2026-08-01")
AUDIT = (
    "now_quote_at_us", "wait_quote_at_us", "ask_now", "ask_wait",
    "ask_size_now", "ask_size_wait", "pair_valid", "exclusion_reason",
    "wait_minus_now_usdt", "wait_minus_now_bps",
)
REQUIRED_FIELDS = (
    "session_utc", "decision_at_us", "jump_bps", "mid_t", "spread_bps_t", "imbalance_t",
    *AUDIT, *(field + "_50ms" for field in AUDIT),
)


@dataclass(frozen=True)
class Pair:
    now_usdt: float
    wait_usdt: float
    delta_bps: float


@dataclass(frozen=True)
class Event:
    day: str
    timestamp: int
    features: tuple[float, float]
    primary: Pair | None
    delayed: Pair | None
    exclusions: tuple[str, ...]
    delayed_exclusions: tuple[str, ...]


@dataclass(frozen=True)
class Model:
    means: tuple[float, float]
    scales: tuple[float, float]
    intercept_bps: float
    weights: tuple[float, float]
    training_pairs: int

    def predict(self, features):
        return self.intercept_bps + math.fsum(
            weight * (value - mean) / scale
            for value, mean, scale, weight in zip(
                features, self.means, self.scales, self.weights, strict=True
            )
        )

    def action(self, features):
        return "wait" if self.predict(features) < 0 else "now"


def number(row, field):
    value = Decimal(row[field])
    if not value.is_finite():
        raise ValueError(f"{field} is not finite")
    return value


def flag(row, field):
    value = row[field].strip().lower()
    if value not in {"true", "false"}:
        raise ValueError(f"{field} must be True or False, got {value!r}")
    return value == "true"


def load_pair(row, suffix, t, mid, day_start):
    valid = flag(row, "pair_valid" + suffix)
    reason = row["exclusion_reason" + suffix].strip()
    cost_fields = ("wait_minus_now_usdt", "wait_minus_now_bps")
    if not valid:
        if not reason or any(row[field + suffix].strip() for field in cost_fields):
            raise ValueError("An excluded pair needs a reason and blank cost labels")
        return None, tuple(reason.split("|"))
    if reason:
        raise ValueError("A valid pair cannot have an exclusion reason")
    delay = DELAY if suffix else 0
    for side, target in (("now", t + delay), ("wait", t + delay + SECOND)):
        receipt = int(row[side + "_quote_at_us" + suffix])
        if not day_start <= receipt <= target < day_start + 86400 * SECOND:
            raise ValueError(f"{side}{suffix}: quote is after cutoff or outside UTC session")
        if target - receipt > MAX_AGE or number(row, "ask_size_" + side + suffix) < SIZE:
            raise ValueError(f"{side}{suffix}: valid quote is stale or too small")
    now = number(row, "ask_now" + suffix)
    wait = number(row, "ask_wait" + suffix)
    if min(now, wait) <= 0:
        raise ValueError("Purchase asks must be positive")
    delta = wait - now
    for field, expected in zip(cost_fields, (SIZE * delta, delta * 10000 / mid), strict=True):
        if not math.isclose(float(number(row, field + suffix)), float(expected),
                            rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(f"{field}{suffix} disagrees with the quoted asks")
    return Pair(float(now * SIZE), float(wait * SIZE), float(delta * 10000 / mid)), ()


def load_day(path, day):
    start = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) * SECOND
    previous = None
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = set(REQUIRED_FIELDS) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path}: missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            try:
                t = int(row["decision_at_us"])
                if row["session_utc"] != day or not start <= t < start + 86400 * SECOND:
                    raise ValueError("Event outside requested UTC session")
                if t % SECOND or previous is not None and t - previous < 30 * SECOND:
                    raise ValueError("Events must be ordered, unique, and spaced at least 30 seconds")
                previous = t
                midpoint = number(row, "mid_t")
                imbalance, spread = (number(row, field) for field in FEATURES)
                if midpoint <= 0 or spread < 0 or abs(imbalance) > 1 or number(row, "jump_bps") < 5:
                    raise ValueError("Invalid decision features or jump below 5 bps")
                primary, exclusions = load_pair(row, "", t, midpoint, start)
                delayed, delayed_exclusions = load_pair(row, "_50ms", t, midpoint, start)
                yield Event(day, t, (float(imbalance), float(spread)), primary, delayed,
                            exclusions, delayed_exclusions)
            except (TypeError, ValueError, InvalidOperation, KeyError, AttributeError) as error:
                raise ValueError(f"{path}:{reader.line_num}: {error}") from error


def input_path(root, day):
    if day in DEVELOPMENT:
        stage = "development"
    elif day in VALIDATION:
        stage = "validation"
    else:
        raise ValueError(f"{day} is not a development or validation session")
    return root / stage / day / "events.csv"


def load_split(root, days):
    inputs = [(day, input_path(root, day)) for day in days]
    missing = [str(path) for _, path in inputs if not path.is_file()]
    if missing:
        raise FileNotFoundError("Replay outputs not ready:\n" + "\n".join(missing))
    return {day: list(load_day(path, day)) for day, path in inputs}


def fit_ridge(events):
    """Two-feature ridge: SSE + 1 * squared weights; do not penalize intercept."""
    rows = [row for row in events if row.primary is not None]
    if len(rows) < 3:
        raise ValueError("Need at least three eligible development pairs to fit this rule")
    if any(row.day not in DEVELOPMENT for row in rows):
        raise ValueError("Only development rows can be passed to the fit")
    xs, ys = zip(*(row.features for row in rows))
    target = [row.primary.delta_bps for row in rows]
    if not all(math.isfinite(value) for value in (*xs, *ys, *target)):
        raise ValueError("Cannot fit nonfinite features or outcomes")
    means = (fmean(xs), fmean(ys))
    scales = (pstdev(xs) or 1.0, pstdev(ys) or 1.0)
    u = [(x - means[0]) / scales[0] for x in xs]
    v = [(y - means[1]) / scales[1] for y in ys]
    intercept = fmean(target)
    centered = [d - intercept for d in target]
    a = 1 + math.fsum(x * x for x in u)
    b = math.fsum(x * y for x, y in zip(u, v, strict=True))
    c = 1 + math.fsum(y * y for y in v)
    rhs_u = math.fsum(x * d for x, d in zip(u, centered, strict=True))
    rhs_v = math.fsum(y * d for y, d in zip(v, centered, strict=True))
    # Solve the two normal equations after standardization.
    det = a * c - b * b
    weights = ((c * rhs_u - b * rhs_v) / det, (a * rhs_v - b * rhs_u) / det)
    return Model(means, scales, intercept, weights, len(rows))


def score(events, model):
    primary = [row for row in events if row.primary is not None]
    matched = [row for row in primary if row.delayed is not None]
    actions = {(row.day, row.timestamp): model.action(row.features) for row in primary}

    def summarize(rows, delayed):
        pairs = [(row.delayed if delayed else row.primary, actions[(row.day, row.timestamp)]) for row in rows]
        if not pairs:
            return {"pairs": 0, "chosen_wait": 0, "mean_now_usdt": None, "mean_wait_usdt": None,
                    "mean_rule_usdt": None, "savings_vs_now_bps": None, "savings_vs_wait_bps": None}
        return {
            "pairs": len(pairs),
            "chosen_wait": sum(action == "wait" for _, action in pairs),
            "mean_now_usdt": fmean(pair.now_usdt for pair, _ in pairs),
            "mean_wait_usdt": fmean(pair.wait_usdt for pair, _ in pairs),
            "mean_rule_usdt": fmean(pair.wait_usdt if action == "wait" else pair.now_usdt
                                    for pair, action in pairs),
            "savings_vs_now_bps": fmean(-pair.delta_bps if action == "wait" else 0
                                       for pair, action in pairs),
            "savings_vs_wait_bps": fmean(pair.delta_bps if action == "now" else 0
                                        for pair, action in pairs),
        }

    return {
        "candidates": len(events),
        "excluded_primary": len(events) - len(primary),
        "exclusions_by_endpoint": dict(Counter(reason for row in events for reason in row.exclusions)),
        "delayed_exclusions_by_endpoint": dict(Counter(reason for row in events
                                                        for reason in row.delayed_exclusions)),
        "primary": summarize(primary, False),
        "matched": summarize(matched, False),
        "matched_50ms": summarize(matched, True),
    }


def run(derived_dir):
    development = load_split(derived_dir, DEVELOPMENT)
    model = fit_ridge([event for rows in development.values() for event in rows])
    validation = load_split(derived_dir, VALIDATION)
    pooled = [row for rows in validation.values() for row in rows]
    return {
        "status": "development fit and validation only; not a frozen final policy",
        "model": {
            "features": FEATURES, "ridge_alpha": 1, "decision": "wait if estimate < 0; else buy now",
            "training_dates": DEVELOPMENT, "training_pairs": model.training_pairs,
            "means": model.means, "scales": model.scales,
            "intercept_bps": model.intercept_bps, "standardized_weights": model.weights,
        },
        "validation_by_date": {day: score(rows, model) for day, rows in validation.items()},
        "validation_pooled": score(pooled, model),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("derived_dir", type=Path, help="Directory containing development/ and validation/")
    args = parser.parse_args()
    try:
        result = run(args.derived_dir)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Cannot run timing validation: {error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))
