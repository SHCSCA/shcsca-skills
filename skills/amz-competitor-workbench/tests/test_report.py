"""Black box tests for the actual portable report (only synthetic business data)."""
import base64
import copy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_validation import SCRIPTS, make_snapshot
from validate_snapshot import validated_snapshot

PIXEL = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
         "+A8AAQUBAScY42YAAAAASUVORK5CYII=")


def parse_html(src):
    s = src.read_text(encoding="utf-8")
    data = re.search(r'<script type="application/json" id="payload">(.*?)</script>', s, re.S)
    return s, json.loads(data[1])


class EndToEnd(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.input = self.root / "input.json"
        self.pics = self.root / "pics"
        self.pics.mkdir()
        self.out = self.root / "输出.html"
        self.ledger = self.root / "history.jsonl"
        self.raw = make_snapshot()
        self.ds = self.raw["datasets"][0]
        self.p = self.ds["products"][0]
        self.p.update(isAnchor=True, actionCode="anchor")
        self.pic = self.pics / (self.p["asin"] + ".png")
        self.pic.write_bytes(base64.b64decode(PIXEL))
        self.render = ("render_workbench", "--output", str(self.out))
        self.history = ("append_history", "--ledger", str(self.ledger))

    def command(self, cli, *args, ok=True):
        self.input.write_text(json.dumps(self.raw, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run([sys.executable, "-B", str(SCRIPTS / (cli + ".py")),
                                 "--input", str(self.input), *args],
                                 env=dict(os.environ, PYTHONUTF8="1"),
                                 capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ok, result.returncode == 0, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout + result.stderr

    def test_live_reading_propagates_to_report_and_ledger_not_original(self):
        self.p.update(conditionalPrice=20.5, promotionCondition="旧优惠", primeNow=20.5)
        self.p["liveObservation"] = dict(
            source="商品页与库存监控", capturedAt="2027-01-02T09:56:00+08:00",
            asin=self.p["asin"], latestRank=2, effectivePrice=38.5, hasBuyBox=False, buyboxNow=None,
            highPrice=False, stockQty=12, stockLimit=12, isLimitCapped=True)
        self.p["hourlyBuyBox"]=[dict(capturedAt="2027-01-02T09:56:00+08:00",
                                       price=38.5, buybox=None, hasBB=False, source="商品页")]
        self.command("validate_snapshot", "--pics-dir", str(self.pics), "--strict")
        self.command(*self.history)
        self.command(*self.render, "--pics-dir", str(self.pics))
        html, data = parse_html(self.out)
        p = data["datasets"][0]["products"][0]
        ledger = json.loads(self.ledger.read_text(encoding="utf-8"))
        self.assertEqual(p["latestRank"], p["daily"][-1]["rank"])
        self.assertEqual((ledger["latestRank"], ledger["effectivePrice"]), (2, 38.5))
        self.assertEqual(p["rank3d"], [None, 8])
        self.assertIsNone(p["daily"][-1]["buybox"])
        self.assertEqual(p["daily"][-1]["stockQty"], 12)
        self.assertEqual(p["daily"][-1]["price"], 38.5)
        self.assertFalse(p["highPrice"])
        self.assertNotIn("旧优惠", html)
        self.assertEqual(json.loads(self.input.read_text(encoding="utf-8")), self.raw)
        self.assertIn(PIXEL, html)

    def test_reject_older_or_incomplete_live_updates(self):
        for sample in [
            dict(latestRank=1, capturedAt="2027-01-02T09:30+08:00"),
            dict(stockQty=3), dict(buyboxNow=40), dict(asin="Z123456789", latestRank=1),
        ]:
            self.p['liveObservation'] = dict(source='sample', capturedAt='2027-01-02T09:59+08:00')
            self.p['liveObservation'].update(sample)
            self.assertTrue(validated_snapshot(self.raw)[1])

    def test_identity_and_discount_checks(self):
        for change in [
            {"link": "https://www.amazon.com/dp/Z111111111"},
            {"keywords": [{"keyword":"other", "asin":"Z111111111"}]},
            {"keywords": [{"keyword":"other","curr7Org":20,"curr7Ad":1,"total7":3}]},
            {"conditionalPrice": 1.99},
            {"actionBullets": ["1. "]},
            {"otherOfferCheckedAt":"2090-01-10T09:00Z"},
            {"hourlyBuyBox":[{"source":"Listing","capturedAt":"2027-01-01T08:00Z",
                              "price":9.99,"asin":"Z111111111"}]},
        ]:
            case = copy.deepcopy(self.raw)
            case["datasets"][0]["products"][0].update(change)
            self.assertTrue(validated_snapshot(case)[1], str(change))

    def test_image_failure_and_unchanged_previous_output(self):
        self.command(*self.render)
        old = self.out.read_bytes()
        self.pic.write_bytes(b"broken")
        self.command("validate_snapshot", "--pics-dir", str(self.pics), ok=False)
        self.command(*self.render, ok=False)
        self.assertEqual(old, self.out.read_bytes())
        self.pic.unlink()
        self.pics.rmdir()
        self.p["image"] = "data:image/png;base64,YWJj"
        self.command("validate_snapshot", ok=False)
        self.p["image"] = "data:image/png;base64," + PIXEL
        self.command("validate_snapshot", "--strict")
        self.command(*self.render)

    def test_daily_only_clock_optional_and_unpublished_guard(self):
        self.ds["freshness"].pop(1)
        self.p.update(keywords=[dict(keyword="new item", prev7Ad=2, curr7Ad=5)])
        self.command("validate_snapshot", "--strict")
        self.p["daily"][-1]["org"] = 0
        for cmd in [("validate_snapshot",), self.history, self.render]:
            self.command(*cmd, ok=False)
        self.assertFalse(self.ledger.exists() or self.out.exists())

    def test_late_generation_and_unknown_price_do_not_invent_status(self):
        self.ds['asOfDate'] = '2027-01-02'
        self.raw['generatedAt'] = '2027-01-03T12:55+08:00'
        stamp = '2027-01-02T19:45-08:00'
        self.ds['freshness'][0]['time']=stamp
        self.p.update(liveCheckedAt=stamp, effectivePrice=None, buyboxNow=None,
                      hasBuyBox=None, priceSummary='页面没有展示价格和购买状态。')
        self.p['daily'][-1].update(time=stamp, buybox=None, price=None)
        self.command(*self.history)
        row = json.loads(self.ledger.read_text(encoding='utf-8'))
        self.assertEqual(row['date'], '2027-01-02')
        self.assertIsNone(row['hasBuyBox'])
        self.p['otherOfferCheckedAt']='2027-01-04T11:00+08:00'
        self.command("validate_snapshot", ok=False)

    @unittest.skipUnless(shutil.which("node"), "Node 18+ required for UI contract")
    def test_ui_varied_batch_no_special_cases(self):
        self.ds.update(name='不同商品 <&>', categoryName=None, currency="EUR")
        self.p.update(actionBullets=["1.5 倍价差要复查", "核对配送和退货。"],
                      title='</script><script>throw 1</script>', brand="自有 & 样例")
        other = copy.deepcopy(self.p)
        other.update(asin="Z123456789", actionCode="hold", isAnchor=False,
                     conditionalPrice=22, promotionCondition='限四件套',
                     brand="Locker", stockQty=None, stockLimit=None, hasBuyBox=False,
                     otherOfferSeller="Store A", otherOfferFulfilledBy="FBA-test", buyboxNow=None,
                     hourlyBuyBox=[dict(source="Store A", label="01/02 09:45", price=29, hasBB=False)])
        other['daily'][-1]['buybox']=None
        other['hourlyAdCompare']=dict(keyword='other', previousDate='2026-12-31',
                                       currentDate='2027-01-01', sampleHours=12,
                                       previousCount=5, currentCount=2, timeZone='UTC')
        self.p['hourlyBuyBox']=[dict(source="Store B", label="01/02 09:30", price=29, hasBB=True)]
        self.ds['products'].insert(0, other)
        (self.pics/(other['asin']+'.png')).write_bytes(self.pic.read_bytes())
        another=copy.deepcopy(self.ds)
        another.update(id="next",marketplace="GB",currency="GBP",products=[copy.deepcopy(other)],anchorAsin=None)
        self.raw['datasets'].append(another)
        self.command(*self.render, "--title", "样例 <&>")
        html, _ = parse_html(self.out)
        self.assertIn('<title>样例 &lt;&amp;&gt;</title>',html)
        self.assertNotIn('</script><script>throw',html)
        self.assertNotRegex(html, r'(?i)(?:src|href)="https?://')
        subprocess.run(['node', str(Path(__file__).with_name('verify_ui.cjs')), str(self.out)],check=True)


    def test_scripts_have_no_frozen_business_examples(self):
        # A business-specific number in a UI literal can reintroduce stale advice.
        roots = [SCRIPTS, SCRIPTS.parent / "assets"]
        for root in roots:
            for file in root.iterdir():
                if file.suffix not in (".html", ".js", ".py", ".css"):
                    continue
                src = file.read_text(encoding="utf-8")
                self.assertNotRegex(src, r"(?i)\bB0[A-Z0-9]{8}\b|\b20\d\d[-/]\d{2}[-/]\d{2}\b|\$[0-9]+\.[0-9]{2}\b",
                                    file.name)

if __name__ == "__main__":
    unittest.main()
