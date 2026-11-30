import json
import tempfile
import unittest
from pathlib import Path

from render_wechat_article import render_article
from validate_wechat_layout import validate


def make_manifest():
    base = {
        "source": {"type": "placeholder", "note": "fixture"},
        "acquired_at": "2026-11-30",
        "use_conditions": "test only",
        "license_status": "internal-placeholder",
        "status": "placeholder",
        "preview_result": {},
        "is_placeholder": True,
        "placeholder_note": "test fixture"
    }
    cover = {
        **base, "asset_id": "COVER-01", "kind": "cover", "alt": "cover",
        "reader_question": "What is the article about?", "representation": "cover placeholder",
        "dimensions": {"width": 1080, "height": 462}, "embed_in_body": False
    }
    image = {
        **base, "asset_id": "IMG-01", "kind": "image", "alt": "diagram",
        "reader_question": "What does this diagram explain?", "representation": "flow diagram",
        "dimensions": {"width": 1080, "height": 560}, "embed_in_body": True,
        "placement": {"anchor_block_id": "p-01", "position": "after", "order": 1}
    }
    return {
        "article_id": "test", "article_title": "Test article", "article_type": "other",
        "blocks": [{"block_id": "p-01", "kind": "paragraph", "anchor_text": "A test paragraph"}],
        "assets": [cover, image]
    }


class WechatLayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.html_path = self.root / "preview.mobile.html"
        self.manifest_path = self.root / "asset-manifest.json"
        self.article_path = self.root / "article.json"
        self.manifest = make_manifest()
        self.article = {
            "article_id": "test", "title": "Test article",
            "body": [{"block_id": "p-01", "kind": "paragraph", "text": "A test paragraph with enough text."}]
        }
        self.write_files()
        self.html_path.write_text(
            '<p data-block-id="p-01">A test paragraph with enough text.</p>'
            '<section data-asset-id="IMG-01" data-anchor-block-id="p-01" data-asset-kind="image"></section>',
            encoding="utf-8"
        )

    def tearDown(self):
        self.tmp.cleanup()

    def write_files(self):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        self.article_path.write_text(json.dumps(self.article), encoding="utf-8")

    def test_valid_manifest_and_html_pass(self):
        errors, _ = validate(self.html_path, self.manifest_path, self.article_path)
        self.assertEqual(errors, [])

    def test_unresolved_anchor_fails(self):
        self.manifest["assets"][1]["placement"]["anchor_block_id"] = "missing"
        self.write_files()
        errors, _ = validate(self.html_path, self.manifest_path, self.article_path)
        self.assertTrue(any("unresolved placement anchor" in e for e in errors))

    def test_duplicate_html_asset_reference_fails(self):
        self.html_path.write_text(
            '<p data-block-id="p-01">A test paragraph with enough text.</p>'
            '<section data-asset-id="IMG-01" data-anchor-block-id="p-01"></section>'
            '<section data-asset-id="IMG-01" data-anchor-block-id="p-01"></section>',
            encoding="utf-8"
        )
        errors, _ = validate(self.html_path, self.manifest_path, self.article_path)
        self.assertTrue(any("Duplicate HTML asset reference" in e for e in errors))

    def test_cover_is_not_inserted_into_body(self):
        errors, _ = validate(self.html_path, self.manifest_path, self.article_path)
        self.assertFalse(any("COVER-01" in e for e in errors))

    def test_article_and_manifest_block_mismatch_fails(self):
        self.article["body"][0]["block_id"] = "different"
        self.write_files()
        errors, _ = validate(self.html_path, self.manifest_path, self.article_path)
        self.assertTrue(any("block_id set does not match" in e for e in errors))

    def test_unresolved_template_token_fails(self):
        self.html_path.write_text('<p>{{TITLE}}</p>', encoding="utf-8")
        errors, _ = validate(self.html_path, self.manifest_path, self.article_path)
        self.assertTrue(any("unresolved template tokens" in e for e in errors))

    def test_renderer_creates_local_preview_but_not_publish_ready(self):
        manifest = dict(self.manifest)
        manifest["_manifest_dir"] = str(self.root)
        output = self.root / "out"
        output.mkdir()
        body, preview, report = render_article(self.article, manifest, output, "production")
        self.assertIn('data-block-id="p-01"', body)
        self.assertIn("Test article", preview)
        self.assertTrue(report["local_preview_ready"])
        self.assertFalse(report["wechat_ready"])
        self.assertFalse(report["wechat_editor_verified"])


if __name__ == "__main__":
    unittest.main()
