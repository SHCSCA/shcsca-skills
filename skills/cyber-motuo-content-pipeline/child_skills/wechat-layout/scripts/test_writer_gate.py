import re
import unittest
from writer_gate import validate_writer_gate

FILES = [
    "skills/khazix-writer/SKILL.md",
    "skills/khazix-writer/references/content_methodology.md",
    "skills/khazix-writer/references/style_examples.md",
]

def fixture():
    text = "中文长文正文。" * 700
    article = {
        "production_status": "ready_for_review",
        "article_archetype": "phenomenon_analysis",
        "writer_skill": {"name": "khazix-writer", "loaded": True, "source_files": FILES},
        "writer_qa": {"L1": "pass", "L2": "pass", "L3": "pass", "L4": "pass"},
        "word_count_cn": len(re.sub(r"\\s+", "", text)),
        "format_policy": {"allow_structural_headings": False},
        "body": [{"block_id": "p1", "kind": "paragraph", "text": text}],
    }
    assets = [
        {"asset_id": f"A{i}", "kind": "gif" if i < 2 else "image", "embed_in_body": True}
        for i in range(15)
    ]
    manifest = {
        "writer_skill": article["writer_skill"],
        "writer_qa": article["writer_qa"],
        "word_count_cn": article["word_count_cn"],
        "article_archetype": article["article_archetype"],
        "format_policy": article["format_policy"],
        "visual_plan": {"body_visual_count": 15, "gif_count": 2, "adjustment_reason": ""},
        "assets": assets,
    }
    return article, manifest

class WriterGateTests(unittest.TestCase):
    def test_valid_longform_passes(self):
        article, manifest = fixture()
        errors, _, metrics = validate_writer_gate(article, manifest)
        self.assertEqual(errors, [])
        self.assertTrue(metrics["writer_gate_passed"])

    def test_writer_must_be_loaded(self):
        article, manifest = fixture()
        article["writer_skill"]["loaded"] = False
        manifest["writer_skill"] = article["writer_skill"]
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("explicitly loaded" in error for error in errors))

    def test_l4_must_pass(self):
        article, manifest = fixture()
        article["writer_qa"]["L4"] = "revise"
        manifest["writer_qa"] = article["writer_qa"]
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("L4 must be pass" in error for error in errors))

    def test_short_form_requires_user_approval(self):
        article, manifest = fixture()
        article["body"][0]["text"] = "短稿"
        article["word_count_cn"] = 2
        manifest["word_count_cn"] = 2
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("4000–8000" in error for error in errors))

    def test_approved_short_form_is_allowed(self):
        article, manifest = fixture()
        article["body"][0]["text"] = "短稿"
        article["word_count_cn"] = 2
        manifest["word_count_cn"] = 2
        article["short_form_exception"] = {
            "approved_by_user": True,
            "reason": "用户批准的时效短讯",
        }
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertFalse(any("4000–8000" in error for error in errors))

    def test_structural_headings_are_disabled_by_default(self):
        article, manifest = fixture()
        article["body"][0]["kind"] = "chapter"
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("disabled by default" in error for error in errors))

    def test_visual_plan_must_match_assets(self):
        article, manifest = fixture()
        manifest["visual_plan"]["body_visual_count"] = 10
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("body_visual_count mismatch" in error for error in errors))

if __name__ == "__main__":
    unittest.main()
