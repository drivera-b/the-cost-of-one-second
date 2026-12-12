import csv
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import timing_model as tm


def synthetic_row(day, seconds=1, imbalance="-0.8", spread="0.1", delta="-2", delayed=True):
    t = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() + seconds) * tm.SECOND
    row = {
        "session_utc": day, "decision_at_us": t, "jump_bps": "6", "mid_t": "100000",
        "spread_bps_t": spread, "imbalance_t": imbalance,
    }
    for suffix, shift in (("", 0), ("_50ms", tm.DELAY)):
        start = Decimal(100000)
        end = start + Decimal(delta) * 10
        row.update({key + suffix: value for key, value in {
            "now_quote_at_us": t + shift - 80_000,
            "wait_quote_at_us": t + shift + tm.SECOND - 80_000,
            "ask_now": start, "ask_wait": end, "ask_size_now": "0.01", "ask_size_wait": "0.02",
            "pair_valid": True, "exclusion_reason": "",
            "wait_minus_now_usdt": (end - start) * tm.SIZE, "wait_minus_now_bps": delta,
        }.items()})
    if not delayed:
        row.update(pair_valid_50ms=False, exclusion_reason_50ms="insufficient_wait_size",
                   wait_minus_now_usdt_50ms="", wait_minus_now_bps_50ms="")
    return row


def save(root, day, rows):
    path = tm.input_path(root, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, tm.REQUIRED_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


class TimingModelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.day = tm.DEVELOPMENT[0]

    def read(self, *rows):
        return list(tm.load_day(save(self.root, self.day, rows), self.day))

    def test_receipt_and_cost_labels(self):
        event, = self.read(synthetic_row(self.day))
        self.assertEqual(event.features, (-.8, .1))
        self.assertEqual(event.primary, tm.Pair(1000, 999.8, -2))

    def test_detects_future_quotes_even_if_marked_valid(self):
        row = synthetic_row(self.day)
        row["wait_quote_at_us"] = row["decision_at_us"] + tm.SECOND + 1
        with self.assertRaisesRegex(ValueError, "after cutoff"):
            self.read(row)

    def test_detects_misstated_cost_labels(self):
        row = synthetic_row(self.day)
        row["wait_minus_now_bps_50ms"] = "3"
        with self.assertRaisesRegex(ValueError, "disagrees"):
            self.read(row)

    def test_rejects_duplicate_event_keys(self):
        row = synthetic_row(self.day)
        with self.assertRaisesRegex(ValueError, "unique"):
            self.read(row, row)

    def test_rejects_unexplained_excluded_row(self):
        row = synthetic_row(self.day, delayed=False)
        row["exclusion_reason_50ms"] = ""
        with self.assertRaisesRegex(ValueError, "needs a reason"):
            self.read(row)

    def training_rows(self, day):
        return [
            synthetic_row(day, 1, "-0.8", "0.1", "-2"),
            synthetic_row(day, 31, "-0.8", "0.3", "-2"),
            synthetic_row(day, 61, "0.8", "0.1", "2"),
            synthetic_row(day, 91, "0.8", "0.3", "2"),
        ]

    def test_ridge_with_a_known_solution(self):
        model = tm.fit_ridge(self.read(*self.training_rows(self.day)))
        self.assertEqual(model.means, (0., .2))
        self.assertAlmostEqual(model.weights[0], 1.6)
        self.assertAlmostEqual(model.weights[1], 0)
        self.assertEqual(model.action((-.8, .1)), "wait")
        self.assertEqual(model.action((.8, .3)), "now")
        self.assertEqual(model.action((0, .2)), "now")

    def test_fit_refuses_validation_rows(self):
        rows = self.read(*self.training_rows(self.day))
        validation = [replace(row, day=tm.VALIDATION[0]) for row in rows]
        with self.assertRaisesRegex(ValueError, "Only development"):
            tm.fit_ridge(validation)

    def test_latency_keeps_original_actions_on_common_pairs(self):
        model = tm.fit_ridge(self.read(*self.training_rows(self.day)))
        first = synthetic_row(self.day, delta="-2")
        # With delay, waiting costs more on this event. Keep the original action.
        first["ask_wait_50ms"] = "100020"
        first["wait_minus_now_usdt_50ms"] = "0.2"
        first["wait_minus_now_bps_50ms"] = "2"
        second = synthetic_row(self.day, 31, "0.8", delta="2", delayed=False)
        report = tm.score(self.read(first, second), model)
        self.assertEqual(report["primary"]["pairs"], 2)
        self.assertEqual(report["primary"]["savings_vs_now_bps"], 1)
        self.assertEqual(report["primary"]["savings_vs_wait_bps"], 1)
        self.assertEqual(report["matched"]["pairs"], report["matched_50ms"]["pairs"])
        self.assertEqual(report["matched_50ms"]["pairs"], 1)
        self.assertEqual(report["matched_50ms"]["chosen_wait"], 1)
        self.assertEqual(report["matched_50ms"]["savings_vs_now_bps"], -2)

    def test_exact_stage_paths_and_no_holdout(self):
        self.assertEqual(tm.input_path(self.root, tm.VALIDATION[0]).parent.parent.name, "validation")
        with self.assertRaisesRegex(ValueError, "not a development or validation"):
            tm.input_path(self.root, "2026-09-01")

    def test_complete_workflow_on_synthetic_exports(self):
        for day in (*tm.DEVELOPMENT, *tm.VALIDATION):
            save(self.root, day, self.training_rows(day))
        report = tm.run(self.root)
        self.assertEqual(report["model"]["training_pairs"], 48)
        self.assertEqual(report["validation_pooled"]["primary"]["pairs"], 12)
        self.assertEqual(report["validation_pooled"]["primary"]["savings_vs_now_bps"], 1)
        self.assertEqual(report["validation_pooled"]["primary"]["savings_vs_wait_bps"], 1)


if __name__ == "__main__":
    unittest.main()
