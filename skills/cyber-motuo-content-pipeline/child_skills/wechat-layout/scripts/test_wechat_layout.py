import tempfile
import unittest
from pathlib import Path
from render_wechat_article import render_article

class WechatLayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.output = self.root / "out"
        self.output.mkdir()
        self.article = {
            "article_id": "demo",
            "title": "Demo title",
            "production_status": "demo_fixture",
            "format_policy": {"allow_structural_headings": False},
            "body": [
                {"block_id": "p1", "kind": "paragraph", "text": "A short paragraph."},
                {"block_id": "p2", "kind": "short_line", "text": "A standalone line."},
            ],
        }
        self.manifest = {
            "_manifest_dir": str(self.root),
            "blocks": [
                {"block_id": "p1", "kind": "paragraph", "anchor_text": "A short paragraph"},
                {"block_id": "p2", "kind": "short_line", "anchor_text": "A standalone"},
            ],
            "assets": [
                {"asset_id": "COVER", "kind": "cover", "embed_in_body": False,
                 "is_placeholder": True, "placeholder_note": "demo cover"}
            ],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_preserves_short_paragraphs(self):
        body, _, report = render_article(self.article, self.manifest, self.output, "production")
        self.assertIn('data-block-id="p1"', body)
        self.assertIn("A standalone line.", body)
        self.assertFalse(report["writer_gate_passed"])
        self.assertFalse(report["wechat_ready"])

    def test_does_not_inject_title_or_footer(self):
        body, _, _ = render_article(self.article, self.manifest, self.output, "production")
        self.assertNotIn("Demo title", body)
        self.assertNotIn("关注AI", body)

    def test_chapter_heading_is_blocked_by_default(self):
        article = dict(self.article)
        article["body"] = [{"block_id": "h1", "kind": "chapter", "text": "Heading"}]
        manifest = dict(self.manifest)
        manifest["blocks"] = [{"block_id": "h1", "kind": "chapter", "anchor_text": "Heading"}]
        with self.assertRaisesRegex(ValueError, "structural headings disabled"):
            render_article(article, manifest, self.output, "production")

if __name__ == "__main__":
    unittest.main()
