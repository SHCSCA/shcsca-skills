"""Render the operating views with synthetic data through the shipped JS."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

HARNESS = r"""
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const dates = ['2028-12-28','2028-12-29','2028-12-30','2028-12-31','2029-01-01','2029-01-02','2029-01-03'];
const ranks = [40,23,60,35,30,34,88];
const values = [51,51,51,50,55,49,54];
const product={asin:'B000000011',brand:'Demo',actionBullets:['保持价格'],actionCode:'hold',
  daily:dates.map((date,i)=>({date,rank:ranks[i],price:values[i],buybox:[4,6].includes(i)?null:values[i],
    hasBuyBox:![4,6].includes(i)})),
  latestRank:88,effectivePrice:54,hasBuyBox:false,otherOfferPrice:54,
  rank3d:[35,34],rank7d:[29,35],
  keywords:[{keyword:'sample',latestOrRank:62,latestOrPage:2,latestOrPosition:2,
    latestSpRank:16,latestSpPage:1,latestSpPosition:16,orUpdated:'Monday 12',spUpdated:'Tuesday 13'}]};
const payload={datasets:[{asOfDate:'2029-01-03',products:[product]}]};
const context=vm.createContext({assert,URL,document:{getElementById:id=>({textContent:JSON.stringify(payload)})}});
vm.runInContext(fs.readFileSync('assets/workbench.js','utf8')+'\n'+fs.readFileSync('assets/export.js','utf8'),context);
vm.runInContext('const list=getProducts(),p=list[0];',context);
vm.runInContext(fs.readFileSync(0,'utf8'),context);
"""


@unittest.skipUnless(NODE, "Node 18+ needed for offline display tests")
class DisplayTests(unittest.TestCase):
    def check(self, script):
        run = subprocess.run([NODE, "-e", HARNESS], cwd=ROOT, input=script, capture_output=True,
                             text=True, encoding="utf-8", timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_prices_use_previous_calendar_day_and_identify_offer_changes(self):
        self.check("""
            const view=priceModule(list);
            assert.ok(view.includes("↓ $1.00"));
            assert.ok(view.includes("↓ $6.00")&&view.includes("购物车恢复"));
            assert.ok(view.includes("↑ $5.00")&&view.includes("转为其他报价"));
            assert.ok(overview(list).includes("↑ $5.00"));
            p.daily.splice(5,1);
            assert.ok(!overview(list).includes("↑ $5.00"));
            assert.equal(latestPriceChange(p,reportDay()).value,null);
        """)

    def test_live_bsr_median_dates_and_keyword_positions_are_distinct(self):
        self.check("""
            const view=rankModule(list);
            assert.ok(view.includes("#88")&&!view.includes("P2-"));
            assert.ok(view.includes("3 天中位排名")&&view.includes("35 → 34"));
            assert.ok(view.includes("7 天中位排名")&&view.includes("29 → 35"));
            assert.ok(view.includes("12/29–12/31 对 01/01–01/03"));
            assert.equal(recentRanks(p,reportDay()).map(d=>d.rank).join(','),'40,23,60,35,30,34,88');
            for(const text of [overview(list),keywordModule(list)]){
              assert.ok(text.includes("P2-2")&&text.includes("P1-16"));
              assert.ok(text.includes("Monday 12")&&text.includes("Tuesday 13"));
            }
            delete p.keywords[0].latestOrPage;
            assert.equal(termPosition(p.keywords[0],'latestOr'),'第 62 名');
            assert.equal(MODULES.find(m=>m[0]==='followup')[1],'历史判断');
        """)
