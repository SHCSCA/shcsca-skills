import json
import tempfile
import unittest
from pathlib import Path

from validate_wechat_layout import validate


class ValidateWechatLayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "assets").mkdir()
        (self.root / "assets" / "demo.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>',
            encoding="utf-8",
        )
        (self.root / "assets" / "cover.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>',
            encoding="utf-8",
        )
        self.html_path = self.root / "preview.html"
        self.manifest_path = self.root / "manifest.json"
        self.manifest = {
            "article_id": "test",
            "article_title": "Test",
            "article_type": "other",
            "blocks": [{"block_id": "p-01", "kind": "paragraph", "anchor_text": "paragraph"}],
            "assets": [{
                "asset_id": "IMG-01",
                "kind": "image",
                "file": "assets/demo.svg",
                "mime_type": "image/svg+xml",
                "alt": "demo image",
                "source": {"type": "placeholder", "note": "fixture"},
                "reader_question": "What does the demo image explain?",
                "representation": "test diagram",
                "acquired_at": "2026-11-30",
                "use_conditions": "test only",
                "license_status": "internal-placeholder",
                "status": "placeholder",
                "preview_result": {"local_preview": True},
                "dimensions": {"width": 10, "height": 10},
                "placement": {"anchor_block_id": "p-01", "position": "after"},
                "embed_in_body": True,
                "is_placeholder": True,
                "placeholder_note": "test fixture",
            }],
        }
        self.write_fixture()

    def tearDown(self):
        self.tmp.cleanup()

    def write_fixture(self, html=None):
        if html is None:
            html = '<p data-block-id="p-01">Text</p><section data-asset-id="IMG-01" data-anchor-block-id="p-01"><img src="assets/demo.svg" alt="demo image"/></section>'
        self.html_path.write_text(html, encoding="utf-8")
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")

    def test_valid_fixture_passes(self):
        errors, warnings = validate(self.html_path, self.manifest_path)
        self.assertEqual(errors, [])

    def test_unresolved_anchor_fails(self):
        self.manifest["assets"][0]["placement"]["anchor_block_id"] = "missing-block"
        self.write_fixture()
        errors, _ = validate(self.html_path, self.manifest_path)
        self.assertTrue(any("unresolved placement anchor" in e for e in errors))

    def test_duplicate_asset_reference_fails(self):
        self.write_fixture(
            '<p data-block-id="p-01">Text</p>'
            '<section data-asset-id="IMG-01" data-anchor-block-id="p-01"></section>'
            '<section data-asset-id="IMG-01" data-anchor-block-id="p-01"></section>'
        )
        errors, _ = validate(self.html_path, self.manifest_path)
        self.assertTrue(any("Duplicate HTML asset reference" in e for e in errors))

    def test_unresolved_template_token_fails(self):
        self.write_fixture('<p data-block-id="p-01">{{PARAGRAPH}}</p><section data-asset-id="IMG-01" data-anchor-block-id="p-01"></section>')
        errors, _ = validate(self.html_path, self.manifest_path)
        self.assertTrue(any("unresolved template tokens" in e for e in errors))

    def test_nested_css_closing_braces_are_not_template_tokens(self):
        self.write_fixture(
            '<style>@media(max-width:480px){.preview-shell{width:100%}}</style>'
            '<p data-block-id="p-01">Text</p>'
            '<section data-asset-id="IMG-01" data-anchor-block-id="p-01">'
            '<img src="assets/demo.svg" alt="demo image"/></section>'
        )
        errors, _ = validate(self.html_path, self.manifest_path)
        self.assertFalse(any("unresolved template tokens" in e for e in errors))

    def test_share_cover_is_not_embedded_in_body(self):
        self.manifest["assets"].append({
            "asset_id": "COVER-01",
            "kind": "cover",
            "file": "assets/cover.svg",
            "mime_type": "image/svg+xml",
            "alt": "share cover",
            "source": {"type": "placeholder", "note": "fixture"},
            "reader_question": "What is the article about?",
            "representation": "cover placeholder",
            "acquired_at": "2026-11-30",
            "use_conditions": "test only",
            "license_status": "internal-placeholder",
            "status": "placeholder",
            "preview_result": {"local_preview": True},
            "dimensions": {"width": 10, "height": 10},
            "embed_in_body": False,
            "is_placeholder": True,
            "placeholder_note": "share cover fixture",
        })
        self.write_fixture()
        errors, _ = validate(self.html_path, self.manifest_path)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
