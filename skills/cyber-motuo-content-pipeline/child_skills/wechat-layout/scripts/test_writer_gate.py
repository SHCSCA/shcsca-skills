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
        {
            "asset_id": f"A{i}",
            "kind": "gif" if i < 2 else "image",
            "url": f"https://assets.example/A{i}." + ("gif" if i < 2 else "png"),
            "mime_type": "image/gif" if i < 2 else "image/png",
            "embed_in_body": True,
        }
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


def tiered_fixture(tier="quick_take", words=1300, visuals=4, gifs=1):
    article, manifest = fixture()
    article["body"][0]["text"] = "测" * words
    new_meta = dict(
        article_id="qa-story", word_count_cn=words, article_tier=tier, source_level="L2",
        cover_playbook="C5", headline_playbook="H4",
    )
    article.update(new_meta)
    manifest.update(new_meta)
    manifest["blocks"] = [
        {"block_id": "p1", "kind": "paragraph", "anchor_text": "测"}
    ]
    manifest["assets"] = [
        {
            "asset_id": f"IMG{i}",
            "kind": "gif" if i < gifs else "image",
            "url": f"https://assets.example/IMG{i}." + ("gif" if i < gifs else "png"),
            "mime_type": "image/gif" if i < gifs else "image/png",
            "embed_in_body": True,
            "placement": {"anchor_block_id": "p1", "position": "after", "order": i},
        }
        for i in range(visuals)
    ] + [
        {
            "asset_id": "COVER", "kind": "cover", "cover_short_title": "一次新尝试",
            "embed_in_body": False, "url": "https://assets.example/cover.jpg",
        }
    ]
    manifest["visual_plan"] = {
        "body_visual_count": visuals, "gif_count": gifs, "adjustment_reason": ""
    }
    return article, manifest


def story_approval():
    return {
        "article_id": "qa-story",
        "pure_narrative": True,
        "approved_by_user": True,
        "reason": "叙事证据由静态原图完整呈现",
        "approval_ref": "TEST article approval",
    }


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

    def test_tiered_short_and_deep_accept_actual_visual_counts(self):
        for tier, words, visuals in (("quick_take", 1300, 4), ("deep_feature", 3300, 10)):
            with self.subTest(tier=tier):
                article, manifest = tiered_fixture(tier, words, visuals)
                errors, _, metrics = validate_writer_gate(article, manifest)
                self.assertEqual(errors, [])
                self.assertEqual(metrics["article_tier"], tier)
                self.assertEqual(metrics["gif_count"], 1)

    def test_zero_gifs_without_waiver_are_blocked_for_every_tier(self):
        for tier, words, visuals in (
            ("quick_take", 1300, 4), ("deep_feature", 3300, 10), ("legacy_long", 4200, 15)
        ):
            with self.subTest(tier=tier):
                article, manifest = tiered_fixture(tier, words, visuals, gifs=0)
                errors, _, metrics = validate_writer_gate(article, manifest)
                self.assertTrue(any("at least one body GIF" in message for message in errors))
                self.assertEqual(metrics["gif_count"], 0)

    def test_declared_gif_cannot_be_a_placeholder_or_unembedded_asset(self):
        article, manifest = tiered_fixture(gifs=0)
        manifest["visual_plan"]["gif_count"] = 1
        for asset_id, flags in (
            ("PENDING", {"embed_in_body": True, "is_placeholder": True}),
            ("DETACHED", {"embed_in_body": False}),
        ):
            manifest["assets"].append({
                "asset_id": asset_id, "kind": "gif", "mime_type": "image/gif",
                "url": "https://assets.example/extra.gif", **flags,
            })
        errors, _, metrics = validate_writer_gate(article, manifest)
        self.assertEqual(metrics["gif_count"], 0)
        self.assertTrue(any("gif_count mismatch" in message for message in errors))
        self.assertTrue(any("at least one body GIF" in message for message in errors))

    def test_static_resource_with_gif_label_does_not_satisfy_minimum(self):
        article, manifest = tiered_fixture()
        manifest["assets"][0]["url"] = "https://assets.example/still.png?notes=wx_fmt%3Dgif"
        errors, _, metrics = validate_writer_gate(article, manifest)
        self.assertEqual(metrics["gif_count"], 0)
        self.assertTrue(any("invalid GIF resource" in message for message in errors))

    def test_untested_waiver_cannot_silently_pass(self):
        article, manifest = tiered_fixture(gifs=0)
        for changed in (
            {"pure_narrative": False}, {"approved_by_user": False},
            {"reason": " "}, {"approval_ref": ""}, {"article_id": "another-article"},
        ):
            with self.subTest(changed=changed):
                manifest["visual_plan"]["gif_exception"] = {**story_approval(), **changed}
                errors, _, metrics = validate_writer_gate(article, manifest)
                self.assertTrue(errors)
                self.assertFalse(metrics["gif_exception_applied"])

    def test_route_does_not_waive_cover_short_title(self):
        article, manifest = tiered_fixture()
        manifest["assets"][-1]["cover_short_title"] = "这个标题长到超过八个字"
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("cover_short_title" in message for message in errors))

    def test_l1_scan_blocks_even_with_a_pass_status_in_article(self):
        article, manifest = tiered_fixture()
        article["body"][0]["text"] = "综上所述，数据如下：" + article["body"][0]["text"][10:]
        article["word_count_cn"] = manifest["word_count_cn"] = len(article["body"][0]["text"])
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertIn("p1: banned colon.", errors)
        self.assertIn("p1: banned phrase '综上所述'.", errors)

if __name__ == "__main__":
    unittest.main()
