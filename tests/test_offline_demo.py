import contextlib
import io
import unittest
from decimal import Decimal

import demo


class OfflineDemoTest(unittest.TestCase):
    def test_cutoff_uses_only_available_quotes(self):
        event = demo.synthetic_event()
        self.assertEqual(event["decision_at_us"], 1_000_000)
        self.assertEqual(event["jump_bps"], Decimal("6"))
        self.assertEqual(event["now_quote_at_us"], 920_000)
        self.assertEqual(event["now_quote_at_us_50ms"], 1_015_000)
        self.assertEqual(event["wait_quote_at_us"], 1_920_000)
        self.assertEqual(event["wait_quote_at_us_50ms"], 2_015_000)
        self.assertTrue(event["pair_valid"])
        self.assertTrue(event["pair_valid_50ms"])
        self.assertEqual(event["wait_minus_now_usdt"], Decimal("-0.1500"))
        self.assertEqual(event["wait_minus_now_usdt_50ms"], Decimal("0.1000"))

    def test_recorded_results_are_labeled_separately(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            demo.show_synthetic()
            demo.show_recorded()
        result = out.getvalue()
        self.assertLess(result.index("SYNTHETIC EXAMPLE"), result.index("RECORDED STUDY"))
        self.assertIn("not recomputed", result)
        self.assertIn("Primary holdout (37 events): +0.117 bps", result)
        self.assertIn("Matched validation at +50 ms (85 events): -0.035 bps", result)
