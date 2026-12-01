import tempfile
import unittest
from pathlib import Path
from render_wechat_article import bundle_manifest, render_article
from test_writer_gate import story_approval, tiered_fixture

class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.output = self.root / "out"
        self.output.mkdir()
        self.article = {
            "article_id": "demo", "title": "Demo title",
            "production_status": "demo_fixture",
            "format_policy": {"allow_structural_headings": False},
            "body": [
                {"block_id": "p1", "kind": "paragraph", "text": "Paragraph."},
                {"block_id": "p2", "kind": "short_line", "text": "Standalone line."}
            ]
        }
        self.manifest = {
            "_manifest_dir": str(self.root),
            "blocks": [
                {"block_id": "p1", "kind": "paragraph", "anchor_text": "Paragraph."},
                {"block_id": "p2", "kind": "short_line", "anchor_text": "Standalone"}
            ],
            "assets": [{"asset_id": "COVER", "kind": "cover", "embed_in_body": False,
                        "is_placeholder": True, "placeholder_note": "demo cover"}]
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_preserves_short_paragraphs(self):
        body, _, report = render_article(self.article, self.manifest, self.output, "production")
        self.assertIn('data-block-id="p1"', body)
        self.assertIn("Standalone line.", body)
        self.assertFalse(report["writer_gate_passed"])
        self.assertFalse(report["wechat_ready"])

    def test_does_not_inject_title_or_footer(self):
        body, _, _ = render_article(self.article, self.manifest, self.output, "production")
        self.assertNotIn("Demo title", body)
        self.assertNotIn("关注AI", body)

    def test_chapter_heading_blocked_by_default(self):
        article = dict(self.article)
        article["body"] = [{"block_id": "h1", "kind": "chapter", "text": "Heading"}]
        manifest = dict(self.manifest)
        manifest["blocks"] = [{"block_id": "h1", "kind": "chapter", "anchor_text": "Heading"}]
        with self.assertRaisesRegex(ValueError, "structural headings disabled"):
            render_article(article, manifest, self.output, "production")

    def test_gif_readiness_uses_actual_body_asset_playback(self):
        article, manifest = tiered_fixture()
        manifest["_manifest_dir"] = str(self.root)
        manifest["assets"].append({
            "asset_id": "FALLBACK", "kind": "image", "embed_in_body": False,
            "file": "still.png",
        })
        _, _, report = render_article(article, manifest, self.output, "production")
        self.assertFalse(report["wechat_ready"])
        self.assertEqual(report["gif_asset_ids"], ["IMG0"])
        manifest["assets"][0]["preview_result"] = {"gif_mobile_playback_confirmed": True}
        _, _, report = render_article(article, manifest, self.output, "production")
        self.assertTrue(report["wechat_ready"])
        self.assertTrue(report["gif_mobile_playback_confirmed"])
        self.assertEqual(report["cover_asset_ids"], ["COVER"])

    def test_approved_narrative_waiver_is_reported_without_playback(self):
        article, manifest = tiered_fixture(gifs=0)
        manifest["_manifest_dir"] = str(self.root)
        manifest["visual_plan"]["gif_exception"] = story_approval()
        _, _, report = render_article(article, manifest, self.output, "production")
        self.assertTrue(report["wechat_ready"])
        self.assertTrue(report["gif_exception_applied"])
        self.assertFalse(report["gif_mobile_playback_confirmed"])
        self.assertEqual(report["gif_asset_ids"], [])

    def test_bundled_manifest_preserves_local_gif_and_cover_paths(self):
        article, manifest = tiered_fixture()
        gif, cover = manifest["assets"][0], manifest["assets"][-1]
        for asset, name, media in (
            (gif, "process.gif", b"GIF89a"), (cover, "cover.png", b"fixture")
        ):
            asset.pop("url")
            asset["file"] = name
            (self.root / name).write_bytes(media)
        portable = bundle_manifest(manifest, self.root, self.output)
        body, _, report = render_article(article, portable, self.output, "production")
        self.assertTrue(report["local_preview_ready"])
        self.assertIn('src="assets/process.gif"', body)
        self.assertEqual((self.output / portable["assets"][0]["file"]).read_bytes(), b"GIF89a")
        self.assertTrue((self.output / portable["assets"][-1]["file"]).is_file())

if __name__ == "__main__":
    unittest.main()
