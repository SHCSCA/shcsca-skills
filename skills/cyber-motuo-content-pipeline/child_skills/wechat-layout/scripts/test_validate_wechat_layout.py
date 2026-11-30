import json
import tempfile
import unittest
from pathlib import Path
from validate_wechat_layout import validate

def fixture():
    article = {
        "article_id":"demo","title":"Demo","production_status":"demo_fixture",
        "article_archetype":"demo_fixture",
        "writer_skill":{"name":"khazix-writer","loaded":False,"source_files":[]},
        "writer_qa":{"L1":"not_run","L2":"not_run","L3":"not_run","L4":"not_run"},
        "word_count_cn":0,"format_policy":{"allow_structural_headings":False},
        "body":[{"block_id":"p1","kind":"paragraph","text":"A test paragraph."}]
    }
    asset = {
        "asset_id":"IMG-1","kind":"image","file":"assets/demo.svg","mime_type":"image/svg+xml",
        "alt":"demo","source":{"type":"placeholder","note":"fixture"},
        "reader_question":"What does this explain?","representation":"test diagram",
        "acquired_at":"2026-11-30","use_conditions":"test only",
        "license_status":"internal-placeholder","status":"placeholder",
        "preview_result":{},"dimensions":{"width":10,"height":10},
        "placement":{"anchor_block_id":"p1","position":"after"},
        "embed_in_body":True,"is_placeholder":True,"placeholder_note":"fixture"
    }
    manifest = {
        "article_id":"demo","article_title":"Demo","article_type":"other",
        "article_archetype":"demo_fixture","writer_skill":article["writer_skill"],
        "writer_qa":article["writer_qa"],"word_count_cn":0,
        "format_policy":article["format_policy"],
        "visual_plan":{"body_visual_count":1,"gif_count":0,"adjustment_reason":"demo fixture"},
        "blocks":[{"block_id":"p1","kind":"paragraph","anchor_text":"A test paragraph"}],
        "assets":[asset]
    }
    return article,manifest

class ValidateWechatLayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        (self.root/"assets").mkdir()
        (self.root/"assets"/"demo.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>',encoding="utf-8")
        self.html=self.root/"preview.html"
        self.manifest_path=self.root/"manifest.json"
        self.article_path=self.root/"article.json"
        self.article,self.manifest=fixture()
        self.write()
    def tearDown(self):
        self.tmp.cleanup()
    def write(self,html=None):
        if html is None:
            html='<p data-block-id="p1">A test paragraph.</p><section data-asset-id="IMG-1" data-anchor-block-id="p1"><img src="assets/demo.svg" alt="demo"/></section>'
        self.html.write_text(html,encoding="utf-8")
        self.manifest_path.write_text(json.dumps(self.manifest),encoding="utf-8")
        self.article_path.write_text(json.dumps(self.article),encoding="utf-8")
    def test_demo_fixture_passes_structural_checks(self):
        errors,warnings=validate(self.html,self.manifest_path,self.article_path)
        self.assertEqual(errors,[])
        self.assertTrue(any("Demo fixture" in warning for warning in warnings))
    def test_unresolved_anchor_fails(self):
        self.manifest["assets"][0]["placement"]["anchor_block_id"]="missing"
        self.write()
        errors,_=validate(self.html,self.manifest_path,self.article_path)
        self.assertTrue(any("unresolved placement anchor" in error for error in errors))
    def test_duplicate_asset_reference_fails(self):
        self.write('<p data-block-id="p1">Text</p><section data-asset-id="IMG-1" data-anchor-block-id="p1"></section><section data-asset-id="IMG-1" data-anchor-block-id="p1"></section>')
        errors,_=validate(self.html,self.manifest_path,self.article_path)
        self.assertTrue(any("Duplicate HTML asset reference" in error for error in errors))
    def test_template_token_fails(self):
        self.write('<p data-block-id="p1">{{BODY}}</p><section data-asset-id="IMG-1" data-anchor-block-id="p1"></section>')
        errors,_=validate(self.html,self.manifest_path,self.article_path)
        self.assertTrue(any("template tokens" in error for error in errors))
    def test_css_braces_are_not_template_tokens(self):
        self.write('<style>@media(max-width:480px){.x{width:100%}}</style><p data-block-id="p1">Text</p><section data-asset-id="IMG-1" data-anchor-block-id="p1"></section>')
        errors,_=validate(self.html,self.manifest_path,self.article_path)
        self.assertFalse(any("template tokens" in error for error in errors))
    def test_cover_not_embedded(self):
        self.manifest["assets"].append({"asset_id":"COVER-1","kind":"cover","alt":"cover","source":{"type":"placeholder"},"reader_question":"What?","representation":"cover","acquired_at":"2026-11-30","use_conditions":"test","license_status":"internal-placeholder","status":"placeholder","preview_result":{},"embed_in_body":False,"is_placeholder":True,"placeholder_note":"cover"})
        self.write()
        errors,_=validate(self.html,self.manifest_path,self.article_path)
        self.assertEqual(errors,[])
    def test_article_manifest_block_mismatch_fails(self):
        self.article["body"][0]["block_id"]="different"
        self.write()
        errors,_=validate(self.html,self.manifest_path,self.article_path)
        self.assertTrue(any("block_id set does not match" in error for error in errors))

if __name__=="__main__":
    unittest.main()
