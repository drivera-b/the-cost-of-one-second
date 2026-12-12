"""Fit the paper baseline on development and score later dates separately."""

import hashlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from btc_logistic_validation_walkthrough import (
    DEVELOPMENT, evaluate, fit_logistic, session_observations,
)


HOLDOUT = ("2026-09-01", "2026-10-01", "2026-11-01")


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for data in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(data)
    return result.hexdigest()


def fit_development(raw_dir):
    with ProcessPoolExecutor(max_workers=3) as pool:
        sessions = list(pool.map(session_observations, [(raw_dir, d) for d in DEVELOPMENT]))
    train = np.concatenate([rows for _, _, rows in sessions])
    x, y = train.T
    beta, _ = fit_logistic(x, y)
    return beta, float(y.mean()), len(y)


def score_sessions(beta, rate, raw_dir):
    """Return daily and pooled scores without modifying the supplied fit."""
    with ProcessPoolExecutor(max_workers=3) as pool:
        sessions = list(pool.map(session_observations, [(raw_dir, d) for d in HOLDOUT]))

    def result(label, quote_count, rows):
        n, realized, brier, half, training_rate = evaluate(rows, beta, rate)
        return {
            "session": label, "quote_rows": quote_count, "observations": n,
            "realized_up_rate": realized, "model_brier": brier, "half_brier": half,
            "training_rate_brier": training_rate,
            "relative_reduction_vs_half": (half - brier) / half,
            "relative_reduction_vs_training_rate": (training_rate - brier) / training_rate,
        }

    daily = [result(*s) for s in sessions]
    pooled = result("POOLED", sum(s[1] for s in sessions), np.concatenate([s[2] for s in sessions]))
    return daily, pooled
