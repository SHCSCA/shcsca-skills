import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from render_wechat_article import build_standalone_preview, render_article
from test_v232_upgrades import TINY_PNG
from v231_stability_checks import WRONG_BRAND_TYPO
from test_writer_gate import tiered_fixture, story_approval
from writer_gate import validate_writer_gate
from v231_runtime import check_output, render_footer

SAMPLE = "skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md"


class V233UpgradeTests(unittest.TestCase):
    def make_v233(self, tier="quick_take", gif_count=2, keyword=""):
        article, manifest = tiered_fixture(tier=tier)
        article.update(
            pipeline_version="2.3.3",
            engagement_question="你今天最想实测哪一条工作流？",
            lead_magnet_keyword=keyword,
            follow_prompt="关注「赛博墨拓」并点亮星标，持续追踪真实 AI 实战。",
        )
        article["writer_skill"]["source_files"].append(SAMPLE)
        manifest["pipeline_version"] = "2.3.3"
        # Ensure requested number of GIF assets in body
        for idx in range(gif_count):
            manifest["assets"][idx].update(
                kind="gif",
                url=f"https://assets.example/demo_{idx + 1}.gif",
                mime_type="image/gif",
            )
        manifest["visual_plan"]["gif_count"] = gif_count
        return article, manifest

    def test_v233_quick_take_allows_empty_keyword_with_two_gifs(self):
        article, manifest = self.make_v233(tier="quick_take", gif_count=2, keyword="")
        errors, _, metrics = validate_writer_gate(article, manifest)
        self.assertEqual(errors, [])
        self.assertEqual(metrics["gif_count"], 2)
        footer = render_footer(article)
        self.assertIn('data-component="reader-engagement"', footer)
        self.assertIn('data-component="brand-follow-card"', footer)
        self.assertNotIn("【】", footer)
        self.assertEqual(check_output(footer, article)["errors"], [])

    def test_v233_deep_feature_still_requires_keyword(self):
        article, manifest = self.make_v233(tier="deep_feature", gif_count=2, keyword="")
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("lead_magnet_keyword" in e for e in errors))

    def test_v233_blocks_single_gif(self):
        article, manifest = self.make_v233(tier="quick_take", gif_count=1, keyword="")
        errors, _, _ = validate_writer_gate(article, manifest)
        self.assertTrue(any("at least two body GIFs" in e for e in errors))

    def test_v233_disallows_zero_gif_waiver(self):
        article, manifest = self.make_v233(tier="quick_take", gif_count=0, keyword="")
        manifest["assets"][0].update(kind="image", url="https://assets.example/still.png", mime_type="image/png")
        manifest["visual_plan"].update(gif_count=0, gif_exception=story_approval())
        errors, _, metrics = validate_writer_gate(article, manifest)
        self.assertFalse(metrics["gif_exception_applied"])
        self.assertTrue(any("at least two body GIFs" in e for e in errors))


    def test_current_version_requires_an_explicit_supported_tier(self):
        for tier in (None, "legacy_long"):
            with self.subTest(tier=tier):
                article, manifest = self.make_v233()
                if tier is None:
                    article.pop("article_tier")
                else:
                    article["article_tier"] = tier
                errors, _, _ = validate_writer_gate(article, manifest)
                self.assertIn("V2.3.3 article_tier must be deep_feature or quick_take.", errors)

    def test_readiness_requires_each_gif_and_rendered_output_to_pass(self):
        article, manifest = self.make_v233()
        with TemporaryDirectory() as directory:
            manifest["_manifest_dir"] = directory
            manifest["assets"][0]["preview_result"] = {"gif_mobile_playback_confirmed": True}
            _, _, report = render_article(article, manifest, Path(directory), "production")
            self.assertFalse(report["wechat_ready"])
            manifest["assets"][1]["preview_result"] = {"gif_mobile_playback_confirmed": True}
            _, _, report = render_article(article, manifest, Path(directory), "production")
            self.assertTrue(report["wechat_ready"])
            article["engagement_title"] = WRONG_BRAND_TYPO
            _, _, report = render_article(article, manifest, Path(directory), "production")
            self.assertTrue(report["v231_output_errors"])
            self.assertFalse(report["wechat_ready"])

    def test_standalone_uses_local_asset_when_online_url_is_available(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "local.png").write_bytes(TINY_PNG)
            asset = {"asset_id": "A", "file": "local.png", "url": "https://assets.example/remote.png"}
            preview = '<section data-asset-id="A"><img src="https://assets.example/remote.png" /></section>'
            rendered = build_standalone_preview(preview, {"assets": [asset]}, root)
            self.assertIn('src="data:image/png;base64,', rendered)
            self.assertNotIn(asset["url"], rendered)


if __name__ == "__main__":
    unittest.main()
