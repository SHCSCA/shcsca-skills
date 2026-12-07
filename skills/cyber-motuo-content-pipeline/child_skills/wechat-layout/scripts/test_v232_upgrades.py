import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from render_wechat_article import bundle_manifest
from test_writer_gate import tiered_fixture
from writer_gate import validate_writer_gate

SAMPLE = "skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md"
TINY_GIF = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
TINY_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc``\x00\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"


class V232UpgradeTests(unittest.TestCase):
    def test_v232_version_is_enabled_and_passes_gate(self):
        article, manifest = tiered_fixture()
        article.update(
            pipeline_version="2.3.2",
            engagement_question="你最想先改哪一条缓存配置？",
            lead_magnet_keyword="省钱清单",
            follow_prompt="关注「赛博墨拓」并点亮星标。",
        )
        article["writer_skill"]["source_files"].append(SAMPLE)
        manifest["pipeline_version"] = "2.3.2"
        errors, _, metrics = validate_writer_gate(article, manifest)
        self.assertEqual(errors, [])
        self.assertTrue(metrics["writer_gate_passed"])

    def test_bundle_copies_square_cover_and_renders_standalone_preview(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            src = root / "src"
            out = root / "out"
            src.mkdir()
            (src / "banner.png").write_bytes(TINY_PNG)
            (src / "square.png").write_bytes(TINY_PNG)
            (src / "demo.gif").write_bytes(TINY_GIF)
            (src / "img1.png").write_bytes(TINY_PNG)
            (src / "img2.png").write_bytes(TINY_PNG)
            (src / "img3.png").write_bytes(TINY_PNG)

            article, manifest = tiered_fixture()
            article.update(
                pipeline_version="2.3.2",
                engagement_question="你觉得这项升级实用吗？",
                lead_magnet_keyword="工作流",
                follow_prompt="关注「赛博墨拓」并点亮星标。",
            )
            article["writer_skill"]["source_files"].append(SAMPLE)
            manifest["pipeline_version"] = "2.3.2"
            for asset in manifest["assets"]:
                asset.pop("url", None)
                if asset["kind"] == "cover":
                    asset["file"] = "banner.png"
                    asset["square_file"] = "square.png"
                elif asset["kind"] == "gif":
                    asset["file"] = "demo.gif"
                    asset["mime_type"] = "image/gif"
                else:
                    asset["file"] = f"img{asset['asset_id'][-1]}.png" if asset["asset_id"][-1] in "123" else "img1.png"
            # Make file names unique across body assets
            body_files = ["demo.gif", "img1.png", "img2.png", "img3.png"]
            bi = 0
            for asset in manifest["assets"]:
                if asset["kind"] != "cover":
                    asset["file"] = body_files[bi]
                    bi += 1

            art_p = src / "article.json"
            man_p = src / "manifest.json"
            art_p.write_text(json.dumps(article, ensure_ascii=False), encoding="utf-8")
            man_p.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

            script = Path(__file__).parent / "render_wechat_article.py"
            subprocess.run(
                [sys.executable, str(script), "--article", str(art_p), "--manifest", str(man_p), "--out-dir", str(out)],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            bundled_manifest = json.loads((out / "asset-manifest.json").read_text(encoding="utf-8"))
            cover = next(a for a in bundled_manifest["assets"] if a["kind"] == "cover")
            self.assertTrue((out / cover["square_file"]).is_file())
            standalone = (out / "preview.standalone.html").read_text(encoding="utf-8")
            self.assertIn('data-component="dual-cover-preview"', standalone)
            self.assertIn("data:image/gif;base64,", standalone)
            self.assertIn("data:image/png;base64,", standalone)
            report = json.loads((out / "layout-report.json").read_text(encoding="utf-8"))
            self.assertTrue(report["standalone_preview_ready"])


if __name__ == "__main__":
    unittest.main()
