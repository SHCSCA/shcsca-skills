import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from test_writer_gate import tiered_fixture, story_approval
from writer_gate import countable_body_assets, validate_writer_gate
from v231_runtime import check_output, render_footer
from render_wechat_article import bundle_manifest, render_article
from validate_wechat_layout import validate

SAMPLE = "skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md"


class V231IntegrationTests(unittest.TestCase):
    def inputs(self):
        article, manifest = tiered_fixture()
        article.update(pipeline_version="2.3.1", engagement_question="你最想改哪一轨？",
                       lead_magnet_keyword="音轨工作流", follow_prompt="关注赛博墨拓，随文清单可直接保存。")
        article["writer_skill"]["source_files"].append(SAMPLE)
        manifest["pipeline_version"] = "2.3.1"
        return article, manifest

    def test_new_asset_kinds_count_and_omitted_assets_stay_out(self):
        article, manifest = self.inputs()
        manifest["assets"][1]["kind"] = "photo"
        manifest["assets"][2]["kind"] = "screenshot"
        manifest["assets"][3]["kind"] = "data_chart"
        manifest["assets"].append({"kind": "text_card", "embed_in_body": False, "file": "unused.png"})
        self.assertEqual(len(countable_body_assets(manifest)), 4)
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertEqual(errors, [])

    def test_text_card_ratio_is_enforced_as_patch_guide_requires(self):
        article, manifest = self.inputs()
        for asset in manifest["assets"][1:4]:
            asset["kind"] = "text_card"
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("text_card ratio" in e for e in errors))

    def test_footer_is_real_rendered_copy_and_missing_marker_is_rejected(self):
        article, _ = self.inputs()
        footer = render_footer(article)
        self.assertIn("关注赛博墨拓，随文清单可直接保存。", footer)
        self.assertIn('data-component="reader-engagement"', footer)
        self.assertIn('data-component="brand-follow-card"', footer)
        self.assertEqual(check_output(footer, article)["errors"], [])
        self.assertTrue(check_output("<p>结束了。</p>", article)["errors"])

    def test_product_article_requires_its_own_limitations_section(self):
        article, manifest = self.inputs()
        article["new_product_analysis"] = True
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("current-limitations" in e for e in errors))

    def test_null_footer_values_and_version_mismatch_are_rejected(self):
        article, manifest = self.inputs()
        article["engagement_question"] = None
        article["lead_magnet_keyword"] = None
        manifest["pipeline_version"] = "2.3"
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("pipeline_version" in e for e in errors))
        self.assertTrue(any("engagement_question" in e for e in errors))
        self.assertTrue(any("lead_magnet_keyword" in e for e in errors))

    def test_quick_take_can_include_two_distinct_gifs(self):
        article, manifest = self.inputs()
        image = manifest["assets"][1]
        image.update(kind="gif", url="https://assets.example/second.gif", mime_type="image/gif")
        manifest["visual_plan"].update(gif_count=2, adjustment_reason="两个独立动作分别演示")
        errors, _, metrics = validate_writer_gate(article, manifest)
        self.assertEqual(errors, [])
        self.assertEqual(metrics["gif_count"], 2)

    def test_manifest_upgrade_cannot_bypass_version_consistency(self):
        for article_version in (None, "2.3"):
            with self.subTest(article_version=article_version):
                article, manifest = tiered_fixture()
                if article_version is not None:
                    article["pipeline_version"] = article_version
                manifest["pipeline_version"] = "2.3.1"
                errors, _, metrics = validate_writer_gate(article, manifest)
                self.assertTrue(any("pipeline_version" in error for error in errors))
                self.assertFalse(metrics["writer_gate_passed"])
                with TemporaryDirectory() as directory:
                    manifest["_manifest_dir"] = directory
                    with self.assertRaisesRegex(ValueError, "pipeline_version"):
                        render_article(article, manifest, Path(directory), "production")

    def test_narrative_source_mentions_render_without_false_rejection(self):
        article, manifest = self.inputs()
        article["body"][0]["text"] += "我把这份文档当作参考资料，照着公开步骤核对了一遍。"
        article["engagement_question"] = "你会怎样核对参考信源？"
        manifest["assets"][0]["caption"] = "操作截图与参考资料对应。"
        with TemporaryDirectory() as directory:
            manifest["_manifest_dir"] = directory
            body, _, report = render_article(article, manifest, Path(directory), "production")
            self.assertTrue(report["writer_gate_passed"])
            self.assertIn("当作参考资料", body)
            self.assertEqual(check_output(body, article)["errors"], [])

    def test_default_follow_copy_requires_no_unverified_auto_reply(self):
        article, _ = self.inputs()
        article.pop("follow_prompt")
        footer = render_footer(article)
        self.assertIn("关注「赛博墨拓」", footer)
        self.assertNotIn("后台回复", footer)

    def test_v231_requires_a_gif_even_when_legacy_waiver_is_present(self):
        article, manifest = self.inputs()
        manifest["assets"][0].update(kind="image", url="https://assets.example/first.png", mime_type="image/png")
        manifest["visual_plan"].update(gif_count=0, gif_exception=story_approval())
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertIn("V2.3.1 requires at least one body GIF.", errors)

    def test_v231_bundle_copies_gif_fallback_and_playback_file(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            filenames = {"file": "demo.gif", "static_fallback": "still.png", "playback_file": "sound.webm"}
            for name in filenames.values():
                (source / name).write_bytes(name.encode())
            manifest = {"pipeline_version": "2.3.1", "assets": [{"asset_id": "D01", **filenames}]}
            output = root / "output"
            output.mkdir()
            bundled = bundle_manifest(manifest, source, output)["assets"][0]
            for key, name in filenames.items():
                self.assertEqual((output / bundled[key]).read_bytes(), name.encode())

    def test_v231_layout_validation_requires_article_metadata(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "body.html").write_text("<p>示例正文</p>", encoding="utf-8")
            (root / "manifest.json").write_text(json.dumps({"pipeline_version": "2.3.1", "assets": [], "blocks": []}), encoding="utf-8")
            errors, _ = validate(root / "body.html", root / "manifest.json")
            self.assertTrue(any("requires --article" in error for error in errors))


    def test_v231_chapter_renders_two_line_brand_heading(self):
        article, manifest = self.inputs()
        article["format_policy"] = {"allow_structural_headings": True, "heading_exception_reason": "V2.3.1 叙事标题"}
        article["body"].insert(0, {"block_id": "ch01", "kind": "chapter", "text": "冷静避坑 / 上手前先看清限制"})
        article["word_count_cn"] += len("冷静避坑/上手前先看清限制")
        manifest["word_count_cn"] = article["word_count_cn"]
        manifest["format_policy"] = article["format_policy"]
        manifest["blocks"].insert(0, {"block_id": "ch01", "kind": "chapter", "anchor_text": "冷静避坑"})
        with TemporaryDirectory() as directory:
            manifest["_manifest_dir"] = directory
            body, _, report = render_article(article, manifest, Path(directory), "production")
            self.assertIn("#B8864B", body)
            self.assertIn("#1E5646", body)
            self.assertIn("<br />", body)
            self.assertTrue(report["no_body_captions_verified"])


if __name__ == "__main__":
    unittest.main()
