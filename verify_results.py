"""Compare the published aggregates with a rerun on your own quote archives."""
import argparse
import json
from math import isclose
from pathlib import Path
import sys

import replay


ROOT = Path(__file__).resolve().parent
PRED = ROOT / "research/paper_baseline"
TIMING = ROOT / "research/execution_timing"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def compare(actual, expected, context="result"):
    """Match structure, counts and labels exactly; allow floating-point roundoff."""
    if isinstance(expected, dict) and isinstance(actual, dict) and actual.keys() == expected.keys():
        for key, value in expected.items():
            compare(actual[key], value, f"{context}.{key}")
    elif isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        for index, value in enumerate(expected):
            compare(actual[index], value, f"{context}[{index}]")
    elif type(expected) is float and type(actual) in (int, float):
        if not isclose(actual, expected, rel_tol=0, abs_tol=1e-9):
            raise ValueError(f"{context}: numeric mismatch")
    elif type(actual) is not type(expected) or actual != expected:
        raise ValueError(f"{context}: mismatch")


def verify_files(raw_dir, checksums, digest):
    for day, expected in checksums.items():
        path = raw_dir / f"BTCUSDT_{day}_quotes.csv.gz"
        if digest(path) != expected:
            raise ValueError(f"{day}: compressed archive does not match the recorded SHA-256")


def verify_prediction(raw_dir):
    sys.path.insert(0, str(PRED))
    import btc_paper_holdout_run as prediction

    recorded = read_json(PRED / "holdout_results.json")
    development = read_json(PRED / "development_checksums.json")
    compare(list(prediction.DEVELOPMENT), list(development), "development dates")
    verify_files(raw_dir, development, prediction.sha256)
    beta, base_rate, observations = prediction.fit_development(raw_dir)
    compare(observations, 414_930, "prediction training count")
    compare(list(prediction.HOLDOUT), list(recorded["holdout_file_sha256"]), "prediction dates")
    verify_files(raw_dir, recorded["holdout_file_sha256"], prediction.sha256)
    daily, pooled = prediction.score_sessions(beta, base_rate, raw_dir)
    compare(daily, recorded["daily"], "prediction.daily")
    compare(pooled, recorded["pooled"], "prediction.pooled")
    print(f"Prediction: aggregate scores match across {pooled['observations']:,} labels.")


def verify_execution(raw_dir):
    sys.path.insert(0, str(TIMING))
    import execution_holdout as execution

    results = TIMING / "results"
    recorded = read_json(results / "holdout_results.json")
    development = read_json(PRED / "development_checksums.json")
    compare(list(execution.timing.DEVELOPMENT), list(development), "development dates")
    verify_files(raw_dir, development, execution.digest)
    model = execution.fit_development(replay, raw_dir)
    compare(model.training_pairs, 446, "execution training count")
    compare(list(execution.HOLDOUT), list(recorded["source_quote_sha256"]), "execution dates")
    verify_files(raw_dir, recorded["source_quote_sha256"], execution.digest)
    actual = execution.score_sessions(model, replay, raw_dir)
    compare(actual["holdout_by_date"], recorded["holdout_by_date"], "execution.daily")
    compare(actual["holdout_pooled"], recorded["holdout_pooled"], "execution.pooled")
    print(f"Execution: aggregate costs match across {actual['holdout_pooled']['primary']['pairs']} pairs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", choices=["prediction", "execution"])
    parser.add_argument("raw_dir", type=Path)
    args = parser.parse_args()
    {"prediction": verify_prediction, "execution": verify_execution}[args.experiment](args.raw_dir)
