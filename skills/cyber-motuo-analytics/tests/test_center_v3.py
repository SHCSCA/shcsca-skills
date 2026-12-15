import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
from insights import infer, time_cohorts
from refresh_center import summary


class CenterTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.root = self.path / "center"
        self.drop = self.root / "待导入"
        self.drop.mkdir(parents=True)

    def run_refresh(self, *args, code=0):
        cmd = [sys.executable, "-B", "-X", "utf8", str(HERE / "scripts/refresh_center.py"),
               "--root", str(self.root), *map(str, args)]
        result = subprocess.run(cmd, encoding="utf-8", capture_output=True, timeout=45)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("dashboard", result.stdout)
        self.assertNotIn(str(self.root), result.stdout)
        return result

    def test_small(self):
        rec = [dict(published_at=f"2026-12-{n+1:02d}T12:38:00", reads=n, completion_rate=.45, age_days=1,
                    column="AI 深度实测", role="lead") for n in range(5)]
        self.assertEqual(time_cohorts(rec), [])
        rec += [dict(x, published_at=x["published_at"].replace("12:38", "20:15")) for x in rec]
        self.assertEqual(len(time_cohorts(rec)), 1)
        for k, v in [("match", "title_only"), ("match", "ambiguous"), ("completion_rate", None), ("role", "support_1"), ("column", None),
                     ("age_days", 5), ("published_at", "2026-12-07")]:
            self.assertEqual(time_cohorts(rec[:-1] + [dict(rec[-1], **{k: v})]), [])

    def test_eligible_sample_for_editorial_feedback(self):
        clean = dict(column="AI 深度实测", role="lead", age_days=1, match="unmatched", reads=14, completion_rate=.5)
        verified = [dict(clean, reads=i, completion_rate=i/10) for i in range(5)]
        for field, value in (("reads", None), ("completion_rate", None), ("match", "title_only"), ("match", "ambiguous")):
            suspect = dict(clean, **{field: value})
            groups, advice = infer(verified[:4] + [suspect], "live")
            self.assertEqual(groups, [])
            self.assertIn("不足 5", advice[0])
            groups, advice = infer(verified + [suspect], "live")
            self.assertEqual((groups[0]["n"], groups[0]["median_reads"]), (5, 2))
            self.assertIn("5 篇阅读人数中位数 2", advice[0])

    def test_no_dashboard_or_browser_even_for_old_command(self):
        self.assertFalse((HERE / "dashboard").exists())
        source = (HERE / "scripts/refresh_center.py").read_text("utf8")
        self.assertNotIn("webbrowser", source)
        self.assertNotIn("from build import", source)
        article = self.path / "issue" / "lead"
        article.mkdir(parents=True)
        (article / "article-input.json").write_text(json.dumps(dict(
            issue_id="draft", article_id="draft-1", title="本地稿件标题", batch_role="lead"
        )), "utf8")
        result = self.run_refresh("--open", "--issue", article.parent)
        self.assertNotIn("本地稿件标题", result.stdout)
        d = json.loads(result.stdout)
        self.assertEqual((d["catalog"], d["published"], d["days"], d["new_rows"]), (1, 0, 0, 0))
        self.assertEqual(d["data_status"], "no_data")
        self.assertIsNone(d["latest_data_date"])
        self.assertIsNone(d["latest_publish_date"])
        self.assertTrue(d["feedback"])
        self.assertEqual(list(self.root.rglob("*.html")), [])
        self.assertEqual(len(list(self.root.rglob("*.db"))), 1)
        self.assertEqual(len(list((self.root / "复盘").glob("*.md"))), 3)

    def test_demo_cannot_enter_live_center(self):
        db = self.root / "数据/运营.db"
        subprocess.run([sys.executable, "-B", "-X", "utf8", str(HERE / "scripts/analytics.py"),
                        "--db", str(db), "demo"], check=True, capture_output=True)
        result = self.run_refresh(code=2)
        self.assertIn("演示", result.stderr)
        self.assertFalse((self.root / "数据/运营快照.json").is_file())
        self.assertFalse((self.root / "数据/选题反馈.json").is_file())
        with self.assertRaises(ValueError):
            summary({"mode": "demo"}, 0)

    def test_import_twice(self):
        f = self.drop / "用户增长.csv"
        f.write_text("日期,新增关注,取消关注,累计关注人数\n2026-12-01,18,1,111\n", "utf-8-sig")
        existing = self.root / "旧文件.html"
        existing.write_bytes(b"unchanged")
        result = [json.loads(self.run_refresh().stdout) for _ in range(2)]
        self.assertEqual([row["new_rows"] for row in result], [1, 0])
        self.assertEqual(result[1]["data_status"], "daily_only")
        self.assertEqual(result[1]["latest_data_date"], "2026-12-01")
        self.assertEqual(len(list((self.root / "原始报表").rglob("*.csv"))), 1)
        self.assertEqual(list(self.root.rglob("*.html")), [existing])
        self.assertEqual(existing.read_bytes(), b"unchanged")
        data = json.loads((self.root / "数据/运营快照.json").read_text("utf8"))
        self.assertEqual(len(data["articles"]), 0)
        self.assertEqual(data["daily"][0]["net_followers"], 17)
        self.assertTrue((self.root / "复盘/月报.md").is_file())
        self.assertEqual(json.loads((self.root / "数据/选题反馈.json").read_text("utf8"))["mode"], "live")

    def test_import_and_quality_warnings_redacted(self):
        (self.drop / "甲某私人表格.csv").write_text("标题,发表时间,阅读人数\n机密主题,2026-12-01,0", "utf8")
        (self.drop / "乙某导出单篇趋势.csv").write_text("日期,分享人数\n2026-12-02,6", "utf8")
        result = self.run_refresh(code=2)
        for text in ("甲某", "乙某", "机密主题", ".csv"):
            self.assertNotIn(text, result.stdout)
        d = json.loads(result.stdout)
        self.assertEqual((d["data_status"], d["new_rows"]), ("article_only", 1))
        self.assertIsNone(d["latest_data_date"])
        self.assertEqual(d["latest_publish_date"], "2026-12-01")
        self.assertIn("统计截止日", str(d["warnings"]))
        self.assertIn("隔离", str(d["warnings"]))
        official = json.loads((self.root / "数据/选题反馈.json").read_text("utf8"))
        self.assertEqual(official["warnings"], d["warnings"])

    def test_use_only_known_dates(self):
        r = summary(dict(mode="live", articles=[dict(published_at="2026-12-01", stat_date="2026-12-04"),
                    dict(published_at="2026-12-15", stat_date=None, as_of="2026-12-22")],
                    daily=[dict(date="2026-12-03")], feedback=[], catalog=[]), 3)
        self.assertEqual(r["data_status"], "available")
        self.assertEqual(r["latest_data_date"], "2026-12-04")
        self.assertEqual(r["latest_publish_date"], "2026-12-15")


if __name__ == "__main__":
    unittest.main()
