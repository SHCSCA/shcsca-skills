"""Offline contract and normalization checks. All identifiers and values are synthetic."""
import copy
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from validate_snapshot import validate, validated_snapshot
from workbench_data import parse_timestamp, prepare_snapshot


def make_snapshot():
    """One product with an explicit zero, a missing score, and independent keyword clocks."""
    return {
        "generatedAt": "2027-01-02T10:00:00+08:00",
        "datasets": [{
            "id": "fixture", "name": "样例产线",
            "freshness": [
                {"label": "前台", "source": "亚马逊 + 卖家精灵", "level": "live",
                 "time": "2027-01-02 09:55 北京"},
                {"label": "关键词", "source": "西柚", "level": "hourly",
                 "time": "2027-01-01T17:00:00-08:00"},
                {"label": "流量", "source": "西柚", "level": "daily", "time": "2026-12-31"},
            ],
            "products": [{
                "asin": "B000000001", "brand": "Example", "actionCode": "hold",
                "actionBullets": ["先守现价，三天后再比较自然位。"],
                "actionReason": "排名变化尚未持续。", "counterEvidence": "同组其他款排名同步。",
                "liveCheckedAt": "2027-01-02T09:55:00+08:00",
                "effectivePrice": 29, "buyboxNow": 29, "hasBuyBox": True,
                "latestRank": 7, "star": 4.5, "reviews": 30,
                "stockQty": 4, "stockLimit": 10, "isLimitCapped": False,
                "daily": [
                    {"date": "12-31", "rank": 8, "org": 15, "ad": 0},
                    {"date": "01-01", "rank": 9, "org": None, "ad": None},
                    {"date": "01-02", "price": 29, "buybox": 29, "rank": 7,
                     "org": None, "ad": None},
                ],
                "keywords": [{
                    "keyword": "test keyword", "latestOrRank": 3, "latestSpRank": 12,
                    "orUpdated": "01-02 09:00 北京", "spUpdated": "01-01 23:20 北京",
                }],
            }],
        }],
    }


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.data = make_snapshot()
        self.ds = self.data["datasets"][0]
        self.p = self.ds["products"][0]
        self.k = self.p["keywords"][0]

    def prepared(self):
        data, errors, _ = validated_snapshot(self.data)
        self.assertFalse(errors)
        return data["datasets"][0]["products"][0]

    def invalid(self, field):
        errors, _ = validate(self.data)
        self.assertTrue(any(field in error for error in errors), errors)

    def test_optional_anchor_local_images_and_year_rollover(self):
        before = copy.deepcopy(self.data)
        data, errors, warnings = validated_snapshot(self.data)
        self.assertFalse(errors)
        self.assertEqual(len(warnings), 1)
        self.assertIn("anchorAsin", warnings[0])
        ds = data["datasets"][0]
        self.assertEqual((ds["asOfDate"], ds["marketplace"], ds["currency"]), ("2027-01-02", "US", "USD"))
        p = ds["products"][0]
        self.assertEqual(p["scoreThrough"], "2026-12-31")
        self.assertEqual(p["daily"][0]["date"], "2026-12-31")
        self.assertEqual(p["rank3d"], [None, 8])
        self.assertEqual(p["ad3d"], [None, None, None])
        self.assertEqual(p["actionLabel"], "暂不动")
        self.assertEqual(prepare_snapshot(data), data)
        p["actionBullets"].append("second")
        self.assertEqual(self.data, before)

    def test_empty_optional_arrays_and_unobserved_fields(self):
        self.p.update(keywords=[], daily=[], hourlyBuyBox=[], stockQty=None, stockLimit=None,
                      hasBuyBox=None, buyboxNow=None)
        self.ds["freshness"] = self.ds["freshness"][:1]
        p = self.prepared()
        self.assertIsNone(p["scoreThrough"])
        self.assertIsNone(p["highPrice"])
        self.assertIsNone(p["hasBuyBox"])
        self.assertEqual(p["rank7d"], [None, None])
        self.assertEqual(p["ad7d"], [None, None, None])

    def test_replay_different_dates_same_asin(self):
        self.ds["asOfDate"] = "2027-01-02"
        self.data["generatedAt"] = "2027-01-03T10:00:00+08:00"
        second = copy.deepcopy(self.ds)
        second["id"] = "another"
        self.data["datasets"].append(second)
        self.invalid("Duplicate ASIN")
        second["marketplace"] = "CA"
        self.prepared()
        second["marketplace"] = "US"
        second["asOfDate"] = "2027-01-03"
        second["freshness"][0]["time"] = "2027-01-03 09:55 北京"
        second["products"][0]["liveCheckedAt"] = "2027-01-03T09:55:00+08:00"
        self.prepared()
        second["asOfDate"] = "2027-01-04"
        self.invalid("asOfDate")

    def test_missing_public_price_requires_explanation(self):
        self.p.update(buyboxNow=None, effectivePrice=None)
        self.p["daily"][-1].update(buybox=None, price=None)
        self.invalid("effectivePrice")
        self.p["hasBuyBox"] = False
        self.invalid("priceSummary")
        self.p["priceSummary"] = "页面显示当前不可购买，其他报价也未列出售价。"
        self.assertIsNone(self.prepared()["effectivePrice"])

    def test_identity_anchor_and_unbounded_advice(self):
        self.p.update(isAnchor=True, actionCode="anchor", actionBullets=["复查排名。"] * 8)
        data, errors, warnings = validated_snapshot(self.data)
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(data["datasets"][0]["anchorAsin"], self.p["asin"])
        self.ds["anchorAsin"] = "B999999999"
        self.invalid("anchorAsin")
        self.ds["anchorAsin"] = self.p["asin"]
        self.p["isAnchor"] = False
        self.invalid("isAnchor")
        duplicate = copy.deepcopy(self.p)
        duplicate["asin"] = duplicate["asin"].lower()
        self.ds["products"].append(duplicate)
        self.invalid("Duplicate ASIN")
        self.p["asin"] = "invalid"
        self.invalid(".asin")

    def test_advice_counter_evidence_and_nested_text(self):
        for field, value in (("actionBullets", []), ("actionBullets", [" "]),
                             ("actionBullets", ["数据不足"]), ("counterEvidence", None),
                             ("counterEvidence", "快照"), ("painPoints", ["待核实"]),
                             ("defaultMemo", "待观察"), ("extra", {"note": "观测窗口"})):
            with self.subTest(field=field):
                self.ds["products"][0] = dict(self.p, **{field: value})
                self.invalid(field)

    def test_live_data_and_stock_limits(self):
        self.p["stockQty"] = self.p["stockLimit"]
        self.invalid("isLimitCapped")
        self.p["isLimitCapped"] = True
        self.prepared()
        self.p["stockQty"] = None
        self.invalid("isLimitCapped")
        self.p["isLimitCapped"] = False
        self.p["stockQty"] = 0
        self.prepared()
        end = self.p["daily"][-1]
        for field, value in (("buybox", None), ("rank", 99), ("price", 19), ("stockQty", None),
                             ("star", 2.5), ("reviews", 0)):
            with self.subTest(field=field):
                self.p["daily"][-1] = dict(end, **{field: value})
                self.invalid(field)

    def test_lost_buybox_does_not_imply_high_price_or_no_offer(self):
        self.p["hasBuyBox"] = False
        self.invalid("buyboxNow")
        self.p["buyboxNow"] = self.p["daily"][-1]["buybox"] = None
        self.p["offerNow"] = 29
        p = self.prepared()
        self.assertIsNone(p["highPrice"])
        self.assertEqual(p["offerNow"], 29)
        self.p["hasHighPrice"] = False
        self.assertIs(self.prepared()["highPrice"], False)
        self.p["highPrice"] = True
        self.invalid("hasHighPrice")

    def test_independent_clocks_and_no_false_rank(self):
        del self.k["spUpdated"]
        self.invalid("spUpdated")
        self.k["spCapturedAt"] = "2027-01-01T07:20:42-08:00"
        self.assertEqual(self.prepared()["keywords"][0]["spUpdated"], self.k["spCapturedAt"])
        self.k["spUpdated"] = "01-02 09:00 北京"
        self.invalid("spUpdated")
        self.k.update(spCapturedAt=None, spUpdated="未见上榜", latestSpRank=None)
        self.prepared()
        self.k["latestOrRank"] = 0
        self.invalid("latestOrRank")

    def test_timestamp_parsing_and_source_date_rules(self):
        self.assertIsNone(parse_timestamp("2027-01-02 09:00"))
        self.assertEqual(parse_timestamp("2027-01-02 09:00 北京时间"), parse_timestamp("2027-01-02T01:00Z"))
        self.assertEqual(parse_timestamp("美西 07/01 12 时", dt.date(2027, 7, 2)),
                         parse_timestamp("2027-07-01T19:00Z"))
        self.assertEqual(parse_timestamp("2027-01-02 09:20–09:55 北京"), parse_timestamp(self.p["liveCheckedAt"]))
        self.ds["asOfDate"] = "2027-01-01"
        self.invalid("asOfDate")
        self.ds.pop("asOfDate")
        self.ds["freshness"][0]["time"] = "2027-01-01 09:55 北京"
        self.invalid("asOfDate")
        self.ds["freshness"][0]["time"] = "2027-01-02 10:00"
        self.invalid("time zone")
        self.ds["freshness"].pop()
        self.invalid("daily source")
        self.ds["freshness"].pop()
        self.invalid("hourly source")
        self.p["liveCheckedAt"] = "2027-01-02T11:00+08:00"
        self.invalid("generatedAt")

    def test_daily_cutoff_real_zeroes_and_missing_samples(self):
        self.assertEqual(self.prepared()["daily"][0]["ad"], 0)
        self.p["daily"][-1]["ad"] = 0
        self.invalid("scoreThrough")
        self.p["daily"][-1]["ad"] = None
        self.p["daily"][-1]["date"] = "2027-01-01"
        self.invalid("Duplicate")
        self.p["daily"][-1]["date"] = "02-30"
        self.invalid(".date")

    def test_recalculate_windows_for_two_independent_endpoints(self):
        first = dt.date(2026, 12, 18)
        self.p["daily"] = [
            {"date": (first + dt.timedelta(days=i)).isoformat(), "rank": i + 1,
             "org": i + 1 if i < 14 else None, "ad": int(i == 13) if i < 14 else None}
            for i in range(16)
        ]
        self.p.update(latestRank=16, rank7d=[1, 1], ad7d=[0, 1, 999], org3d=[1, 1, 0])
        self.p["daily"].reverse()
        p = self.prepared()
        self.assertEqual(p["rank3d"], [12, 15])
        self.assertEqual(p["rank7d"], [6, 13])
        self.assertEqual(p["org7d"], [28, 77, 175.0])
        self.assertEqual(p["org3d"], [30, 39, 30.0])
        self.assertEqual(p["ad7d"], [0, 1, None])
        self.p["daily"].pop(3)
        p = self.prepared()
        self.assertEqual(p["ad7d"], [0, None, None])
        self.assertEqual(p["org3d"], [30, None, None])
        self.assertEqual(p["rank7d"], [6, None])
        self.assertEqual(p["rank3d"], [None, 15])

    def test_hourly_order_epoch_and_duplicate_wall_clock(self):
        self.p["hourlyBuyBox"] = [
            {"source": "A", "label": "01/02 09:50", "price": 29},
            {"source": "B", "capturedAt": "2027-01-01T17:00:00-08:00", "price": 31},
            {"source": "C", "label": "12/31 23:45", "price": 28},
        ]
        points = self.prepared()["hourlyBuyBox"]
        self.assertEqual([pt["source"] for pt in points], ["C", "B", "A"])
        self.assertEqual(points[-1]["sampleEpoch"] - points[-2]["sampleEpoch"], 50 * 60000)
        self.assertEqual(points[-1]["label"], "01/02 09:50")

    def test_date_specific_legacy_values_cannot_be_relabelled(self):
        self.p["hourlyAdCompare"] = {"keyword": self.k["keyword"], "day29": 3, "day30": 0, "sampleHours": 20}
        self.k.update(dec30OrMedian=2.5, dec30SpCount=0, dec30N=20)
        p = self.prepared()
        self.assertIsNone(p["keywords"][0]["hourlySpCount"])
        self.assertIsNone(p["hourlyAdCompare"].get("currentCount"))
        self.ds["freshness"][1]["time"] = "美西 12/30 20 时 · 北京 12/31 12 时"
        p = self.prepared()
        self.assertEqual(p["hourlyAdCompare"]["previousDate"], "2026-12-29")
        self.assertEqual(p["hourlyAdCompare"]["currentDate"], "2026-12-30")
        self.assertEqual(p["hourlyAdCompare"]["previousCount"], 3)
        self.assertEqual(p["hourlyAdCompare"]["currentCount"], 0)
        self.assertEqual(p["keywords"][0]["hourlyOrMedian"], 2.5)
        self.assertEqual(p["keywords"][0]["hourlySpCount"], 0)
        self.assertEqual(p["keywords"][0]["hourlySampleCount"], 20)

    def test_zero_and_excess_sample_counts(self):
        self.k.update(hourlySampleCount=0, hourlySpCount=0)
        self.assertIsNone(self.prepared()["keywords"][0]["hourlySpCount"])
        self.k.update(hourlySampleCount=20, hourlySpCount=0)
        self.assertEqual(self.prepared()["keywords"][0]["hourlySpCount"], 0)
        self.k["hourlySpCount"] = 21
        self.invalid("hourlySpCount")

    def test_malformed_data_returns_diagnostics(self):
        for data in (None, [], {}, {"datasets": [None]}, {"datasets": [{"products": [4]}]}):
            with self.subTest(data=data):
                self.assertTrue(validate(data)[0])
        for field in ("asin", "actionCode", "keywords", "daily", "hourlyBuyBox", "painPoints", "latestRank"):
            with self.subTest(field=field):
                self.ds["products"][0] = dict(self.p, **{field: {"bad": True}})
                self.invalid(field)

    def test_cli_bom_strict_and_bad_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.json"
            command = [sys.executable, "-B", str(SCRIPTS / "validate_snapshot.py"), "--input", str(src)]
            src.write_text(json.dumps(self.data), encoding="utf-8-sig")
            result = subprocess.run(command, capture_output=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn(b"Validation PASSED: 0 errors", result.stdout)
            result = subprocess.run(command + ["--strict"], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Validation FAILED", result.stdout)
            src.write_text("{broken", encoding="utf-8")
            result = subprocess.run(command, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"[ERROR]", result.stdout)
            self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
