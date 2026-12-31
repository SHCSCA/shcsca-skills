"""Offline regression cases for dated forecasts and event reviews. All data are synthetic."""
import base64
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from append_history import append_history
from review_history import process, score_change
from validate_snapshot import validated_snapshot

ASIN = "B000000001"
PIXEL = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
         "+A8AAQUBAScY42YAAAAASUVORK5CYII=")


def day(offset):
    return (dt.date(2027, 12, 29) + dt.timedelta(days=offset)).isoformat()


def call(metric="price", expect="up", horizon=3, **options):
    return dict(metric=metric, expect=expect, horizon=horizon, reason=" 原因 ", risk=" 反例 ", **options)


def visit(i, *, market="US", asin=ASIN, price=40, mode="live", scores=None, hourly=False, **fields):
    now = day(i) + "T09:00:00-08:00"
    sources = [dict(level="live", label="site", source="example", time=now)]
    if scores is not None:
        fields["scoreThrough"] = day(scores)
        sources.append(dict(level="daily", label="scores", source="example", time=day(scores)))
    if hourly:
        sources.append(dict(level="hourly", label="terms", source="example", time=now))
    product = dict(asin=asin, brand="Example", actionCode="anchor", actionBullets=["复查价格。"],
                   actionReason="价格发生变化。", counterEvidence="同类价格也有变化。",
                   liveCheckedAt=now, effectivePrice=price, buyboxNow=price, hasBuyBox=True, **fields)
    ds = dict(id="fixture", name="Synthetic", asOfDate=day(i), reviewMode=mode, marketplace=market,
              currency="CAD" if market == "CA" else "USD", anchorAsin=asin,
              products=[product], freshness=sources)
    return dict(generatedAt=now, datasets=[ds])


class FollowupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.ledger = self.tmp / "observations.jsonl"

    def read(self, data, committed=False):
        snapshot, errors, _ = validated_snapshot(data)
        self.assertFalse(errors)
        report = process(snapshot, self.ledger, require_committed=committed)
        return report["datasets"][0]["products"][0].get("followups", [])

    def write(self, data):
        append_history(data, self.ledger)
        return self.read(data, committed=True)

    def invalid(self, data):
        self.assertTrue(validated_snapshot(data)[1])

    def command(self, script, *args, ok=True):
        run = subprocess.run([sys.executable, "-B", str(SCRIPTS / (script + ".py")), *map(str, args)],
                             capture_output=True, encoding="utf-8", timeout=30,
                             env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(run.returncode == 0, ok, run.stdout + run.stderr)
        self.assertNotIn("Traceback", run.stderr)
        return run.stdout

    def test_cross_year_intraday_missing_then_settled_once(self):
        initial = visit(0, forecasts=[call(), call(horizon=7)])
        rows = self.write(initial)
        self.assertEqual([r["dueOn"] for r in rows], ["2028-01-01", "2028-01-05"])
        self.assertEqual(self.write(visit(3, price=60))[0]["status"], "early")
        missing, later = self.write(visit(4))
        self.assertEqual((missing["status"], missing["post"], later["status"]), ("missing", None, "early"))
        final = visit(5, daily=[dict(date=day(3), price=35)])
        result = self.write(final)[0]
        self.assertEqual((result["id"], result["status"], result["post"]), (rows[0]["id"], "miss", 35))
        saved = self.ledger.read_bytes()
        self.assertEqual(append_history(final, self.ledger)["unchanged"], 1)
        self.assertEqual(self.ledger.read_bytes(), saved)
        old, new = self.write(visit(8, daily=[dict(date=day(3), price=50), dict(date=day(7), price=40.01)]))
        self.assertEqual(old, result)
        self.assertEqual((new["status"], new["pre"], new["post"]), ("hit", 40, 40.01))
        self.assertTrue(all(r["status"] == "early" for r in self.read(initial)))

    def test_scores_use_published_cutoff_then_wait_for_all_three_days(self):
        before = [dict(date=day(i), org=10, ad=0) for i in (-4, -3, -2)]
        rows = self.write(visit(0, daily=before, scores=-2, forecasts=[call("org"), call("ad")]))
        self.assertEqual(rows[0]["priorDays"], [day(i) for i in (-4, -3, -2)])
        partial = [dict(date=day(i), org=12, ad=0) for i in (1, 2)]
        pending = self.write(visit(4, daily=partial, scores=2))
        self.assertTrue(all(r["status"] == "missing" and r["baselineHit"] is None for r in pending))
        self.assertEqual(self.write(visit(5, scores=3))[0]["status"], "missing")
        org, ad = self.write(visit(6, daily=[dict(date=day(3), org=12, ad=1)], scores=3))
        self.assertEqual((org["pre"], org["post"], org["status"]), (30, 36, "hit"))
        self.assertEqual((ad["pre"], ad["post"], ad["actualCode"], ad["baselineHit"]), (0, 1, "up", False))

    def test_same_hours_need_same_source_when_predeclared(self):
        self.write(visit(0, forecasts=[call(sourceKey='Pacific 00-19')]))
        after = visit(4, daily=[dict(date=day(3), price=45)])
        self.assertEqual(self.read(after)[0]['status'],'missing')
        after['datasets'][0]['products'][0]['sourceKey']='Pacific 04-23'
        self.assertEqual(self.read(after)[0]['status'],'changed')
        after['datasets'][0]['products'][0]['sourceKey']='Pacific 00-19'
        self.assertEqual(self.write(after)[0]['status'],'hit')

    def test_threshold_edges_zeroes_and_absolute_floor(self):
        for args, result in [
            (("rank", 50, 55, 10), "worse"), (("rank", 50, 45, 10), "better"),
            (("rank", 74, 68, 10), "flat"), (("org", 100, 80, 20), "down"),
            (("ad", 0, 0, 20), "flat"), (("ad", 0, 1, 20, 2), "flat"),
            (("ad", 0, 2, 20, 2), "up"), (("price", 40, 39.99, 0.01), "down")
        ]:
            with self.subTest(args=args):
                self.assertEqual(score_change(*args), result)

    def test_calls_cannot_be_revised_duplicated_or_backfilled(self):
        original = visit(0, forecasts=[call()])
        frozen = self.write(original)[0]
        self.assertEqual(frozen["reason"], "原因")
        saved = self.ledger.read_bytes()
        for changed in [call(expect="down"), call(threshold=1), call(sourceKey="another")]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                append_history(visit(0, forecasts=[changed]), self.ledger)
            self.assertEqual(self.ledger.read_bytes(), saved)
        self.invalid(visit(0, forecasts=[call(), call(expect="down")]))
        self.invalid(visit(0, forecasts=[call(subject="a"), call(subject="b")]))
        self.invalid(visit(0, followups=[{"status": "hit"}]))
        self.write(visit(4))
        with self.assertRaises(ValueError):
            append_history(visit(1, forecasts=[call()]), self.ledger)

    def test_manual_edit_breaks_original_signature(self):
        self.write(visit(0, forecasts=[call()]))
        record = json.loads(self.ledger.read_text(encoding="utf-8"))
        record["verification"]["calls"][0]["pre"] = 1
        self.ledger.write_text(json.dumps(record) + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.read(visit(4))

    def test_review_lesson_recalled_and_manual_result_change_refused(self):
        source = visit(0, forecasts=[call(),call(horizon=7)])
        rows = self.write(source)
        wrong = self.write(visit(4, daily=[dict(date=day(3), price=32)]))[0]
        self.assertEqual(wrong['status'],'miss')
        self.write(visit(8, daily=[dict(date=day(7), price=42)],
                         reviewNotes={rows[0]['id']: {'why':'报价降低','next':'先比较买家价格'}}))
        saved = self.ledger.read_bytes()
        self.assertEqual(append_history(source, self.ledger)["unchanged"],1)
        recalled=json.loads(self.command('review_history','--ledger',self.ledger,'--as-of',day(9),'--asin',ASIN))[0]
        self.assertEqual(recalled['tasks'],[])
        lessons={q['horizon']:q for q in recalled['lessons']}
        self.assertEqual(lessons[3]['lastMiss']['next'],'先比较买家价格')
        self.assertEqual((lessons[3]['movedHits'],lessons[7]['movedHits']),(0,1))
        self.assertEqual(saved,self.ledger.read_bytes())
        lines=[json.loads(line) for line in saved.splitlines()]
        lines[-1]['verification']['checks'][rows[0]['id']]['status']='hit'
        self.ledger.write_text(''.join(json.dumps(line)+'\\n' for line in lines),encoding='utf-8')
        with self.assertRaises(ValueError):
            self.read(visit(9))

    def test_identity_and_blind_ledger_are_separate(self):
        us = self.write(visit(0, forecasts=[call()]))[0]
        self.assertEqual(self.write(visit(1, asin="B000000002")), [])
        self.assertEqual(self.write(visit(1, market="CA")), [])
        self.assertEqual(self.write(visit(2))[0]["id"], us["id"])
        blind = visit(0, mode="blind", forecasts=[call()])
        saved = self.ledger.read_bytes()
        with self.assertRaises(ValueError):
            append_history(blind, self.ledger)
        self.assertEqual(self.ledger.read_bytes(), saved)
        self.ledger = self.tmp / "blind_trial.jsonl"
        self.assertNotEqual(self.write(blind)[0]["id"], us["id"])
        with self.assertRaises(ValueError):
            append_history(visit(0), self.ledger)

    def test_dates_do_not_allow_early_settlement(self):
        for field, value in [("closedThrough", day(0)), ("closedThrough", day(-1).replace("-", "/")),
                             ("baselineThrough", day(1))]:
            data = visit(0, forecasts=[call()])
            data["datasets"][0][field] = value
            self.invalid(data)

    def test_event_excludes_action_day_and_has_no_baseline_score(self):
        before = [dict(date=day(i), rank=50) for i in (-3, -2, -1)]
        after = [dict(date=day(i), rank=x) for i, x in enumerate((1, 44, 45, 90))]
        event = call("rank", "better", kind="event", eventOn=day(0))
        data = visit(4, forecasts=[event], daily=before + after)
        row = self.write(data)[0]
        self.assertEqual((row["kind"], row["pre"], row["post"]), ("event", 50, 45))
        self.assertEqual(row["actualDays"], [day(i) for i in (1, 2, 3)])
        self.assertIsNone(row["baselineHit"])
        self.assertEqual(len(self.write(visit(5, forecasts=[event], daily=before + after))), 1)

    def test_stock_limits_and_seller_change_are_not_directional_results(self):
        spec = call("stockQty", "down")
        for limit, capped in [(8, True), (None, False)]:
            self.invalid(visit(0, stockQty=8, stockLimit=limit, seller="a",
                               isLimitCapped=capped, forecasts=[spec]))
        self.write(visit(0, stockQty=8, stockLimit=10, seller="a", isLimitCapped=False, forecasts=[spec]))
        line = dict(date=day(3), stockQty=5, stockLimit=5, isLimitCapped=True, seller="a")
        self.assertEqual(self.read(visit(4, daily=[line]))[0]["status"], "missing")
        line.update(stockLimit=10, isLimitCapped=False, seller="b")
        self.assertEqual(self.read(visit(4, daily=[line]))[0]["status"], "changed")
        line.update(seller="a")
        self.assertEqual(self.write(visit(4, daily=[line]))[0]["status"], "hit")

    def test_keyword_counts_match_term_and_hours_without_daily_scores(self):
        def terms(i, count, hours=20):
            return dict(date=day(i), sampleHours=hours, termReadings={
                "other": {"spCount": 0}, "test  term": {"spCount": count}})
        spec = call("spCount", subject="Test Term", sampleHours=20)
        before = [terms(i, 5) for i in (-2, -1, 0)]
        self.invalid(visit(0, daily=before, forecasts=[spec]))
        for bad in [terms(0, 5, 10), terms(0, 21), terms(0, 3.5)]:
            self.invalid(visit(0, hourly=True, daily=before[:-1] + [bad], forecasts=[spec]))
        self.write(visit(0, hourly=True, daily=before, forecasts=[spec]))
        after = [terms(i, 6) for i in (1, 2)]
        pending = self.read(visit(4, hourly=True, daily=after + [terms(3, 6, 10)]))
        self.assertEqual(pending[0]["status"], "missing")
        row = self.write(visit(4, hourly=True, daily=after + [terms(3, 6)]))[0]
        self.assertEqual((row["pre"], row["post"], row["status"]), (15, 18, "hit"))

    def test_sampling_period_rejected_for_unrelated_metric_before_commit(self):
        data = visit(0, forecasts=[call(sampleHours=20)])
        self.invalid(data)
        with self.assertRaises(ValueError):
            append_history(data, self.ledger)
        self.assertFalse(self.ledger.exists())

    def test_keyword_followup_also_requires_hourly_source(self):
        def terms(i, rank):
            return dict(date=day(i), termReadings={"example": {"orRank": rank}})
        self.write(visit(0, hourly=True, daily=[terms(i, 20) for i in (-2, -1, 0)],
                         forecasts=[call("orRank", "better", subject="example")]))
        actual = [terms(i, 18) for i in (1, 2, 3)]
        self.invalid(visit(4, daily=actual))
        row = self.write(visit(4, hourly=True, daily=actual))[0]
        self.assertEqual((row["status"], row["post"]), ("hit", 18))

    def test_day_cannot_repeat_keyword_under_different_spacing_or_case(self):
        terms = {"test term": {"spRank": 2}, " TEST  TERM ": {"spRank": 19}}
        self.invalid(visit(4, hourly=True, daily=[dict(date=day(3), termReadings=terms)]))

    def test_buybox_gap_needs_live_offer_and_seller_evidence(self):
        self.invalid(visit(0, daily=[dict(date=day(0), boxGap=True, sellers=1, fba=40)]))
        prior = [dict(date=day(i), buybox=40) for i in (-2, -1, 0)]
        self.write(visit(0, forecasts=[call("boxGap", "yes")], daily=prior))
        post = [dict(date=day(i), buybox=40) for i in (1, 3)]
        gap = dict(date=day(2), buybox=None, fba=40, sellers=0)
        self.assertEqual(self.read(visit(4, daily=post + [gap]))[0]["status"], "missing")
        gap.update(sellers=1)
        row = self.write(visit(4, daily=post + [gap]))[0]
        self.assertEqual((row["baseline"], row["actualCode"], row["status"]), ("no", "yes", "hit"))

    def test_cli_render_requires_matching_commit_and_query_is_read_only(self):
        source, out = self.tmp / "input.json", self.tmp / "out.html"
        pics = self.tmp / "pics"
        pics.mkdir()
        (pics / (ASIN + ".png")).write_bytes(base64.b64decode(PIXEL))
        source.write_text(json.dumps(visit(0, forecasts=[call()])), encoding="utf-8")
        args = ("--input", source)
        render = ("render_workbench", *args, "--pics-dir", pics, "--output", out, "--ledger", self.ledger)
        self.command("validate_snapshot", *args, "--pics-dir", pics, "--strict")
        self.ledger.touch()
        self.command(*render, ok=False)
        self.command("append_history", *args, "--ledger", self.ledger)
        saved = self.ledger.read_bytes()
        self.command(*render)
        page = out.read_text(encoding="utf-8")
        payload = re.search(r'<script type="application/json" id="payload">(.*?)</script>', page, re.S)
        product = json.loads(payload[1])["datasets"][0]["products"][0]
        self.assertIn(PIXEL, product["image"])
        self.assertEqual(product["followups"][0]["status"], "early")
        todo = self.command("review_history", "--ledger", self.ledger, "--as-of", day(4), "--asin", ASIN)
        self.assertEqual(json.loads(todo)[0]["tasks"][0]["needs"], [day(3)])
        source.write_text(json.dumps(visit(0, price=90, forecasts=[call()])), encoding="utf-8")
        self.command(*render, ok=False)
        self.assertEqual(self.ledger.read_bytes(), saved)
        self.assertEqual(out.read_text(encoding="utf-8"), page)

    @unittest.skipUnless(shutil.which("node"), "Node is required for the shared offline summary")
    def test_shared_summary_excludes_events_and_unscored_results(self):
        rows = [dict(kind=kind, status=status, madeOn=day(0), horizon=3, baselineHit=False)
                for kind, status in [("event", "hit"), ("forecast", "miss"),
                                     ("forecast", "missing"), ("forecast", "changed")]]
        rows.append(dict(kind="forecast", status="early", madeOn=day(4), dueOn=day(7), horizon=3))
        js = """const fs=require('node:fs');
        eval(fs.readFileSync('assets/export.js','utf8'));
        console.log(JSON.stringify(followupSummary(JSON.parse(fs.readFileSync(0,'utf8')))));"""
        run = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, input=json.dumps(rows),
                             capture_output=True, encoding="utf-8", timeout=20, check=True)
        result = json.loads(run.stdout)
        period, = result["periods"]
        self.assertEqual((period["scored"], period["hits"], period["compared"]), (1, 0, 1))
        self.assertEqual((period["missing"], period["changed"], result["events"]), (1, 1, 1))
        self.assertEqual(result["nextDue"], day(7))


if __name__ == "__main__":
    unittest.main()
