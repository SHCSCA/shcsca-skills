"""Offline ledger integration tests. No user history or network access."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / "scripts"
sys.path[:0] = [str(SCRIPTS), str(TESTS)]

from append_history import append_history
from test_validation import make_snapshot


class LedgerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ledger = self.root / "历史数据.jsonl"
        self.data = make_snapshot()
        self.dataset = self.data["datasets"][0]
        self.product = self.dataset["products"][0]

    def rows(self):
        return [json.loads(line) for line in self.ledger.read_text(encoding="utf-8-sig").splitlines()
                if line.strip()]

    def command(self, number=0):
        path = self.root / f"input{number}.json"
        path.write_text(json.dumps(self.data), encoding="utf-8-sig")
        return [sys.executable, "-B", str(SCRIPTS / "append_history.py"),
                "--input", str(path), "--ledger", str(self.ledger)]

    def test_source_date_clocks_nulls_and_idempotence(self):
        self.product.update(offerNow=29, highPrice=False, couponNote="符合条件享折扣",
                            stockQty=10, stockLimit=10, isLimitCapped=True,
                            fulfillment="FBA", otherOfferSameSeller=False)
        before = copy.deepcopy(self.data)
        result = append_history(self.data, self.ledger)
        self.assertEqual(result, dict(upserted=1, stale=0, unchanged=0,
                                      total=1, dates=["2027-01-02"]))
        row, = self.rows()
        self.assertEqual(row["date"], "2027-01-02")
        self.assertEqual(row["marketplace"], "US")
        self.assertEqual(row["recordedAt"], self.product["liveCheckedAt"])
        self.assertEqual(row["generatedAt"], self.data["generatedAt"])
        self.assertEqual(row["freshness"], self.dataset["freshness"])
        for field in ("stockQty", "stockLimit", "isLimitCapped", "offerNow", "highPrice",
                      "couponNote", "fulfillment", "otherOfferSameSeller"):
            self.assertEqual(row[field], self.product[field])
        self.assertIsNone(row["primeNow"])
        self.assertIsNone(row["otherOfferFba"])
        self.assertEqual(self.data, before)
        with patch("append_history.os.replace", side_effect=AssertionError("redundant write")):
            self.assertEqual(append_history(self.data, self.ledger)["unchanged"], 1)
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_cli_date_is_an_assertion_and_invalid_input_never_writes(self):
        command = self.command() + ["--date", "2027-01-02"]
        subprocess.run(command, check=True, capture_output=True)
        before = self.ledger.read_bytes()
        for bad in ("2027-01-03", "2027-02-30", "01-02"):
            run = subprocess.run(command[:-1] + [bad], capture_output=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(b"--date", run.stderr)
        self.product["stockQty"] = self.product["stockLimit"]
        run = subprocess.run(self.command(), capture_output=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.ledger.read_bytes(), before)
        with self.assertRaises(ValueError):
            append_history(self.data, self.root / "new" / "ledger.jsonl")
        self.assertFalse((self.root / "new").exists())

    def test_legacy_us_rows_and_other_markets_or_days_remain_distinct(self):
        legacy = {"asin": self.product["asin"], "date": "2027-01-02",
                  "recordedAt": "2027-01-02 09:45 北京时间", "custom": {"note": "保留"}}
        other = {**legacy, "date": "2027-01-01"}
        prefix = ("\ufeff" + json.dumps(other, ensure_ascii=False) + "\r\n").encode()
        self.ledger.write_bytes(prefix + json.dumps(legacy).encode())
        self.assertEqual(append_history(self.data, self.ledger)["total"], 2)
        first, updated = self.rows()
        self.assertEqual(first, other)
        self.assertEqual(updated["custom"], legacy["custom"])
        self.assertEqual(updated["latestRank"], self.product["latestRank"])
        self.dataset["marketplace"] = "CA"
        self.dataset["currency"] = "CAD"
        self.assertEqual(append_history(self.data, self.ledger)["total"], 3)
        self.assertEqual([r.get("marketplace") for r in self.rows()], [None, "US", "CA"])
        self.assertEqual(self.rows()[2]["currency"], "CAD")
        self.assertTrue(self.ledger.read_bytes().startswith(prefix))

    def test_no_ambiguous_update_across_datasets(self):
        second = copy.deepcopy(self.dataset)
        second["id"] = "second"
        self.data["datasets"].append(second)
        with self.assertRaises(ValueError):
            append_history(self.data, self.ledger)
        self.assertFalse(self.ledger.exists())

    def test_reuse_across_years_and_over_a_hundred_products(self):
        self.dataset["products"] = [
            dict(self.product, asin=f"B{i:09}") for i in range(1, 106)
        ]
        self.assertEqual(append_history(self.data, self.ledger)["total"], 105)
        next_year = json.loads(json.dumps(self.data).replace("2027-", "2028-")
                               .replace("2026-", "2027-"))
        self.assertEqual(append_history(next_year, self.ledger)["total"], 210)
        rows = self.rows()
        self.assertEqual({r["date"] for r in rows}, {"2027-01-02", "2028-01-02"})
        self.assertEqual(len({(r["date"], r["asin"]) for r in rows}), 210)

    def test_older_observation_cannot_win_by_later_report_time(self):
        old = {"asin": self.product["asin"], "date": "2027-01-02",
               "recordedAt": "2027-01-02T01:56:00Z", "latestRank": 3}
        without_newline = json.dumps(old).encode()
        self.ledger.write_bytes(without_newline)
        self.assertEqual(append_history(self.data, self.ledger)["stale"], 1)
        self.assertEqual(self.ledger.read_bytes(), without_newline)
        self.product["asin"] = "B000000002"
        self.assertEqual(append_history(self.data, self.ledger)["total"], 2)
        self.assertEqual(self.rows()[0], old)

    def test_legacy_product_keeps_unknown_capture_time_separate(self):
        del self.product["liveCheckedAt"]
        self.product["hasHighPrice"] = False
        append_history(self.data, self.ledger)
        row, = self.rows()
        self.assertIsNone(row["liveCheckedAt"])
        self.assertEqual(row["recordedAt"], self.data["generatedAt"])
        self.assertIs(row["highPrice"], False)
        self.assertIsNone(row["offerNow"])
        self.assertIsNone(row["couponNow"])

    def test_same_reading_retains_the_more_recent_report(self):
        newer = copy.deepcopy(self.data)
        newer["generatedAt"] = "2027-01-02T10:10:00+08:00"
        append_history(newer, self.ledger)
        self.assertEqual(append_history(self.data, self.ledger)["stale"], 1)
        self.assertEqual(self.rows()[0]["generatedAt"], newer["generatedAt"])

    def test_malformed_or_ambiguous_ledger_stays_untouched(self):
        row = {"asin": self.product["asin"], "date": "2027-01-02",
               "recordedAt": "2027-01-02 09:45 北京时间"}
        line = json.dumps(row) + "\n"
        for content in (line + "{broken", line + line, line + "[]",
                        line.replace("{", '{"custom":1,"custom":2,'),
                        line.replace("{", '{"stockQty":NaN,'),
                        json.dumps({**row, "recordedAt": "unknown"})):
            self.ledger.write_bytes(content.encode())
            with self.assertRaisesRegex(ValueError, "ledger line"):
                append_history(self.data, self.ledger)
            self.assertEqual(self.ledger.read_bytes(), content.encode())
            self.assertFalse(list(self.root.glob("*.tmp")))

    def test_atomic_failure_keeps_previous_ledger_and_cleans_temporary_file(self):
        append_history(self.data, self.ledger)
        previous = self.ledger.read_bytes()
        self.product["asin"] = "B000000002"
        with patch("append_history.os.replace", side_effect=OSError("locked")):
            with self.assertRaises(OSError):
                append_history(self.data, self.ledger)
        self.assertEqual(self.ledger.read_bytes(), previous)
        self.assertFalse(list(self.root.glob("*.tmp")))
        self.assertEqual(append_history(self.data, self.ledger)["total"], 2)

    def test_parallel_cli_writers_preserve_every_asin(self):
        expected = {f"B{i:09}" for i in range(1, 7)}
        processes = []
        for i, asin in enumerate(sorted(expected)):
            self.product["asin"] = asin
            processes.append(subprocess.Popen(self.command(i), stdout=subprocess.PIPE,
                                              stderr=subprocess.PIPE))
        exits = [(*p.communicate(timeout=30), p.returncode) for p in processes]
        for out, err, code in exits:
            self.assertEqual(code, 0, (out, err))
        self.assertEqual({row["asin"] for row in self.rows()}, expected)
        self.assertEqual(len(self.rows()), len(expected))


if __name__ == "__main__":
    unittest.main()
