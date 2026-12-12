import csv
import gzip
import json
import unittest
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import replay as r
from replay import D, Quote, SECOND


def quote(t, mid, size="1"):
    return Quote(t, D(mid)-1, D(mid)+1, D("3"), D(size))


class ReplayTest(unittest.TestCase):
    def test_shared_cases(self):
        path = Path(__file__).parent / "fixtures/replay_cases.json"
        for case in json.loads(path.read_text(), parse_float=D)["cases"]:
            with self.subTest(case=case["id"]):
                quotes = [Quote(**row) for row in case["quotes"]]
                book = dict(r.snapshots(quotes, 0, 4))
                t = case["decision_at_us"]
                now = book[t]
                result = r.pair(book, t, (now.ask + now.bid)/2)
                for key, value in case["expected"].items():
                    self.assertEqual(result[key], value)

    def test_ties_boundaries_and_invalid_update(self):
        quotes = [quote(750000, 9999), quote(750000, 10000),
                  quote(SECOND, 10001)._replace(bid=D(11000)), quote(SECOND+1, 10002)]
        book = dict(r.snapshots(quotes, 0, 2))
        self.assertIsNone(book[0])
        self.assertEqual(book[SECOND], quotes[2])
        self.assertEqual(r.problem(book[SECOND], SECOND, "now"), "invalid_now")
        self.assertEqual(book[SECOND+r.DELAY], quotes[3])
        book = dict(r.snapshots(quotes[:2], 0, 2))
        self.assertEqual(book[SECOND], quotes[1])
        self.assertFalse(r.problem(book[SECOND], SECOND, "now"))
        self.assertEqual(r.problem(book[SECOND], SECOND+1, "now"), "stale_now")

    def test_candidate_spacing_precedes_pair_filter(self):
        quotes = [quote(0, 10000), quote(SECOND, 10005, ".009"), quote(2*SECOND, 10020),
                  quote(30*SECOND, 10000), quote(31*SECOND, 10005, ".01")]
        rows = list(r.events("toy", dict(r.snapshots(quotes, 0, 32))))
        self.assertEqual([row["decision_at_us"] for row in rows], [SECOND, 31*SECOND])
        self.assertEqual(rows[0]["exclusion_reason"], "insufficient_now_size")
        self.assertEqual(rows[1]["exclusion_reason"], "missing_wait")
        self.assertNotIn("wait_minus_now_bps", rows[1])
        self.assertEqual(rows[0]["jump_bps"], 5)

    def test_matched_costs_and_original_features(self):
        quotes = [quote(0, 9995), quote(SECOND, 10000), quote(1050000, 10002),
                  quote(2*SECOND, 9997), quote(2050000, 10003),
                  quote(30*SECOND, 9995), quote(31*SECOND, 10000),
                  quote(32*SECOND, 10002), quote(32050000, 10003, ".001")]
        rows = list(r.events("toy", dict(r.snapshots(quotes, 0, 33))))
        actions = {("toy", SECOND): "wait", ("toy", 31*SECOND): "now"}
        scored = list(r.summaries("toy", rows, actions))
        self.assertEqual(scored[0]["policy_savings_vs_wait_bps"], 1)
        self.assertEqual(scored[1]["policy_savings_vs_now_bps"], 3)
        self.assertEqual(scored[2]["policy_savings_vs_now_bps"], -1)
        self.assertEqual(rows[0]["imbalance_t"], D(".5"))
        self.assertEqual(rows[0]["spread_bps_t"], 2)
        primary, matched, delayed = r.summaries("toy", rows)
        self.assertEqual((primary["pairs"], primary["dearer"], primary["cheaper"]), (2, 1, 1))
        self.assertEqual((matched["pairs"], delayed["pairs"]), (1, 1))
        self.assertEqual(matched["mean_wait_minus_now_bps"], -3)
        self.assertEqual(delayed["mean_wait_minus_now_bps"], 1)
        self.assertEqual(delayed["mean_now_usdt"], D("100.03"))
        self.assertEqual(list(r.exclusions("toy", rows))[0]["reason"], "insufficient_wait_size")

    def test_archive_to_csv(self):
        day = "2026-06-01"
        with TemporaryDirectory() as tmp, chdir(tmp):
            Path("data/raw").mkdir(parents=True)
            with gzip.open(f"data/raw/{day}.csv.gz", "wt") as stream:
                stream.write("exchange,symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n")
                for i, mid in enumerate([10000, 10006, 10006]):
                    stamp = r.midnight(day) + i*SECOND
                    stream.write(f"binance,BTCUSDT,0,{stamp},1,{mid+1},{mid-1},2\n")
            r.run(day, False)
            folder = Path("data/derived/validation") / day
            with (folder/"events.csv").open() as stream:
                row, = csv.DictReader(stream)
            self.assertEqual(list(row), r.FIELDS)
            self.assertEqual(row["ask_now"], "10007")
            with (folder/"daily.csv").open() as stream:
                self.assertEqual([x["tied"] for x in csv.DictReader(stream)], ["1"]*3)

    def test_guard_and_order(self):
        self.assertEqual(len(r.DATES), 15)
        with self.assertRaises(ValueError):
            r.run("2026-09-01", True)
        with self.assertRaises(ValueError):
            list(r.snapshots([quote(10, 100), quote(9, 101)], 0, 2))
