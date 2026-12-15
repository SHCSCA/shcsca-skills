"""No network or credentials. All imported files and databases here are synthetic."""

from pathlib import Path
from datetime import datetime, date
from tempfile import TemporaryDirectory
import unittest, sys, subprocess, json, shutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analytics as cli
import wx_tables as wx
from insights import export, markdown


class Reports(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.db = cli.database(self.dir / "real.db")
        self.addCleanup(self.db.close)

    def put(self, file, s, enc="utf-8-sig"):
        p = self.dir / file
        p.write_text(s, enc)
        return p

    def raw(self, s, n="稿件.csv", dt=None):
        return cli.ingest(self.db, self.put(n, s), asof=dt)

    def sample(self, role, issue, title, col=wx.COLUMNS[1]):
        dest = self.dir / issue / role
        dest.mkdir(exist_ok=True, parents=True)
        payload = {
            "issue_id": issue,
            "article_id": issue + role,
            "batch_role": role,
            "title": title,
            "column": col,
            "word_count_cn": 3066,
        }
        (dest / "article-input.json").write_text(json.dumps(payload), "utf8")
        return dest.parent

    def command(self, *args, check=True):
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(ROOT / "scripts/analytics.py"),
                "--db",
                *map(str, args),
            ],
            capture_output=True,
            encoding="utf8",
        )
        if check:
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        return p

    def test_collection_names_across_modules(self):
        import runpy
        expected = ("AI 前沿解读", "AI 深度实测", "AI 工具与教程", "AI 商业探索", "AI 电商实战")
        self.assertEqual(wx.COLUMNS, expected)
        self.assertEqual(wx.get_column("AI 商业洞察"), "AI 商业探索")
        self.assertEqual(wx.get_column("AI 商业探索"), "AI 商业探索")
        for name in expected:
            self.assertEqual(wx.get_column(name), name)
        content = ROOT.parent / "cyber-motuo-content-pipeline" / "child_skills/wechat-layout"
        self.assertEqual(runpy.run_path(str(content / "scripts/format_rules.py"))["COLUMNS"], expected)
        contract = json.loads((content / "references/asset-manifest.schema.json").read_text("utf8"))
        self.assertEqual(set(contract["properties"]["column"]["enum"]), set(expected))
        operator = ROOT.parent / "cyber-motuo-wechat-operator/scripts/issue.py"
        self.assertEqual(runpy.run_path(str(operator))["COLUMNS"], expected)

    def test_historical_column_normalizes_in_reports(self):
        self.raw("内容标题,发表时间,统计日期,专栏,版位,总阅读人数\n样例,2026-12-01,2026-12-02,AI 商业洞察,头条,83\n")
        self.assertEqual(export(self.db)["articles"][0]["column"], "AI 商业探索")

    def test_xlsx_multisheet(self):
        from openpyxl import Workbook
        from openpyxl.utils.datetime import to_excel

        wb = Workbook()
        a = wb.active
        a.title = "已通知内容"
        a.append(["微信导出", "仅作测试"])
        a.append(
            [
                "内容标题",
                "发表时间",
                "阅读人数",
                "阅读次数",
                "总分享人数",
                "阅读完成率",
                "阅读送达率",
                "平均阅读时长(分钟)",
                "阅读后关注人数",
                "统计日期",
            ]
        )
        a.append(
            [
                "测验",
                datetime(2026, 12, 2, 20, 14),
                123,
                222,
                3,
                0.6435,
                0.31,
                1.25,
                0,
                to_excel(date(2026, 12, 4)),
            ]
        )
        a["F3"].number_format = "0.0%"
        b = wb.create_sheet("增长")
        b.append(["日期", "新关注人数", "取消关注人数", "累计关注人数"])
        b.append([date(2026, 12, 2), 2, 5, 130])
        c = wb.create_sheet("忽略")
        c.append(["日期", "私人数据", "流水"])
        path = self.dir / "明细.xlsx"
        wb.save(path)
        wb.close()
        self.assertEqual(cli.ingest(self.db, path)["rows"], 2)
        d = export(self.db)
        v = d["articles"][0]
        self.assertEqual(v["published_at"], "2026-12-02T20:14:00")
        self.assertEqual(v["stat_date"], "2026-12-04")
        self.assertEqual((v["reads"], v["views"], v["follows"], v["age_days"]), (123, 222, 0, 2))
        self.assertIsNone(v["open_rate"])
        self.assertEqual(v["delivery_read_rate"], 0.31)
        self.assertEqual(v["completion_rate"], 0.6435)
        self.assertEqual(v["average_seconds"], 75)
        self.assertEqual(d["daily"][0]["net_followers"], -3)

    def test_gb_repeat_and_history(self):
        first = '说明\n发表日期,文章标题,总阅读人数,总阅读次数,分享人数,平均阅读时长,统计日期\n2026/12/01,甲,"1,000",1234,0,01:51,2026/12/02'
        src = self.put("文章数据.csv", first, "gb18030")
        cli.ingest(self.db, src)
        other = self.dir / "其他.csv"
        shutil.copy2(src, other)
        self.assertEqual(cli.ingest(self.db, other)["status"], "duplicate")
        d = export(self.db)["articles"][0]
        self.assertEqual(d["reads"], 1000)
        self.assertEqual(d["average_seconds"], 111)
        self.assertEqual(d["shares"], 0)
        self.assertIsNone(d["favorites"])
        self.raw("标题,发表时间,统计日期,阅读人数\n甲,2026-12-1,2026-12-3,1400")
        a = export(self.db)["articles"]
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]["reads"], 1400)
        self.assertEqual(a[0]["snapshot_count"], 2)
        p = self.dir / "h.json"
        self.command(self.dir / "real.db", "history", "--out", p)
        self.assertEqual(len(json.loads(p.read_text("utf8"))["records"]), 2)

    def test_daily_without_article_totals(self):
        self.raw("时间,阅读人数,分享次数\n2026年12月01日,302,88\n2026-12-02,0,0")
        self.raw("时间,新增关注,取消关注\n2026-12-01,5,9", "关注.csv")
        self.raw("标题,发表日期,阅读人数,阅读后关注人数\n甲,2026-12-01,200,3", "文章.csv")
        d = export(self.db)
        self.assertEqual(d["daily"][0]["reads"], 302)
        self.assertEqual(d["daily"][0]["net_followers"], -4)
        self.assertEqual(d["articles"][0]["follows"], 3)
        self.assertIsNone(d["articles"][0]["stat_date"])
        self.assertEqual(d["groups"], [])

    def test_columns_and_join(self):
        p = self.sample("support_1", "一期", "测验", None)
        (p / "column-map.json").write_text('{"一期support_1":"AI 深度实测"}', "utf8")
        self.assertEqual(cli.add_catalog(self.db, p)["changed"], 1)
        self.assertEqual(cli.add_catalog(self.db, p)["changed"], 0)
        self.assertEqual(export(self.db)["articles"], [])
        self.raw("标题,发表日期,阅读次数,完成率\n测验,2026-12-03,123,34%")
        a = export(self.db)["articles"][0]
        self.assertEqual(a["column"], wx.COLUMNS[1])
        self.assertEqual(a["role"], "support_1")
        self.assertEqual(a["match"], "title_only")
        self.assertIsNone(a["reads"])
        cli.add_catalog(self.db, self.sample("lead", "二期", "测验"))
        b = export(self.db)["articles"][0]
        self.assertEqual(b["match"], "ambiguous")
        self.assertIsNone(b["article_id"])
        self.assertIsNone(b["role"])

    def test_cannot_assign_multiple_same_title_different_days(self):
        cli.add_catalog(self.db, self.sample("lead", "期号", "标题A"))
        self.raw("标题,发表时间,阅读人数\n标题A,2026-12-1,500\n标题A,2026-12-2,300")
        a = export(self.db)["articles"]
        self.assertEqual(len(a), 2)
        self.assertTrue(all(v["match"] == "ambiguous" for v in a))

    def test_conflict_without_identifier(self):
        self.raw("标题,发表时间,阅读人数\n冲突,2026-12-1,500\n冲突,2026-12-1,300")
        d = export(self.db)
        self.assertEqual(d["articles"], [])
        self.assertTrue(any("冲突" in w for w in d["warnings"]))

    def test_msgid_position_and_url(self):
        self.raw(
            "标题,发表日期,阅读人数,msgid,链接\n新题,2026-12-14,11,123_3,https://mp.weixin.qq.com/s/abC?token=private\n同题,2026-12-14,45,123_1,https://example.invalid/"
        )
        d = export(self.db)
        a, b = d["articles"]
        self.assertEqual(a["role"], "support_2")
        self.assertEqual(b["role"], "lead")
        self.assertEqual(a["url"], "https://mp.weixin.qq.com/s/abC")
        self.assertNotIn("private", json.dumps(d))
        self.assertIsNone(b["url"])

    def test_separate_sources(self):
        self.raw(
            "日期,阅读来源,总阅读人数\n2026-12-04,全部,300\n2026-12-04,推荐,30\n2026-12-04,搜一搜,10"
        )
        day = export(self.db)["daily"][0]
        self.assertEqual(day["reads"], 300)

    def test_tsv_multilevel(self):
        text = "日期\t图文页阅读\t\t分享\t\n\t人数\t次数\t人数\t次数\n2026-12-03\t49\t69\t3\t5"
        p = self.put("微信导出.xls", text, "utf-16")
        cli.ingest(self.db, p)
        d = export(self.db)["daily"][0]
        self.assertEqual([d[k] for k in ["reads", "views", "shares", "share_count"]], [49, 69, 3, 5])

    def test_html_xls(self):
        v = "<table><tr><td>统计日期</td><td>新增关注人数</td></tr><tr><td>2026年12月2日</td><td>12</td></tr></table>"
        self.raw(v, "公众号.xls")
        self.assertEqual(export(self.db)["daily"][0]["new_followers"], 12)

    def test_partial_invalid_or_unsafe_rows(self):
        self.raw(
            "标题,发表日期,阅读人数,收藏人数,平均阅读时长,完读率\nA,2026-12-04,10,—,3,4.2%\nB,12-1,1,2,3,4\nC,2026-12-14,=2+2,0,1,120%"
        )
        d = export(self.db)
        self.assertEqual(len(d["articles"]), 2)
        a = next(x for x in d["articles"] if x["title"] == "A")
        c = next(x for x in d["articles"] if x["title"] == "C")
        self.assertAlmostEqual(a["completion_rate"], 0.042)
        self.assertIsNone(a["average_seconds"])
        self.assertIsNone(a["favorites"])
        self.assertIsNone(c["reads"])
        self.assertIsNone(c["completion_rate"])
        self.assertGreaterEqual(len(d["warnings"]), 3)

    def test_not_report(self):
        with self.assertRaises(wx.DataError):
            self.raw("客户,价格,日期\n甲,875,2026-12-10")
        self.assertFalse(export(self.db)["articles"])

    def test_mock_isolation_and_cli(self):
        path = self.dir / "demo.db"
        o = self.dir / "view.json"
        self.command(path, "demo")
        self.command(path, "export", "--out", o)
        d = json.loads(o.read_text("utf8"))
        self.assertEqual((d["mode"], len(d["articles"]), len(d["daily"])), ("demo", 84, 28))
        self.assertEqual(d["daily"][-1]["date"], "2026-12-14")
        self.assertEqual(self.command(path, "demo", check=False).returncode, 2)
        self.assertEqual(self.command(path, "scan", self.dir, check=False).returncode, 2)
        self.assertEqual(self.command(self.dir / "real.db", "demo", check=False).returncode, 2)
        self.command(path, "feedback", "--out", o)
        self.assertEqual(json.loads(o.read_text("utf8"))["mode"], "demo")
        self.command(
            path, "report", "--period", "month", "--end", "2026-12-14", "--out", self.dir / "out.md"
        )
        self.assertIn("虚构演示", (self.dir / "out.md").read_text("utf8"))

    def test_scan_restricted(self):
        p = self.dir / "test.db"
        t = "内容标题,发表时间,总阅读人数,总分享人数\n测试,2026-12-12,120,0"
        self.put("已通知内容.csv", t)
        self.put("私人文件.csv", t.replace("测试", "私人"))
        self.put("~$内容分析.csv", t.replace("测试", "临时"))
        self.put("公众号客服.csv", "标题,姓名,流水\n甲,乙,100")
        self.command(p, "scan", self.dir, "--as-of", "2026-12-14")
        self.command(p, "scan", self.dir, "--as-of", "2026-12-14")
        out = self.dir / "result.json"
        self.command(p, "export", "--out", out)
        d = json.loads(out.read_text("utf8"))
        self.assertEqual(len(d["imports"]), 1)
        self.assertEqual(d["articles"][0]["age_days"], 2)
        self.assertNotIn("私人", out.read_text("utf8"))

    def test_avoid_unrelated_and_generic_downloads(self):
        for name in ["小红书文章数据.csv", "收款数据明细.csv", "阅读数据.csv", "抖音已发表内容.csv"]:
            t = "日期,阅读人数,分享人数\n2026-12-10,123,45"
            with self.assertRaises(wx.DataError):
                cli.ingest(self.db, self.put(name, t), scan=True)
        self.assertEqual(export(self.db)["daily"], [])
        p = self.put("用户增长.csv", "日期,新关注人数,取消关注人数,累计关注人数\n2026-12-10,10,1,201")
        self.assertEqual(cli.ingest(self.db, p, scan=True)["rows"], 1)

    def test_metrics_split_over_two_files(self):
        self.raw("日期,新关注人数\n2026-12-03,8", "一.csv")
        self.raw("日期,取消关注人数\n2026-12-03,10", "二.csv")
        self.assertEqual(export(self.db)["daily"][0]["net_followers"], -2)

    def test_unidentified_article_details_are_never_account_days(self):
        sheet_data = [
            ["统计日期", "阅读人数", "分享人数", "收藏人数", "阅读后关注人数", "送达人数", "阅读送达率"],
            ["2026-12-14", 24, 6, 3, 2, 480, "5%"],
        ]
        for filename, sheet, preface in [
            ("公众号单篇文章详情.csv", "单篇趋势", []),
            ("微信数据.csv", "文章详情", []),
            ("公众号报表.xlsx", "Sheet1", [["图文数据详情"]]),
            ("账号.csv", "表1", [["文章标题：测试稿"]]),
        ]:
            for auto in (True, False):
                rows, warnings, accepted = wx.parse_table(sheet, preface + sheet_data, None, auto, filename)
                self.assertFalse(rows or accepted)
                self.assertIn("隔离", warnings[0])
        self.raw("日期,阅读人数,分享人数\n2026-12-14,300,91")
        bad=self.put("公众号单篇文章详情.csv","统计日期,阅读人数,分享人数\n2026-12-14,24,6")
        with self.assertRaises(wx.QuarantineError):
            cli.ingest(self.db,bad)
        self.assertEqual(export(self.db)["daily"][0]["reads"],300)

    def test_mixed_workbook_keeps_only_identifiable_totals(self):
        from openpyxl import Workbook
        wb=Workbook()
        wb.active.title="公众号趋势"
        detail=wb.create_sheet("单篇趋势")
        for ws,reads in ((wb.active,240), (detail,24)):
            ws.append(["统计日期","阅读人数","分享人数"])
            ws.append(["2026-12-14",reads,6])
        p=self.dir/"公众号数据.xlsx";wb.save(p);wb.close()
        stats=cli.ingest(self.db,p,scan=True)
        self.assertEqual(stats["rows"],1)
        self.assertIn("隔离",stats["warnings"][0])
        self.assertEqual(export(self.db)["daily"][0]["reads"],240)

    def test_catalog_rejects_test_markers_and_test_records_atomically(self):
        for marker in ("TEST_ONLY","TEST_ONLY.txt","test_only"):
            root=self.sample("lead",marker+"样本","测试")
            self.sample("support_1",marker+"样本","同批测试")
            if marker=="test_only":
                inp=root/"support_1"/"article-input.json"
                a=cli.read_json(inp)
                a["test_only"]=True
                inp.write_text(json.dumps(a),"utf8")
            else:
                (root/marker).touch()
            with self.assertRaisesRegex(wx.DataError,"TEST_ONLY"):
                cli.add_catalog(self.db,root)
        self.assertEqual(export(self.db)["catalog"],[])
        self.assertEqual(self.db.execute("select count(*) from catalog_history").fetchone()[0],0)

    def test_guard_demo(self):
        with self.assertRaises(wx.DataError):
            self.raw(wx.DEMO_MARK + "\n日期,阅读人数\n2026-12-01,20")

    def test_matching_updates_keep_revisions(self):
        self.raw("标题,发表日期,阅读人数\n新标题,2026-12-01,100")
        cli.add_catalog(self.db, self.sample("lead", "一期", "旧标题"))
        cli.add_catalog(self.db, self.sample("lead", "一期", "新标题"))
        self.assertEqual(len(export(self.db)["catalog"]), 1)
        self.assertEqual(self.db.execute("select count(*) from catalog_history").fetchone()[0], 2)

    def test_period_and_samples(self):
        self.raw(
            "标题,发表日期,统计日期,阅读人数,阅读完成率,专栏,位置\n"
            + "\n".join(
                f"文{i},2026-12-0{i},2026-12-0{i + 1},{100 + i},{90 - i}%,AI 深度实测,头条"
                for i in range(1, 7)
            )
        )
        d = export(self.db)
        self.assertEqual(len(d["groups"]), 1)
        self.assertEqual(d["groups"][0]["n"], 6)
        self.assertIn("中位数", d["feedback"][0])
        self.assertIn("窗口内发表 1 篇", markdown(d, "day", "2026-12-06"))
        self.assertNotIn("文3", markdown(d, "day", "2026-12-06"))


if __name__ == "__main__":
    unittest.main()
