"""Check the published research package without reading any quote archives."""

import json
import unittest
from pathlib import Path
from verify_results import compare


ROOT = Path(__file__).resolve().parents[1]
PRED = ROOT / "research/paper_baseline"
TIMING = ROOT / "research/execution_timing"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class FrozenArtifactsTest(unittest.TestCase):
    def test_prediction_dates_and_pooled_scores(self):
        development = read_json(PRED / "development_checksums.json")
        report = read_json(PRED / "holdout_results.json")
        dates = [row["session"] for row in report["daily"]]
        self.assertEqual(len(development), 12)
        self.assertTrue(all(day < dates[0] for day in development))
        self.assertEqual(dates, list(report["holdout_file_sha256"]))
        for checksum in [*development.values(), *report["holdout_file_sha256"].values()]:
            self.assertRegex(checksum, r"^[a-f0-9]{64}$")
        self.assertEqual(sum(row["observations"] for row in report["daily"]), report["pooled"]["observations"])
        self.assertEqual(round(report["pooled"]["model_brier"], 5), 0.11383)
        self.assertEqual(report["pooled"]["half_brier"], 0.25)

    def test_only_aggregate_execution_artifacts_are_released(self):
        result_dir = TIMING / "results"
        report = read_json(result_dir / "holdout_results.json")
        validation = read_json(result_dir / "validation_results.json")
        self.assertEqual(list(report["holdout_by_date"]), report["execution_holdout_dates"])
        self.assertEqual(set(validation["training"]),
                         {"features", "ridge_alpha", "decision", "training_dates", "training_pairs"})
        self.assertFalse((PRED / "frozen_model.json").exists())
        self.assertFalse((result_dir / "frozen_rule.json").exists())

    def test_aggregate_comparison_rejects_changed_counts_and_costs(self):
        compare({"pairs": 37, "savings": [0.11700000001, None]}, {"pairs": 37, "savings": [0.117, None]})
        with self.assertRaisesRegex(ValueError, "result.pairs"):
            compare({"pairs": 36}, {"pairs": 37})
        with self.assertRaisesRegex(ValueError, "result.savings"):
            compare({"savings": -0.1}, {"savings": 0.1})

    def test_execution_reports_match_the_paper_comparisons(self):
        result_dir = TIMING / "results"
        holdout = read_json(result_dir / "holdout_results.json")["holdout_pooled"]
        validation = read_json(result_dir / "validation_results.json")["validation_pooled"]
        self.assertEqual(holdout["primary"]["pairs"], 37)
        self.assertEqual(holdout["candidates"] - holdout["excluded_primary"], 37)
        self.assertEqual(holdout["matched"]["pairs"], 36)
        self.assertEqual(holdout["matched_50ms"]["pairs"], 36)
        self.assertEqual(holdout["matched"]["chosen_wait"], holdout["matched_50ms"]["chosen_wait"])
        for key, primary in (("savings_vs_now_bps", 0.117), ("savings_vs_wait_bps", 0.194)):
            with self.subTest(benchmark=key):
                self.assertEqual(round(holdout["primary"][key], 3), primary)
                self.assertGreater(holdout["matched_50ms"][key], 0)
                self.assertLess(holdout["matched_50ms"][key], holdout["matched"][key])
        self.assertLess(validation["matched_50ms"]["savings_vs_wait_bps"], 0)
