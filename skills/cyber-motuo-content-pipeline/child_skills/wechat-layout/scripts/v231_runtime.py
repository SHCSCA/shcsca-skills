"""WeChat layout, heading, reader and single-footer contracts."""
from __future__ import annotations

from footer_guard import check_footer_input, render_footer

from v231_stability_checks import (
    validate_brand_name,
    validate_no_body_captions,
    validate_footer_contract,
    validate_reading_rhythm,
    validate_visual_mix,
)

BODY_KINDS = {"image", "chart", "gif", "text_card", "photo", "screenshot", "data_chart"}


SUPPORTED_VERSIONS = {"2.3.1", "2.3.2", "2.3.3", "2.4.0", "3.0.0"}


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
    errors.extend(check_footer_input(article, manifest.get("assets", [])))
    version = article.get("pipeline_version")
    strict = version in ("2.4.0", "3.0.0")
    if manifest.get("pipeline_version") != article.get("pipeline_version"):
        errors.append("Manifest pipeline_version does not match article input.")
    gif_total = sum(1 for asset in assets if asset.get("kind") == "gif")
    if version in ("2.3.3", "2.4.0", "3.0.0"):
        if gif_total < 2:
            errors.append(f"V{version} requires at least two body GIFs (no 0-GIF waiver).")
    elif gif_total < 1:
        errors.append(f"V{version} requires at least one body GIF.")
    text = "\n".join(str(value or "") for value in (
        [article.get("title", ""), article.get("summary", ""),
         article.get("engagement_question", ""), article.get("follow_prompt", "")]
        + [str(block.get("text", "")) for block in article.get("body", [])]
        + [str(asset.get(key, "")) for asset in assets for key in ("alt", "caption")]
    ))
    errors.extend(validate_brand_name(text))
    quick_take_optional_kw = (
        version in ("2.3.3", "2.4.0", "3.0.0")
        and article.get("article_tier") == "quick_take"
    )
    eq_val = article.get("engagement_question")
    if not isinstance(eq_val, str) or not eq_val.strip():
        errors.append(f"V{version} requires non-empty engagement_question text.")
    kw_val = article.get("lead_magnet_keyword")
    if quick_take_optional_kw or version == "3.0.0":
        if kw_val is not None and not isinstance(kw_val, str):
            errors.append("lead_magnet_keyword must be text when provided.")
    else:
        if not isinstance(kw_val, str) or not kw_val.strip():
            errors.append(f"V{version} requires non-empty lead_magnet_keyword text.")
    if "follow_prompt" in article and not isinstance(article["follow_prompt"], str):
        errors.append("follow_prompt must be text.")
    required_sample = "skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md"
    if required_sample not in article.get("writer_skill", {}).get("source_files", []):
        errors.append(f"V{version} requires the Cyber Motuo gold sample loading record.")
    blocks = article.get("body", [])
    chapter_text = "\n".join(str(b.get("text", "")) for b in blocks if b.get("kind") == "chapter")
    structured = article.get("article_archetype") in {"tool_sharing", "product_experience", "methodology_sharing"}
    if structured and not 3 <= sum(b.get("kind") == "chapter" for b in blocks) <= 4:
        errors.append(f"V{version} tool and workflow articles require 3–4 narrative headings.")
    if strict and structured:
        for block in blocks:
            if block.get("kind") == "chapter":
                lines = str(block.get("text", "")).split(" / ")
                if len(lines) != 2 or not all(line.strip() and len(line.splitlines()) == 1 for line in lines):
                    errors.append(f"{block.get('block_id')}: expected a two-line chapter in the form 主标题 / 副标题.")
    needs_limits = article.get("article_archetype") in {"tool_sharing", "product_experience"} or article.get("new_product_analysis") is True
    if needs_limits and not any(word in chapter_text for word in ("冷静避坑", "当前局限", "上手边界")):
        errors.append(f"V{version} requires a current-limitations section.")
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
    (errors if strict else warnings).extend(rhythm["warnings"])
    ratio = sum(a.get("kind") == "text_card" for a in assets) / max(1, len(assets))
    return errors, warnings, {"text_card_ratio": round(ratio, 4), "v231_checks_enabled": True}


def check_output(html_text, article):
    checked = validate_footer_contract(html_text, article)
    checked["errors"].extend(validate_brand_name(html_text))
    checked["errors"].extend(validate_no_body_captions(html_text))
    return checked
