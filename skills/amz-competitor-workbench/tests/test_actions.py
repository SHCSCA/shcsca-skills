"""Offline tests for action forecasts, historical scoring, and data isolation."""

import copy
from pathlib import Path
import json
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from append_history import append_history
from review_history import process, collect
from validate_snapshot import validated_snapshot
from render_workbench import render_html
import operations
from test_followup import day, visit, call, ASIN

RIVAL = "B000000009"
PARENT = "B000000010"


def operation(offset=0, direction="升"):
    prediction = {name: direction for name in ("rank", "org", "orders")}
    return dict(date=day(offset), action="单件价由 45 变为 40", context="同一卖家",
                reason="价格差扩大", risk="同类也降价", response="本品先不跟价", stop="若掉单就查词位",
                three=dict(prediction), seven=dict(prediction))


def sample(i=0, *, start=-7, mode="live", rival=RIVAL, anchor=ASIN, expect=None,
           score_day=None, market="US", parent=PARENT, source="Shop daily"):
    cutoff = i-1 if score_day is None else score_day
    own, other = [], []
    for j in range(start, i+1):
        # Extreme values on the action day make any accidental inclusion visible.
        orders = 500 if not j else 4 if j < 0 else 5
        rank = 700 if not j else 100 if j < 0 else 90
        organic = 800 if not j else 10 if j < 0 else 12
        own.append(dict(date=day(j), ownOrders=orders))
        other.append(dict(date=day(j), rank=rank, org=organic if j <= cutoff else None,
                          price=45 if j < 0 else 40))
    data = visit(i, mode=mode, market=market, asin=anchor, scores=cutoff,
                 daily=own, orderSource=source)
    ds = data["datasets"][0]
    ds["categoryName"] = "Example"
    product = dict(asin=rival, brand="Other", actionCode="watch", isAnchor=False, parentAsin=parent,
                   effectivePrice=other[-1]["price"], actionReason="近期变价", counterEvidence="活动结束",
                   actionBullets=["对比相同规格商品。"], daily=other, scoreThrough=day(cutoff))
    if expect:
        product["operations"] = [operation(i, expect)]
    ds["products"].append(product)
    return data


def competitor(data):
    return data["datasets"][0]["products"][1]


def seller(data):
    return data["datasets"][0]["products"][0]


def prepared(data):
    doc, errors, _ = validated_snapshot(data)
    if errors:
        raise AssertionError(errors)
    return doc


class ActionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.book = self.directory / "history.jsonl"

    def read(self, data, committed=False):
        document = process(prepared(data), self.book, require_committed=committed)
        return competitor(document).get("actionReviews", [])

    def write(self, data):
        append_history(data, self.book)
        return self.read(data, committed=True)

    def unresolved(self, rows):
        for r in rows:
            for key in operations.METRICS:
                self.assertIsNone(r[key]["hit"])
                self.assertIsNone(r[key]["actual"])

    def invalid(self, data):
        self.assertTrue(validated_snapshot(data)[1])

    def rejected(self, data):
        original = self.book.read_bytes()
        with self.assertRaises(ValueError):
            append_history(data, self.book)
        self.assertEqual(original, self.book.read_bytes())

    def test_direction_thresholds(self):
        for key, pre, post, expected in [
                ("rank", 20, 18, "升"), ("rank", 20, 22, "降"), ("rank", 20, 19, "平"),
                ("org", 40, 32, "降"), ("org", 40, 48, "升"), ("org", 40, 47, "平"),
                ("org", 0, 1, "升"), ("org", 0, 0, "平"), ("org", 0.5, 0.4, "降"),
                ("orders", 0, 1, "平"), ("orders", 1, 0, "平"), ("orders", 0, 2, "升"),
                ("orders", 10, 8, "降"), ("orders", 10, 12, "升"), ("orders", 11, 13, "平")]:
            with self.subTest(metric=key, before=pre, after=post):
                self.assertEqual(operations.classify(key, pre, post), expected)

    def test_changes_require_adjacent_dates(self):
        daily = [dict(date=day(-1), price=45, hasBuyBox=True, prime=None),
                 dict(date=day(0), price=40, hasBuyBox=False, prime=39),
                 dict(date=day(2), price=55, hasBuyBox=True)]
        events = operations.detected(dict(daily=daily))
        self.assertEqual([e["date"] for e in events], [day(0)])
        for label in ("普通价", "会员价", "购物车"):
            self.assertIn(label, events[0]["action"])

    def test_same_day_freeze_and_no_double_count(self):
        original = sample(expect="升")
        initial = self.write(original)
        self.assertEqual(len(initial), 1)
        self.unresolved(initial[0]["results"])
        self.assertEqual(append_history(original, self.book)["unchanged"], 2)
        for field in ("action", "reason", "response", "stop", "context", "risk", "three", "seven"):
            with self.subTest(field=field):
                other = copy.deepcopy(original)
                task = competitor(other)["operations"][0]
                if field in ("three","seven"):
                    task[field]["org"] = "平"
                else:
                    task[field] += "！"
                self.rejected(other)
        # Later intraday reads without a duplicate forecast must preserve the first call.
        again = self.write(sample())
        self.assertEqual(initial, again)
        self.write(sample(5))
        self.rejected(sample(2, expect="平"))

    def test_invalid_input_never_supplies_a_verified_result(self):
        for key in ("date","three","seven","stop","extra"):
            data = sample(expect="升")
            op = competitor(data)["operations"][0]
            if key == "date":
                op[key] = day(-1)
            elif key == "three":
                op[key]["org"] = None
            elif key == "seven":
                del op[key]["orders"]
            else:
                op[key] = " "
            self.invalid(data)
        duplicate = sample(expect="升")
        competitor(duplicate)["operations"].append(operation())
        self.invalid(duplicate)
        data = sample(expect="升")
        seller(data)["operations"] = [operation()]
        self.invalid(data)
        for key in ("actionReviews", "study"):
            data = sample()
            competitor(data)[key] = []
            self.invalid(data)
        data = sample()
        data["study"] = {"summary": []}
        self.invalid(data)
        for invalid in (True, -1, 0.9, "0"):
            data = sample()
            seller(data)["daily"][0]["ownOrders"] = invalid
            self.invalid(data)
        data = sample()
        competitor(data)["daily"][0]["ownOrders"] = 0
        competitor(data)["orderSource"] = "unverified"
        self.invalid(data)
        self.invalid(sample(source=" "))
        late = sample(expect="升")
        late["generatedAt"] = day(1)+"T10:00:00-08:00"
        self.invalid(late)

    def test_skip_event_day_wait_for_complete_dates_then_verify(self):
        self.write(sample(expect="升"))
        # Cross-year checks, a partial day and a delayed score release.
        early = self.write(sample(3, score_day=1))[0]["results"]
        self.unresolved(early)
        three, seven = self.write(sample(4, score_day=2))[0]["results"]
        self.assertEqual((three["due"], seven["due"]), (day(3), day(7)))
        self.assertEqual((three["rank"]["pre"], three["rank"]["post"]), (100, 90))
        self.assertEqual((three["orders"]["pre"], three["orders"]["post"]), (12, 15))
        self.assertIsNone(three["org"]["hit"])
        self.unresolved([seven])
        # Only resubmit the missing score later, without moving the promised dates.
        partial = sample(20, start=3, score_day=18)
        for p in partial["datasets"][0]["products"]:
            p["daily"] = [row for row in p["daily"] if row["date"] <= day(7)]
        settled = self.write(partial)[0]["results"]
        self.assertEqual([r["org"]["post"] for r in settled], [36,84])
        self.assertEqual([r["orders"]["post"] for r in settled], [15,35])
        self.assertTrue(all(r[key]["hit"] for r in settled for key in operations.METRICS))
        self.assertEqual(append_history(partial, self.book)["unchanged"], 2)
        self.unresolved(self.read(sample(expect="升"))[0]["results"])

    def test_missing_order_is_not_a_zero(self):
        self.write(sample(expect="升"))
        incomplete = sample(12)
        for row in seller(incomplete)["daily"]:
            if row["date"] == day(2):
                row["ownOrders"] = None
        first = self.write(incomplete)[0]["results"]
        self.assertTrue(all(r["orders"]["actual"] is None for r in first))
        self.assertTrue(all(r["org"]["actual"] == "升" for r in first))
        backfill = sample(14, start=2)
        seller(backfill)["daily"] = [{"date":day(2), "ownOrders":0}]
        competitor(backfill)["daily"] = []
        result = self.write(backfill)[0]["results"]
        self.assertEqual([r["orders"]["post"] for r in result],[10,30])
        self.assertEqual([r["orders"]["actual"] for r in result],["平","平"])

    def test_saved_observations_cannot_reverse_original_baseline(self):
        self.write(sample(expect="升"))
        later = sample(8)
        for row in competitor(later)["daily"][:7]:
            row["rank"] = 50
        original = self.book.read_bytes()
        try:
            append_history(later,self.book)
        except ValueError:
            self.assertEqual(self.book.read_bytes(),original)
        else:
            parts = self.read(later,committed=True)[0]["results"]
            self.assertEqual([r["rank"]["pre"] for r in parts],[100,100])
            self.assertTrue(all(r["rank"]["hit"] for r in parts))

    def test_anchor_change_and_parent_change(self):
        self.write(sample(expect="升"))
        self.rejected(sample(8,anchor="B000000025"))
        self.assertEqual(self.read(sample(8,market="CA")),[])
        self.assertEqual(self.read(sample(8,rival="B000000023")),[])
        partial = self.read(sample(8,parent="B000000026"))[0]["results"]
        self.assertTrue(all(r["rank"]["actual"] is None for r in partial))
        self.assertTrue(all(r["orders"]["actual"] == "升" for r in partial))

    def test_order_source_change_must_not_mix_measurements(self):
        self.write(sample(expect="升"))
        self.rejected(sample(4, source="Other shop"))
        with self.assertRaises(ValueError):
            self.read(sample(8, source="Totals by shipment date"))
        valid = self.write(sample(8))[0]["results"]
        self.assertEqual([r["orders"]["post"] for r in valid], [15, 35])

    def test_same_day_keyword_evidence_and_timing_are_part_of_comparison(self):
        current=sample(expect='升', mode='blind')['datasets'][0]
        ref=operations.input_fingerprint(current, *current['products'])
        other=copy.deepcopy(current)
        other['products'][0]['keywords']=[{'keyword':'test','latestOrRank':1}]
        self.assertNotEqual(operations.input_fingerprint(other,*other['products']),ref)
        other=copy.deepcopy(current)
        other['products'][1]['hourlyBuyBox']=[{'price':10}]
        self.assertNotEqual(operations.input_fingerprint(other,*other['products']),ref)

    def test_blind_inputs_must_match_even_if_results_are_identical(self):
        before = self.directory / "blind_before.jsonl"
        self.book = self.directory / "blind_after.jsonl"
        initial = sample(mode="blind", expect="升")
        revised = copy.deepcopy(initial)
        # Day zero differs. It cannot affect any of the measured results.
        competitor(revised)["daily"][-1]["rank"] = 125
        final = sample(8, mode="blind")
        append_history(initial, before)
        append_history(final, before)
        self.write(revised)
        self.rejected(initial)
        self.write(final)
        previous = collect(before, "blind", {("US", RIVAL)}, day(8))
        rendered = process(prepared(final), self.book, require_committed=True)
        with self.assertRaises(ValueError):
            operations.compare(rendered, previous)

    def test_notes_and_commit_must_match(self):
        self.write(sample(expect="升"))
        premature = sample(3)
        competitor(premature)["actionNotes"] = {day(0): "提前解释"}
        self.rejected(premature)
        data = sample(4)
        competitor(data)["actionNotes"] = {day(-1): "无原判断"}
        self.rejected(data)
        competitor(data)["actionNotes"] = {day(0): "已出现反例"}
        self.assertEqual(self.write(data)[0]["lesson"],"已出现反例")
        competitor(data)["actionNotes"][day(0)] = "只修改了输入文件"
        with self.assertRaises(ValueError):
            self.read(data,committed=True)

    def test_live_and_blind_storage_stay_separate(self):
        self.write(sample(expect="升"))
        self.rejected(sample(4,mode="blind"))
        copied = self.directory / "blind_copy.jsonl"
        copied.write_bytes(self.book.read_bytes())
        with self.assertRaises(ValueError):
            collect(copied,"blind",{("US",RIVAL)},day(4))
        rows = [json.loads(x) for x in self.book.read_text(encoding="utf8").splitlines()]
        rival = next(r for r in rows if r["asin"] == RIVAL)
        rival["actionJournal"]["move"]["three"]["org"] = "降"
        self.book.write_text("".join(json.dumps(r)+"\n" for r in rows),encoding="utf8")
        with self.assertRaises(ValueError):
            self.read(sample(4))

    def test_v2_and_v3_can_be_saved_and_recalled_together(self):
        original = visit(-2,forecasts=[call(expect="flat")])
        append_history(original,self.book)
        first_line = self.book.read_bytes()
        self.write(sample(expect="升"))
        self.assertTrue(self.book.read_bytes().startswith(first_line))
        data = sample(8)
        for row in seller(data)["daily"]:
            row["price"] = 40
        self.write(data)
        final = process(prepared(data),self.book,require_committed=True)
        self.assertEqual(seller(final)["followups"][0]["status"],"hit")
        self.assertEqual(competitor(final)["actionReviews"][0]["results"][1]["rank"]["actual"],"升")
        # A pre-V3 upload must remain independently readable.
        legacy = process(prepared(original),self.book,require_committed=True)
        self.assertFalse(seller(legacy).get("actionReviews"))

    def test_paired_trial_fairness_and_result_recall(self):
        prior = self.directory / "blind_before.jsonl"
        self.book = self.directory / "blind_after.jsonl"
        old = sample(expect="平",mode="blind")
        final = sample(8,mode="blind")
        append_history(old,prior)
        append_history(final,prior)
        self.write(sample(expect="升",mode="blind"))
        self.write(final)
        d = process(prepared(final),self.book,require_committed=True)
        lookup = collect(prior,"blind",{("US",RIVAL)},day(8))
        self.assertTrue(all(not r["missing"] for r in operations.queue(lookup[("US",RIVAL)],day(8))))
        report = operations.compare(copy.deepcopy(d),lookup)
        total = report["study"]["summary"][0]
        self.assertEqual((total["total"],total["changed"],total["oldHit"],total["newHit"]), (6,6,0,6))
        self.assertIn("initActionStudy();",render_html(report))
        for field in ("anchorAsin","action","context"):
            mismatch = copy.deepcopy(d)
            competitor(mismatch)["actionReviews"][0][field] = "changed"
            with self.assertRaises(ValueError):
                operations.compare(mismatch,lookup)
        duplicate=copy.deepcopy(d)
        duplicate["datasets"].append(copy.deepcopy(d["datasets"][0]))
        with self.assertRaises(ValueError):
            operations.compare(duplicate,lookup)


if __name__ == "__main__":
    unittest.main()
