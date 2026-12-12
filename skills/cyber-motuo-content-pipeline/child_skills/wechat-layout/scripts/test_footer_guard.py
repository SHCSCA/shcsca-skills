"""Regression cases for mixed-model drafts and visible WeChat readback."""
import re
import unittest
from copy import deepcopy

from footer_guard import check_footer_input, render_footer, validate_footer_html
from v231_runtime import check_input, check_output
from test_writer_gate import tiered_fixture


def strip_markers(html):
    return re.sub(r' data-component="[^"]+"', "", html)


class SingleFooter(unittest.TestCase):
    def setUp(self):
        self.article = dict(
            pipeline_version="2.4.0", article_tier="quick_take",
            engagement_question="你的第一关卡在哪？",
            body=[dict(block_id="last", kind="conclusion", text="第一关跑通了。")],
        )

    def test_render_is_repeatable_and_does_not_mutate_body(self):
        original = deepcopy(self.article)
        html = render_footer(self.article)
        self.assertEqual(html, render_footer(self.article))
        self.assertEqual(self.article, original)
        self.assertEqual(html.count('data-component="fixed-follow-hook"'), 1)
        self.assertEqual(html.count(self.article["engagement_question"]), 1)
        self.assertNotIn("【】", html)
        self.assertFalse(check_output(html, self.article)["errors"])

    def test_manual_cta_in_body_stops_with_id_without_deleting_text(self):
        for text in ("点击上方蓝字，关注「赛博墨拓」。", "关\u200b注赛博墨拓，下一期见。",
                     "公众号后台回复【教程】领取资料。", "你的第一关卡在哪?", "欢迎在评论区留言。",
                     "<section data-component='fixed-follow-hook'>互动</section>",
                     "关注<strong>赛博墨拓</strong>。", "赛博墨拓 · 关注不迷路",
                     "随手点个赞、在看、转发三连吧", "谢谢你看我的文章，我们，下次再见。", "作者卡兹克"):
            with self.subTest(text=text):
                self.article["body"][0]["text"] = text
                errors = check_footer_input(self.article, [])
                self.assertTrue(any("last" in err for err in errors))
                self.assertEqual(self.article["body"][0]["text"], text)

    def test_old_footer_asset_is_excluded_even_if_disguised_as_photo(self):
        for key, value in (("file", "old/wechat-follow.png"), ("alt", "统一关注页尾"),
                           ("url", "https://assets.example/wechat%2Dfollow.png")):
            asset = {"asset_id": "tail", "kind": "photo", key: value}
            self.assertTrue(check_footer_input(self.article, [asset]))
            self.assertFalse(check_footer_input(self.article, [{**asset, "embed_in_body": False}]))
        html = '<img alt="关注引导图" src="old.png">' + render_footer(self.article)
        self.assertTrue(validate_footer_html(html, self.article))

    def test_unrelated_questions_and_authored_quotes_preserved(self):
        self.article["body"] = [
            {"kind": "quote", "text": "点击上方蓝字，关注「赛博墨拓」。"},
            {"kind": "paragraph", "text": "为什么你会关注开发成本，而我更关注获客成本？"},
            {"kind": "paragraph", "text": "他提到了「扫码关注」这四个字。"},
            {"kind": "paragraph", "text": "点击按钮即可获取报告。这一步需要关注运营成本。"},
        ]
        self.assertEqual(check_footer_input(self.article, []), [])
        # The layout renders quotes in ordinary paragraphs, which may lose their ids.
        body = "".join('<p data-block-id="n">' + b["text"] + "</p>" for b in self.article["body"])
        full = body + render_footer(self.article)
        self.assertEqual(validate_footer_html(full, self.article), [])
        stripped = strip_markers(full).replace(' data-block-id="n"', "")
        self.assertEqual(validate_footer_html(stripped, self.article, readback=True), [])
        self.assertTrue(validate_footer_html(body + stripped, self.article, readback=True))

    def test_duplicate_reordered_or_nonterminal_cards_fail(self):
        footer = render_footer(self.article)
        start = footer.index('<section data-component="reader-engagement"')
        mid = footer.index('<section data-component="brand-follow-card"')
        end = footer.rindex("</section>")
        card1, card2 = footer[start:mid], footer[mid:end]
        for text in (footer * 2, footer + "<p>尾注</p>", footer + '<img src="another.png">',
                     card1 + footer, footer + card2, footer[:start] + card2 + card1 + footer[end:],
                     footer[:start] + card2 + footer[end:], footer.replace("reader-engagement", "wrong")):
            with self.subTest(text=text[:80]):
                self.assertTrue(check_output(text, self.article)["errors"])
        self.assertFalse(check_output(footer.replace('"', "'"), self.article)["errors"])

    def test_readback_without_attributes_verifies_exact_visible_copy(self):
        stripped = strip_markers(render_footer(self.article)).replace("你的第一关", "<strong>你的</strong>第一关")
        self.assertTrue(validate_footer_html(stripped, self.article))
        self.assertFalse(validate_footer_html("<p>正文</p>" + stripped, self.article, readback=True))
        for html in (stripped * 2, stripped.replace("第一关", "第二关"), stripped + "点击关注",
                     "<p>你的第一关卡在哪？</p>" + stripped, "关注赛博墨拓" + stripped):
            self.assertTrue(validate_footer_html(html, self.article, readback=True))

    def test_unconfirmed_material_never_triggers_redemption(self):
        self.article.update(article_tier="deep_feature", lead_magnet_keyword="实测清单")
        self.assertNotIn("实测清单", render_footer(self.article))
        self.article["lead_magnet_ready"] = "true"
        self.assertTrue(check_footer_input(self.article, []))
        self.assertNotIn("领取", render_footer(self.article))
        self.article["lead_magnet_ready"] = True
        html = render_footer(self.article)
        self.assertEqual(html.count("【实测清单】"), 1)
        self.assertEqual(validate_footer_html(html, self.article), [])
        self.assertTrue(validate_footer_html(html.replace("【实测清单】", ""), self.article))

    def test_repeated_metadata_fails_even_without_multiple_wrappers(self):
        self.article["engagement_question"] *= 2
        self.assertTrue(check_footer_input(self.article, []))
        self.assertTrue(validate_footer_html(render_footer(self.article), self.article))

    def test_no_duplicate_claims_in_follow_prompt(self):
        self.article.update(follow_prompt="关注赛博墨拓，后台回复【清单】领取资料。", lead_magnet_keyword="清单")
        for verified in (True, False):
            self.article["lead_magnet_ready"] = verified
            self.assertTrue(check_footer_input(self.article, []))
            with self.assertRaises(ValueError):
                render_footer(self.article)

    def test_legacy_v233_still_has_a_single_footer_and_optional_quick_keyword(self):
        self.article.update(pipeline_version="2.3.3", follow_prompt="欢迎关注赛博墨拓。")
        footer = render_footer(self.article)
        self.assertFalse(check_output(footer, self.article)["errors"])
        self.assertTrue(check_output(footer * 2, self.article)["errors"])


