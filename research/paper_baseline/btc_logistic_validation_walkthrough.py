"""Teaching reference: fit Gould–Bonart's one-feature model, score validation only."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from math import log
from pathlib import Path

import numpy as np

from btc_midpoint_walkthrough import DAY_US, SECOND_US, make_observations, read_quotes


# Explicit allowlists: this program never opens a final holdout file.
DEVELOPMENT = tuple(f"2025-{month:02d}-01" for month in range(6, 13)) + tuple(
    f"2026-{month:02d}-01" for month in range(1, 6)
)
VALIDATION = ("2026-06-01", "2026-07-01", "2026-08-01")


def session_observations(job):
    raw_dir, day = job
    path = raw_dir / f"BTCUSDT_{day}_quotes.csv.gz"
    day_start = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) * SECOND_US
    first = last = None
    n_quotes = 0

    def checked_quotes():
        nonlocal first, last, n_quotes
        for quote in read_quotes(path):
            if not day_start <= quote.time_us < day_start + DAY_US:
                raise ValueError(f"{path.name} contains a receipt time outside {day} UTC")
            if first is None:
                first = quote.time_us
            last = quote.time_us
            n_quotes += 1
            yield quote

    rows = [(float(ob.imbalance), ob.y_up) for ob in make_observations(checked_quotes())]
    if first is None or last - first < DAY_US - 100 * SECOND_US or not rows:
        raise ValueError(f"Missing or incomplete session: {day}")
    return day, n_quotes, np.asarray(rows)


def probability_up(beta, imbalance):
    z = beta[0] + beta[1] * imbalance
    # Algebraically equal to 1/(1+exp(-z)), without overflow on large z.
    return 0.5 + 0.5 * np.tanh(z / 2)


def fit_logistic(imbalance, label):
    """Unpenalized maximum likelihood, with one feature plus an intercept."""
    pi_hat = label.mean()
    if not 0 < pi_hat < 1:
        raise ValueError("Training requires both up and down labels")
    design = np.column_stack((np.ones_like(imbalance), imbalance))
    beta = np.array([log(pi_hat / (1 - pi_hat)), 0.0])

    def log_loss(coefficients):
        z = design @ coefficients
        return np.mean(np.logaddexp(0, z) - label * z)

    for iteration in range(1, 41):
        p = probability_up(beta, imbalance)
        gradient = design.T @ (p - label) / len(label)
        if np.linalg.norm(gradient, ord=np.inf) < 1e-10:
            return beta, iteration - 1
        weights = p * (1 - p)
        hessian = design.T @ (design * weights[:, None]) / len(label)
        step = np.linalg.solve(hessian, gradient)
        loss = log_loss(beta)
        for backtrack in range(24):
            candidate = beta - step * (0.5 ** backtrack)
            if log_loss(candidate) < loss:
                beta = candidate
                break
        else:
            raise RuntimeError("Optimizer could not decrease log loss")
    raise RuntimeError("Logistic regression did not converge")


def brier(label, forecast):
    """Table 5 score: lower squared probability error is better."""
    return float(np.mean((label - forecast) ** 2))


def test_fit():
    x = np.repeat([-1.0, 1.0], 5)
    y = np.array([0, 0, 0, 0, 1, 0, 1, 1, 1, 1])
    beta, _ = fit_logistic(x, y)
    assert np.allclose(beta, [0, log(4)], atol=1e-8)
    assert np.allclose(probability_up(beta, np.array([-1, 1])), [0.2, 0.8], atol=1e-8)
    assert brier(y, 0.5) == 0.25


def evaluate(labelled_rows, beta, training_rate):
    imbalance, label = labelled_rows.T
    probability = probability_up(beta, imbalance)
    return (
        len(label),
        float(label.mean()),
        brier(label, probability),
        brier(label, 0.5),
        brier(label, training_rate),
    )


def main(raw_dir):
    test_fit()
    print("Synthetic check passed: recovered 20% and 80% up probabilities.", flush=True)
    # Never enumerate the directory: only schedule files on these allowlists.
    with ProcessPoolExecutor(max_workers=5) as workers:
        train_sessions = list(workers.map(session_observations, [(raw_dir, d) for d in DEVELOPMENT]))
        train = np.concatenate([rows for _, _, rows in train_sessions])
        x_train, y_train = train.T
        training_rate = float(y_train.mean())
        beta, steps = fit_logistic(x_train, y_train)
        print(f"fit only on {len(train_sessions)} development days, {len(train):,} labels, "
              f"{sum(n for _, n, _ in train_sessions):,} quotes", flush=True)
        print(f"training up rate={training_rate:.8f}; beta0={beta[0]:.8f}; "
              f"beta1={beta[1]:.8f}; Newton steps={steps}", flush=True)
        for imbalance in [-0.8, 0.0, 0.8]:
            print(f"imbalance {imbalance:+.6f} -> p(up)={probability_up(beta, imbalance):.8f}", flush=True)
        validation_sessions = list(workers.map(session_observations, [(raw_dir, d) for d in VALIDATION]))

    print("validation date | labels | realized up rate | model Brier | 50/50 Brier | training-rate Brier")
    for day, _, rows in validation_sessions:
        n, rate, model, fifty, fixed = evaluate(rows, beta, training_rate)
        print(f"{day} | {n:,} | {rate:.8f} | {model:.8f} | {fifty:.8f} | {fixed:.8f}")
    pooled = np.concatenate([rows for _, _, rows in validation_sessions])
    n, rate, model, fifty, fixed = evaluate(pooled, beta, training_rate)
    print(f"POOLED | {n:,} | {rate:.8f} | {model:.8f} | {fifty:.8f} | {fixed:.8f}")
    print(f"Relative Brier reductions: {(fifty-model)/fifty:.3%} vs 50/50, "
          f"{(fixed-model)/fixed:.3%} vs training up rate.")
    print("Final holdout not read. Provisional 1-second quote-gap rule. No execution or P&L result.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_directory", type=Path)
    args = parser.parse_args()
    main(args.raw_directory)
