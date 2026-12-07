"""Connect the supplied V2.3.1 checks to the existing input and layout contracts."""
from __future__ import annotations

import html
import re
from pathlib import Path

from v231_stability_checks import (
    validate_brand_name,
    validate_no_body_captions,
    validate_footer_contract,
    validate_reading_rhythm,
    validate_visual_mix,
)

BODY_KINDS = {"image", "chart", "gif", "text_card", "photo", "screenshot", "data_chart"}


SUPPORTED_VERSIONS = {"2.3.1", "2.3.2", "2.3.3"}


def enabled(article):
    return isinstance(article, dict) and article.get("pipeline_version") in SUPPORTED_VERSIONS


def check_input(article, manifest):
    """Check actual embedded assets and the final paragraph/asset reading order."""
    assets = [
        asset for asset in manifest.get("assets", [])
        if asset.get("kind") in BODY_KINDS
        and asset.get("embed_in_body") is not False
        and not asset.get("is_placeholder")
        and (asset.get("file") or asset.get("url"))
    ]
    mix = validate_visual_mix(assets)
    errors = list(mix["errors"]) + list(mix["warnings"])
    warnings = []
    if manifest.get("pipeline_version") != article.get("pipeline_version"):
        errors.append("Manifest pipeline_version does not match article input.")
    gif_total = sum(1 for asset in assets if asset.get("kind") == "gif")
    if article.get("pipeline_version") == "2.3.3":
        if gif_total < 2:
            errors.append("V2.3.3 requires at least two body GIFs (no 0-GIF waiver).")
    elif gif_total < 1:
        errors.append("V2.3.1 requires at least one body GIF.")
    text = "\n".join(str(value or "") for value in (
        [article.get("title", ""), article.get("summary", ""),
         article.get("engagement_question", ""), article.get("follow_prompt", "")]
        + [str(block.get("text", "")) for block in article.get("body", [])]
        + [str(asset.get(key, "")) for asset in assets for key in ("alt", "caption")]
    ))
    errors.extend(validate_brand_name(text))
    quick_take_optional_kw = (
        article.get("pipeline_version") == "2.3.3"
        and article.get("article_tier") == "quick_take"
    )
    eq_val = article.get("engagement_question")
    if not isinstance(eq_val, str) or not eq_val.strip():
        errors.append("V2.3.1 requires non-empty engagement_question text.")
    kw_val = article.get("lead_magnet_keyword")
    if quick_take_optional_kw:
        if kw_val is not None and not isinstance(kw_val, str):
            errors.append("lead_magnet_keyword must be text when provided.")
    else:
        if not isinstance(kw_val, str) or not kw_val.strip():
            errors.append("V2.3.1 requires non-empty lead_magnet_keyword text.")
    if "follow_prompt" in article and not isinstance(article["follow_prompt"], str):
        errors.append("follow_prompt must be text.")
    required_sample = "skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md"
    if required_sample not in article.get("writer_skill", {}).get("source_files", []):
        errors.append("V2.3.1 requires the Cyber Motuo gold sample loading record.")
    blocks = article.get("body", [])
    chapter_text = "\n".join(str(b.get("text", "")) for b in blocks if b.get("kind") == "chapter")
    structured = article.get("article_archetype") in {"tool_sharing", "product_experience", "methodology_sharing"}
    if structured and not 3 <= sum(b.get("kind") == "chapter" for b in blocks) <= 4:
        errors.append("V2.3.1 tool and workflow articles require 3–4 narrative headings.")
    needs_limits = article.get("article_archetype") in {"tool_sharing", "product_experience"} or article.get("new_product_analysis") is True
    if needs_limits and not any(word in chapter_text for word in ("冷静避坑", "当前局限", "上手边界")):
        errors.append("V2.3.1 requires a current-limitations section.")
    ordered = []
    for block in blocks:
        placed = [a for a in assets if a.get("placement", {}).get("anchor_block_id") == block.get("block_id")]
        if any(a.get("placement", {}).get("position") == "before" for a in placed):
            ordered.append({"type": "visual"})
        ordered.append({"type": "chapter" if block.get("kind") == "chapter" else "paragraph", "text": block.get("text", "")})
        if any(a.get("placement", {}).get("position", "after") == "after" for a in placed):
            ordered.append({"type": "visual"})
    rhythm = validate_reading_rhythm(ordered)
    errors.extend(rhythm["errors"])
    warnings.extend(rhythm["warnings"])
    ratio = sum(a.get("kind") == "text_card" for a in assets) / max(1, len(assets))
    return errors, warnings, {"text_card_ratio": round(ratio, 4), "v231_checks_enabled": True}


def render_footer(article):
    """Use the supplied two-part footer and allow the real delivery route in its copy."""
    source = (Path(__file__).parent.parent / "templates/wechat-components.html").read_text(encoding="utf-8")
    start = source.index('<section data-component="fixed-follow-hook"')
    end = source.rindex("</article>") if "</article>" in source else len(source)
    footer = source[start:end].strip()
    follow_prompt = article.get("follow_prompt") or "点击文章顶部的公众号名称，关注「赛博墨拓」并点亮星标，继续一起折腾真实的 AI 工作流。"
    footer = re.sub(
        r"(<p\b[^>]*>)(\s*点击上方蓝字[\s\S]*?)(</p>)",
        lambda m: m[1] + html.escape(follow_prompt) + m[3],
        footer,
        count=1,
    )
    kw_clean = str(article.get("lead_magnet_keyword") or "").strip()
    for key, value in {
        "ENGAGEMENT_TITLE": article.get("engagement_title", "聊聊你的真实场景"),
        "ENGAGEMENT_QUESTION": article.get("engagement_question", ""),
        "LEAD_MAGNET_KEYWORD": kw_clean,
    }.items():
        footer = footer.replace("{{" + key + "}}", html.escape(value))
    return footer


def check_output(html_text, article):
    checked = validate_footer_contract(html_text, article)
    checked["errors"].extend(validate_brand_name(html_text))
    checked["errors"].extend(validate_no_body_captions(html_text))
    return checked
