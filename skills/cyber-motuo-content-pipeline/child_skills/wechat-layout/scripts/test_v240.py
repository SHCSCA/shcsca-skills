"""Local-only fixtures. Test playback flags stand in for a phone, never for production."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from render_wechat_article import render_article
from test_writer_gate import tiered_fixture
from validate_wechat_layout import validate
from writer_gate import validate_writer_gate

SAMPLE = "skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md"


def make_article(root: Path, role="lead", issue_id="issue-001"):
    root.mkdir(parents=True, exist_ok=True)
    n = ("lead", "support_1", "support_2").index(role)
    size = 10 if not n else 4
    tier = "deep_feature" if not n else "quick_take"
    a, m = tiered_fixture(tier=tier, words=size * 330, visuals=size, gifs=2)
    m.update(article_id=f"test-{role}", issue_id=issue_id, batch_role=role,
             pipeline_version="2.4.0", article_type="research",
             article_title=("一张图能骗过几次检查", "小程序第一关到底难在哪", "流程再快也要看这一步")[n])
    a.update({k: m[k] for k in ("pipeline_version", "article_id", "issue_id", "batch_role")})
    a.update(title=m["article_title"], summary=f"本地测试第{n+1}篇的模拟摘要。", author="赛博墨拓",
             engagement_question=f"第{n+1}个场景，你最在意哪一步？",
             lead_magnet_keyword="图像检查" if not n else "", lead_magnet_ready=not n,
             follow_prompt="关注「赛博墨拓」，一起动手试试。")
    a["writer_skill"]["source_files"] = [*a["writer_skill"]["source_files"], SAMPLE]
    a["body"] = [dict(block_id=f"p{i}", kind="paragraph", text="甲乙丙"[n] * 106 + f"{i:03d}。")
                 for i in range(size * 3)]
    m["blocks"] = [dict(block_id=b["block_id"], kind=b["kind"], anchor_text=b["text"][:4]) for b in a["body"]]
    for i, asset in enumerate(m["assets"]):
        asset.update(source={"type": "original"}, use_conditions="本地测试", license_status="original",
                     representation="示意", status="ready", story_beat="过程", evidence_role="示意",
                     reader_question="如何操作", acquired_at="2026-12-12", alt=f"测试示意图{i}",
                     is_placeholder=False, preview_result={})
        colour = (35+i, 60+n, 80)
        if asset["kind"] == "cover":
            asset.update(file="wide.png", square_file="square.png",
                         cover_short_title=("几次检查", "第一关", "慢在哪")[n],
                         preview_result={"wide_mobile_verified": True, "square_mobile_verified": True})
            Image.new("RGB", (470, 200), colour).save(root/"wide.png")
            Image.new("RGB", (200, 200), colour).save(root/"square.png")
        else:
            asset["placement"]["anchor_block_id"] = f"p{3*i+1}"
            if asset["kind"] == "gif":
                asset["file"] = f"play{i}.gif"
                asset["preview_result"]["gif_mobile_playback_confirmed"] = True
                Image.new("RGB", (120, 80), colour).save(
                    root/asset["file"], save_all=True, duration=500, loop=0,
                    append_images=[Image.new("RGB", (120, 80), (150+i*30, 40+n, 90))])
            else:
                asset["file"] = f"picture{i}.png"
                Image.new("RGB", (120, 80), colour).save(root/asset["file"])
        asset["url"] = f"https://assets.example/{role}/" + asset["file"]
    return a, m


def render_files(root, role="lead", issue_id="issue-001"):
    a, m = make_article(root, role, issue_id)
    body, preview, report = render_article(a, dict(m, _manifest_dir=str(root)), root, "production")
    for key, obj in [("article-input", a), ("asset-manifest", m), ("layout-report", report)]:
        (root/f"{key}.json").write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    (root/"article.wechat.html").write_text(body, encoding="utf-8")
    (root/"preview.mobile.html").write_text(preview, encoding="utf-8")
    return a, m, report


class CurrentLayoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.a, self.m = make_article(self.root)
        self.m["_manifest_dir"] = str(self.root)
        self.cover = self.m["assets"][-1]

    def render(self):
        return render_article(self.a, self.m, self.root, "production")

    def test_pair_and_animated_files_checked_from_disk(self):
        self.assertTrue(self.render()[2]["wechat_ready"])
        self.cover.pop("square_file")
        with self.assertRaisesRegex(ValueError, "square_file"):
            self.render()
        self.cover["square_file"] = "missing.png"
        with self.assertRaisesRegex(ValueError, "square_file"):
            self.render()
        self.cover["square_file"] = "square.png"
        Image.new("RGB", (160, 80)).save(self.root/"square.png")
        with self.assertRaisesRegex(ValueError, "1:1"):
            self.render()

    def test_no_false_green_on_missing_review(self):
        self.cover["preview_result"]["square_mobile_verified"] = False
        self.assertFalse(self.render()[2]["wechat_ready"])
        self.cover["preview_result"]["square_mobile_verified"] = True
        self.m["assets"][0]["preview_result"] = {}
        self.assertFalse(self.render()[2]["wechat_ready"])
        self.m["assets"][0]["preview_result"]["gif_mobile_playback_confirmed"] = True
        self.m["assets"][2].pop("url")
        self.assertFalse(self.render()[2]["wechat_ready"])

    def test_still_and_repeated_motion_rejected(self):
        f = self.root/"play1.gif"
        f.write_bytes((self.root/"play0.gif").read_bytes())
        with self.assertRaisesRegex(ValueError, "duplicate GIF"):
            self.render()
        Image.new("RGB", (10, 10)).save(f)
        with self.assertRaisesRegex(ValueError, "actual motion"):
            self.render()

    def test_role_and_batch_integrity(self):
        self.a["batch_role"] = "support_1"
        self.m["issue_id"] = "unrelated"
        errors = str(validate_writer_gate(self.a, self.m)[0])
        self.assertIn("batch_role", errors)
        self.assertIn("issue_id", errors)

    def test_gif_waiver_and_wrong_versions_rejected(self):
        self.m["assets"][0]["kind"] = "image"
        self.m["visual_plan"].update(gif_count=1, adjustment_reason="不能用调整说明免除底线")
        self.assertIn("at least two", str(validate_writer_gate(self.a, self.m)[0]))
        self.a["pipeline_version"] = self.m["pipeline_version"] = "2.4.1"
        self.assertIn("Unsupported", str(validate_writer_gate(self.a, self.m)[0]))

    def test_validate_rechecks_files_and_block_order(self):
        render_files(self.root)
        p = self.root/"article.wechat.html"
        p.write_text(p.read_text().replace('data-block-id="p1"', 'data-block-id="p3"'))
        (self.root/"square.png").unlink()
        errors, _ = validate(p, self.root/"asset-manifest.json", self.root/"article-input.json")
        self.assertIn("square_file", str(errors))
        self.assertIn("block order", str(errors))

    def test_cli_repeat_and_invalidate_stale_report(self):
        self.m.pop("_manifest_dir")
        paths = [self.root/"article-input.json", self.root/"asset-manifest.json"]
        out = self.root/"out"
        for path, item in zip(paths, (self.a, self.m)):
            path.write_text(json.dumps(item))
        cmd = [sys.executable, str(Path(__file__).with_name("render_wechat_article.py")),
               "--article", str(paths[0]), "--manifest", str(paths[1]), "--out-dir", str(out)]
        for _ in range(2):
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
            report = json.loads((out/"layout-report.json").read_text())
            self.assertTrue(report["standalone_preview_ready"] and report["wechat_ready"])
            self.assertFalse(report["wechat_editor_verified"])
            self.assertEqual(json.loads((out/"article-input.json").read_text()), self.a)
            html = (out/"preview.standalone.html").read_text()
            for name in ("dual-cover-preview", "reader-engagement", "brand-follow-card", "fixed-follow-hook"):
                self.assertEqual(html.count('data-component="'+name+'"'), 1)
            self.assertEqual(html.count("【图像检查】"), 1)
        (self.root/"square.png").unlink()
        self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
        self.assertFalse(json.loads((out/"layout-report.json").read_text())["wechat_ready"])