class StrictReadingTests(unittest.TestCase):
    def setUp(self):
        self.article, self.manifest = tiered_fixture(gifs=2)
        self.article.update(pipeline_version="2.4.0", engagement_question="你最想试什么？")
        self.manifest.update(pipeline_version="2.4.0")
        self.article["writer_skill"]["source_files"].append(
            "skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md"
        )

    def test_reading_limits_are_errors_only_for_v240(self):
        errors, warnings, _ = check_input(self.article, self.manifest)
        self.assertTrue(any("paragraph length" in error for error in errors))
        self.assertTrue(any("Visual gap" in error for error in errors))
        self.assertFalse(warnings)
        self.article["pipeline_version"] = self.manifest["pipeline_version"] = "2.3.3"
        errors, warnings, _ = check_input(self.article, self.manifest)
        self.assertFalse(errors)
        self.assertTrue(warnings)

    def test_chapter_must_have_exactly_two_nonempty_lines(self):
        self.article["article_archetype"] = "tool_sharing"
        self.article["body"] = [
            {"kind": "chapter", "block_id": str(i), "text": line}
            for i, line in enumerate(["怎么开始 / 先选问题", "解决方法 / 具体操作", "冷静避坑 / 能力边界"])
        ]
        self.assertEqual(check_input(self.article, self.manifest)[0], [])
        for invalid in ("单行", " / 缺上句", "缺下句 / ", "第一 / 第二 / 第三"):
            self.article["body"][0]["text"] = invalid
            self.assertTrue(any("two-line" in err for err in check_input(self.article, self.manifest)[0]))


if __name__ == "__main__":
    unittest.main()
