"""Exercise the actual offline exporter. Only Python stdlib and Node 18+ are needed."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from xml.etree import ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
PIXEL = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
         "AAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")

# Emulate the download endpoint only. Keep the real data mapping, XML, CRC and ZIP.
HARNESS = """
const fs = require('node:fs');
const ds = JSON.parse(fs.readFileSync(0, 'utf8'));
const getDataset = () => ds;
const getProducts = () => ds.products;
const getFilteredProducts = () => ds.products.slice(0, 1);
const getMemo = p => p.memo ?? p.defaultMemo;
const getAdviceBullets = p => p.actionBullets || [];
const showToast = () => {};
let blob, filename;
const URL = {createObjectURL(b){blob=b;return 'blob:local'}, revokeObjectURL(){}};
const document = {body:{appendChild(){}}, createElement(){
  return {click(){filename=this.download},remove(){}};
}};
const setTimeout = fn => fn();
eval(fs.readFileSync('assets/export.js', 'utf8'));
exportToXlsx().then(async () => {
  process.stderr.write(filename);
  process.stdout.write(Buffer.from(await blob.arrayBuffer()));
}).catch(e => {console.error(e);process.exitCode=1;});
"""


def value(cell):
    if cell.get("t") == "inlineStr":
        return cell.findtext(f"{MAIN}is/{MAIN}t")
    return cell.findtext(MAIN + "v")


@unittest.skipUnless(NODE, "Node 18+ is required to test the browser JS")
class ExportTests(unittest.TestCase):
    def workbook(self, products, **options):
        data = {"id": "浴室/样例", "name": 'A&B <商品>', "asOfDate": "2027-02-03",
                "marketplace": "CA", "currency": "CAD", "products": products,
                "freshness": [{"source": "当天来源", "label": "价格", "time": "2027-02-03 13:40"}]}
        data.update(options)
        result = subprocess.run([NODE, "-e", HARNESS], cwd=ROOT, capture_output=True,
                                input=json.dumps(data).encode(), timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        self.assertEqual(result.stderr.decode(), "亚马逊竞品作战台_浴室_样例_20270203.xlsx")
        with zipfile.ZipFile(io.BytesIO(result.stdout)) as archive:
            self.assertIsNone(archive.testzip())
            parts = {n: ET.fromstring(archive.read(n)) for n in archive.namelist()
                     if n.endswith((".xml", ".rels"))}
            self.assertFalse(any(e.find(f".//{MAIN}f") is not None for e in parts.values()))
            self.assertEqual(sum(n.startswith("xl/media/") for n in archive.namelist()),
                             sum("image" in p for p in products))
            meta = parts["xl/workbook.xml"].find(MAIN + "sheets")
            out = {}
            for i, sheet in enumerate(meta, 1):
                xml = parts[f"xl/worksheets/sheet{i}.xml"]
                rows = [[value(c) for c in row] for row in xml.find(MAIN + "sheetData")]
                self.assertTrue(all(len(r) == len(rows[0]) for r in rows))
                out[sheet.attrib["name"]] = [dict(zip(rows[0], row)) for row in rows[1:]]
            return out

    def test_all_products_and_independent_observations(self):
        competitor = {
            "asin": "B000000002", "image": PIXEL, "brand": '铜 & 铬<黑> "新品"🛁\x02',
            "hasBuyBox": False, "highPrice": None, "stockQty": None, "ad7d": [0, 12, 999],
            "actionBullets": [f"建议 {i}" for i in range(1, 7)],
            "counterEvidence": "@保留反证", "defaultMemo": "旧备注", "memo": "=1+2",
            "effectivePrice": 32, "primeNow": 31, "buyboxNow": None, "offerNow": 35,
            "scoreThrough": "2027-02-01",
            "daily": [{"date": "2027-02-01", "org": 0, "ad": 20},
                      {"date": "2027-02-02", "org": None, "ad": None}],
            "hourlyBuyBox": [{"label": "09:00", "hasBB": True, "buybox": 32},
                             {"label": "10:00", "hasBB": False, "buybox": None}],
            "hourlyAdCompare": {"previousDate": "2027-01-31", "currentDate": "2027-02-01",
                                "previousCount": 0, "currentCount": 12, "sampleHours": 18},
            "keywords": [{"keyword": "test faucet", "orUpdated": "02-02 12:00", "spUpdated": "02-01 17:00",
                          "hourlyDate": "2027-02-01", "hourlySpCount": 0, "hourlySampleCount": 18}],
        }
        anchor = {"asin": "B000000001", "image": PIXEL, "isAnchor": True,
                  "stockQty": 30, "stockLimit": 30, "isLimitCapped": True, "highPrice": False,
                  "keywords": [{"keyword": "Test  Faucet", "latestOrRank": 15, "latestSpRank": 8}],
                  "hourlyBuyBox": [{"label": "08:00", "hasBB": True, "buybox": 23}]}
        other = {"asin": "B000000003", "hasHighPrice": True, "hasBuyBox": False}
        book = self.workbook([competitor, anchor, other])
        a, c, o = book["总览雷达"]
        self.assertNotIn("历史判断", book)
        self.assertNotIn("历史判断", a)
        self.assertEqual(a["ASIN"], anchor["asin"])
        self.assertIn("≥30", a["库存说明"])
        self.assertEqual(list(c)[-1], "运营建议")
        self.assertEqual(c["运营建议"].splitlines(), [f"{i}. 建议 {i}" for i in range(1, 7)])
        self.assertEqual(c["运营备注"], "=1+2")
        self.assertEqual(c["反向验证"], "@保留反证")
        self.assertEqual(c["品牌"], competitor["brand"][:-1])
        self.assertEqual(c["7天广告分变化"], "0→12")
        self.assertIsNone(c["库存读数"])
        self.assertIsNone(c["High Price 提示"])
        self.assertEqual(a["High Price 提示"], "未见提示")
        self.assertEqual(o["High Price 提示"], "有提示")
        self.assertEqual([r["购物车价(CAD)"] for r in book["购物车分时复盘"]], ["23", "32", None])
        self.assertEqual([r["自然分(西柚)"] for r in book["逐日明细"]], ["0", None])
        self.assertEqual([r["广告分(西柚)"] for r in book["逐日明细"]], ["20", None])
        kw = book["核心关键词"][1]
        self.assertEqual((kw["自然位采集时间"], kw["SP位采集时间"]), ("02-02 12:00", "02-01 17:00"))
        self.assertEqual((kw["本品同词自然位"], kw["本品同词SP位"]), ("15", "8"))
        self.assertEqual((kw["SP有位次数"], kw["采样次数"]), ("0", "18"))
        self.assertEqual(book["小时广告对比"][0]["前次日期"], "2027-01-31")
        self.assertEqual(book["价格与促销"][1]["会员价(CAD)"], "31")
        self.assertIn("全部 3 款", str(book["来源与口径"]))
        self.assertIn("当天来源", str(book["来源与口径"]))

    def test_followups_keep_all_rounds_but_score_latest_due_per_period(self):
        rank = {
            "id": "internal-key", "kind": "forecast", "metric": "rank", "label": "小类排名",
            "madeOn": "2027-01-31", "dueOn": "2027-02-03", "horizon": 3,
            "criterion": "中位名次前进一成", "expected": "前进", "actual": "持平", "evidence": "第 50 → 52 名",
            "reason": "=折扣仍在", "risk": "供货不稳", "status": "miss", "statusLabel": "判断错误",
            "baselineExpected": "持平", "baselineHit": True, "reviewedOn": "2027-02-03",
            "why": "折扣提前结束", "next": "明早查券", "subject": None,
        }
        older = dict(rank, madeOn="2027-01-27", dueOn="2027-01-30")
        week = dict(older, horizon=7, dueOn="2027-02-03", status="hit", statusLabel="判断正确",
                    actual="前进", baselineHit=False, evidence="第 55 → 42 名", why="折扣持续")
        future = dict(rank, madeOn="2027-02-03", dueOn="2027-02-06", status="early", statusLabel="还没到期",
                      reviewedOn=None, actual=None, baselineHit=None, evidence=None, why=None, next=None)
        keyword = dict(week, metric="org", label="自然分", subject="sample term", baselineHit=None,
                       madeOn="2027-01-31", horizon=3, evidence="0 → 7", criterion="增加", expected="增加", actual="增加")
        missing = dict(rank, metric="ad", label="广告分", status="missing", statusLabel="缺记录",
                       evidence="2 月 2 日还没发布", why=None, actual=None, baselineHit=None)
        changed = dict(missing, metric="price", label="单件价", status="changed", statusLabel="无法比较",
                       evidence="卖家已换")
        event = dict(rank, kind="event", eventOn="2027-01-31", baselineHit=None, baselineExpected=None)
        history = [older, future, week, keyword, missing, changed, event, rank]
        product = {"asin": "B000000901", "brand": "示例", "followups": history, "actionBullets": ["查券", "看库存"]}
        book = self.workbook([product, {"asin": "B000000902", "followups": []}],
                             reviewMode="blind", reviewAsOf="2027-02-03")
        first, other = book["总览雷达"]
        self.assertEqual(list(first)[-1], "运营建议")
        self.assertEqual(first["运营建议"], "1. 查券\n2. 看库存")
        self.assertIsNone(other["历史判断"])
        brief = first["历史判断"]
        self.assertIn("历史模拟", brief)
        self.assertIn("3 天（2027-01-31 判断）说对 1 / 2 项，假设不变，说对 1 / 1 项", brief)
        self.assertIn("1 项缺记录，1 项无法比较", brief)
        self.assertIn("7 天（2027-01-27 判断）说对 1 / 1 项，假设不变，说对 0 / 1 项", brief)
        self.assertIn("下次复查 2027-02-06", brief)
        self.assertIn("动作前后对比 1 项，不计分", brief)
        rows = book["历史判断"]
        self.assertEqual(len(rows), len(history))
        self.assertNotIn("internal-key", str(book))
        self.assertEqual([r["判断日"] for r in rows], sorted((i["madeOn"] for i in history), reverse=True))
        for item, row in zip(sorted(history, key=lambda i: i["madeOn"], reverse=True), rows):
            self.assertEqual(row["ASIN"], product["asin"])
            self.assertEqual(row["复盘方式"], "历史模拟")
            self.assertEqual(row["复盘截至"], "2027-02-03")
            self.assertEqual(row["复查周期"], f'{item["horizon"]} 天')
            self.assertEqual(row["假设不变时的结果"], {True: "判断正确", False: "判断错误", None: None}[item["baselineHit"]])
            for title, key in [("判断日", "madeOn"), ("应复查日", "dueOn"), ("实际复查日", "reviewedOn"),
                               ("指标", "label"), ("关键词", "subject"), ("当时的理由", "reason"), ("当时的反例", "risk"),
                               ("判断标准", "criterion"), ("预期", "expected"), ("实际", "actual"), ("判断结果", "statusLabel"),
                               ("实际情况或未比较原因", "evidence"), ("为什么对或错", "why"), ("下一步", "next"),
                               ("假设不变时的预期", "baselineExpected"), ("动作发生日", "eventOn")]:
                self.assertEqual(row[title], item.get(key), title)
        self.assertIn("不计分", next(r for r in rows if r["动作发生日"])["记录类型"])

    def test_unscored_forecasts_and_events_do_not_imply_zero_accuracy(self):
        early = {"kind": "forecast", "madeOn": "2027-02-02", "dueOn": "2027-02-05",
                 "horizon": 3, "status": "early", "statusLabel": "还没到期", "label": "单件价"}
        missing = dict(early, madeOn="2027-01-31", dueOn="2027-02-03", status="missing", statusLabel="缺记录")
        old = dict(early, madeOn="2027-01-25", dueOn="2027-01-28", status="hit", statusLabel="判断正确")
        groups = [[dict(early, horizon=7, dueOn="2027-02-09"), early],
                  [missing, old], [dict(old, kind="event", eventOn="2027-01-25")]]
        products = [{"asin": f"B{i:09d}", "followups": items} for i, items in enumerate(groups)]
        book = self.workbook(products, reviewMode="live", reviewAsOf="2027-02-03")
        a, b, c = [row["历史判断"] for row in book["总览雷达"]]
        self.assertIn("最早复查 2027-02-05", a)
        self.assertIn("1 项缺记录", b)
        self.assertIn("动作前后对比 1 项，不计分", c)
        self.assertNotIn("判对", a + b + c)
        self.assertTrue(all(r["复盘方式"] == "实际跟踪" for r in book["历史判断"]))

    def test_quote_arrows_use_same_day_context_and_actual_search_pages(self):
        row = dict(asin="B000000011", latestRank=603, liveCheckedAt="2027-02-03 11:48",
                   rank3d=[441, 547], rank7d=[311, 441], buyboxNow=None, hasBuyBox=False, effectivePrice=62.8,
                   keywords=[dict(keyword="one", latestOrRank=62, latestOrPage=2, latestOrPosition=3,
                                  latestSpRank=73, latestSpPage=4, latestSpPosition=7,
                                  curr7OrPage=3, curr7OrPosition=1, curr7OrRank=104),
                             dict(keyword="two", latestOrRank=62, latestSpRank=18)],
                   hourlyBuyBox=[dict(price=55, buybox=51.3),dict(price=54.8, buybox=52)],
                   daily=[
                       dict(date="2027-01-30",price=60,buybox=60),
                       dict(date="2027-01-31",price=52,buybox=52),
                       dict(date="2027-02-01",price=65,buybox=None,hasBuyBox=False,rank=521),
                       dict(date="2027-02-02",price=57.9,buybox=57.9,rank=547),
                       dict(date="2027-02-03",price=62.8,buybox=None,hasBuyBox=False,rank=603)])
        book = self.workbook([row])
        summary = book['总览雷达'][0]
        self.assertEqual(summary['报价较前日(CAD)'], '↑ 4.90 · 转为其他报价')
        self.assertEqual(summary['最新小类排名'], '603')
        self.assertEqual(summary['3天中位排名'], '441→547')
        self.assertEqual(summary['7天中位排名'], '311→441')
        self.assertIn('02/03  603', summary['近7天每日排名'])
        daily = book['逐日明细']
        self.assertEqual(daily[3]['报价较前日(CAD)'], '↓ 7.10 · 购物车恢复')
        self.assertIsNone(daily[2]['购物车价(CAD)'])
        self.assertIn('01/31  购物车价 52.00  ↓ 8.00', book['价格与促销'][0]['近4天报价与变化(CAD)'])
        self.assertEqual(book['购物车分时复盘'][1]['较上次采集(CAD)'], '新品 ↓ 0.20\n购物车 ↑ 0.70')
        one,two=book['核心关键词']
        self.assertEqual(one['自然页内位置'],'P2-3')
        self.assertEqual(one['SP页内位置'],'P4-7')
        self.assertEqual(one['近7天自然页内位置'],'P3-1')
        self.assertEqual(two['最新自然位'],'62')
        self.assertIsNone(two['自然页内位置'])
        self.assertIsNone(two['SP页内位置'])

    def test_price_gaps_are_not_previous_day_comparisons(self):
        book = self.workbook([dict(asin="B000000012", hasBuyBox=True, buyboxNow=61, effectivePrice=61,
            daily=[dict(date="2027-02-01",price=30,buybox=30), dict(date="2027-02-03",price=61,buybox=61)])])
        self.assertIsNone(book['总览雷达'][0]['报价较前日(CAD)'])
        self.assertIsNone(book['逐日明细'][1]['报价较前日(CAD)'])
        self.assertNotIn('↑',book['价格与促销'][0]['近4天报价与变化(CAD)'])

    def test_many_products_and_long_text(self):
        products = [{"asin": f"B{i:09d}"} for i in range(101)]
        products[-1]["actionBullets"] = ["单独一条"] * 30
        products[-1]["memo"] = "字" * 33000
        book = self.workbook(products)
        self.assertEqual(len(book["总览雷达"]), len(products))
        self.assertTrue(book["总览雷达"][-1]["运营建议"].endswith("30. 单独一条"))
        parts = [r["原文"] for r in book["长文续读"] if r["栏目"] == "运营备注"]
        self.assertEqual("".join(parts), products[-1]["memo"])

    def test_two_oversized_review_notes_for_one_item_remain_distinguishable(self):
        notes = ["甲" * 33000, "乙" * 33001]
        history = [{"kind": "forecast", "horizon": horizon, "madeOn": "2027-01-20",
                    "status": "hit", "statusLabel": "判断正确", "why": note}
                   for horizon, note in zip([3, 7], notes)]
        book = self.workbook([{"asin": "B000000901", "followups": history}],
                             reviewMode="live", reviewAsOf="2027-02-03")
        for row, note in zip(book["历史判断"], notes):
            ref = row["为什么对或错"].split(" · ")[-1]
            parts = [r["原文"] for r in book["长文续读"] if r["栏目"] == "为什么对或错 · " + ref]
            self.assertEqual("".join(parts), note)


if __name__ == "__main__":
    unittest.main()
