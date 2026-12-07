#!/usr/bin/env python3
"""Unit tests for v231_stability_checks.py."""

import unittest

from v231_stability_checks import (
    CORRECT_BRAND,
    WRONG_BRAND_TYPO,
    validate_brand_name,
    validate_no_body_captions,
    validate_footer_contract,
    validate_reading_rhythm,
    validate_visual_mix,
)


class TestV231StabilityChecks(unittest.TestCase):
    def test_visual_mix_passes_when_balanced(self) -> None:
        assets = [
            {"kind": "text_card", "embedded": True},
            {"kind": "text_card", "embedded": True},
            {"kind": "photo", "embedded": True},
            {"kind": "data_chart", "embedded": True},
            {"kind": "gif", "embedded": True},
        ]
        res = validate_visual_mix(assets)
        self.assertEqual(res["warnings"], [])

    def test_visual_mix_warns_when_text_cards_dominate(self) -> None:
        assets = [{"kind": "text_card", "embedded": True} for _ in range(4)] + [
            {"kind": "gif", "embedded": True}
        ]
        res = validate_visual_mix(assets)
        self.assertEqual(len(res["warnings"]), 1)

    def test_footer_contract_blocks_references_and_missing_fields(self) -> None:
        bad = validate_footer_contract('<section data-component="references">参考信源</section>', {})
        self.assertEqual(len(bad["errors"]), 4)

        good = validate_footer_contract(
            '<section data-component="fixed-follow-hook">OK</section>',
            {"engagement_question": "你最想测哪个场景", "lead_magnet_keyword": "音轨工作流"},
        )
        self.assertEqual(good["errors"], [])

    def test_reading_rhythm_warns_on_wall_and_gap(self) -> None:
        blocks = [
            {"type": "paragraph", "text": "测" * 160},
            {"type": "paragraph", "text": "试" * 180},
            {"type": "paragraph", "text": "文" * 180},
        ]
        res = validate_reading_rhythm(blocks)
        self.assertTrue(any("paragraph length" in w for w in res["warnings"]))
        self.assertTrue(any("Visual gap" in w for w in res["warnings"]))

    def test_sources_sections_are_detected_from_markup(self) -> None:
        meta = {"engagement_question": "你想测哪个场景", "lead_magnet_keyword": "工作流"}
        footer = '<section data-component="fixed-follow-hook">OK</section>'
        for section in (
            "<section data-component='references'>链接</section>",
            '<section data-component="sources">链接</section>',
            '<h2>参考<strong>资料</strong>：</h2><p>链接</p>',
            '<p><strong>参考信源</strong></p><p>链接</p>',
        ):
            with self.subTest(section=section):
                errors = validate_footer_contract(section + footer, meta)["errors"]
                self.assertEqual(len(errors), 1)
                self.assertIn("references/sources block", errors[0])

    def test_brand_name_guard(self) -> None:
        self.assertEqual(validate_brand_name(f"欢迎关注{CORRECT_BRAND}"), [])
        self.assertEqual(len(validate_brand_name(f"欢迎关注{WRONG_BRAND_TYPO}")), 1)


    def test_no_body_captions_blocks_gray_caption(self) -> None:
        bad = '<section data-asset-id="A01"><img src="a.png" alt="a" /><p style="color:#888;">灰色图注</p></section>'
        good = '<section data-asset-id="A01"><img src="a.png" alt="a" /></section>'
        self.assertTrue(any("A01" in e for e in validate_no_body_captions(bad)))
        self.assertEqual(validate_no_body_captions(good), [])


if __name__ == "__main__":
    unittest.main()
