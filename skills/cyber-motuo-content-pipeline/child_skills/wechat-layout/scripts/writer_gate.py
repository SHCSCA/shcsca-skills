"""Khazix Writer production gate shared by the WeChat renderer and validator."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit
import v231_runtime
import media_checks
from format_rules import check_format, FORMATS

REQUIRED_FILES = {
    "skills/khazix-writer/SKILL.md",
    "skills/khazix-writer/references/content_methodology.md",
    "skills/khazix-writer/references/style_examples.md",
}
ARCHETYPES = {"investigation_experiment", "product_experience", "phenomenon_analysis", "tool_sharing", "methodology_sharing"}

KHAZIX_L1_BANNED_PHRASES = (
    "说白了", "意味着什么", "这意味着", "本质上", "换句话说", "不可否认",
    "综上所述", "总的来说", "值得注意的是", "不难发现", "让我们来看看",
    "让我们拭目以待", "赋能", "抓手",
)


@dataclass(frozen=True)
class TierRule:
    word_range: tuple[int, int]
    visual_range: tuple[int, int]
    gif_targets: tuple[int, int]


TIER_RULES = {
    "deep_feature": TierRule((3000, 4500), (10, 15), (1, 2)),
    "quick_take": TierRule((1200, 1800), (4, 8), (1, 1)),
    "legacy_long": TierRule((4000, 8000), (15, 22), (1, 4)),
}
COVER_PLAYBOOKS = {f"C{number}" for number in range(1, 6)}
HEADLINE_PLAYBOOKS = {f"H{number}" for number in range(1, 6)}


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def check_khazix_l1_rules(blocks):
    violations = []
    for block in blocks:
        text = str(block.get("text", ""))
        label = block.get("block_id", "<missing-id>")
        for phrase in KHAZIX_L1_BANNED_PHRASES:
            if phrase in text:
                violations.append(f"{label}: banned phrase {phrase!r}.")
        for pattern, name in ((r"[：:]", "colon"), (r"—", "em dash"), (r'[“”"]', "double quote")):
            if re.search(pattern, text):
                violations.append(f"{label}: banned {name}.")
    return violations


def is_gif_resource(asset):
    if asset.get("mime_type") != "image/gif":
        return False
    for key in ("file", "url"):
        value = asset.get(key)
        if not has_text(value):
            continue
        try:
            parsed = urlsplit(value)
        except ValueError:
            continue
        if parsed.path.lower().endswith(".gif") or ("wx_fmt", "gif") in parse_qsl(parsed.query.lower()):
            return True
    return False


def countable_body_assets(manifest):
    return [
        asset for asset in manifest.get("assets", [])
        if asset.get("kind") in ("image", "chart", "gif", "text_card", "photo", "screenshot", "data_chart")
        and asset.get("embed_in_body") is not False
        and asset.get("is_placeholder") is not True
        and (has_text(asset.get("file")) or has_text(asset.get("url")))
    ]


def approved_gif_exception(record, article_id):
    return (
        isinstance(record, dict)
        and has_text(article_id)
        and record.get("article_id") == article_id
        and record.get("pure_narrative") is True
        and record.get("approved_by_user") is True
        and has_text(record.get("reason"))
        and has_text(record.get("approval_ref"))
    )


def measured_word_count(article):
    text = "".join(str(b.get("text", "")) for b in article.get("body", []))
    return len(re.sub(r"\s+", "", text))

def validate_writer_gate(article, manifest=None):
    errors, warnings = [], []
    actual = measured_word_count(article)
    metrics = {"measured_word_count": actual, "declared_word_count": article.get("word_count_cn")}
    if article.get("production_status") == "demo_fixture":
        warnings.append("Demo fixture: Writer Gate intentionally not executed.")
        metrics["writer_gate_passed"] = False
        return errors, warnings, metrics
    writer = article.get("writer_skill", {})
    if writer.get("name") != "khazix-writer":
        errors.append("writer_skill.name must be khazix-writer.")
    if writer.get("loaded") is not True:
        errors.append("Khazix Writer must be explicitly loaded.")
    missing = sorted(REQUIRED_FILES - set(writer.get("source_files", [])))
    if missing:
        errors.append("Khazix Writer files not loaded: " + ", ".join(missing))
    qa = article.get("writer_qa", {})
    for level in ("L1", "L2", "L3", "L4"):
        if qa.get(level) != "pass":
            errors.append(f"Khazix Writer {level} must be pass.")
    if article.get("article_archetype") not in ARCHETYPES:
        errors.append("article_archetype must be one of the five Khazix Writer archetypes.")
    errors.extend(check_khazix_l1_rules(article.get("body", [])))
    explicit_tier = "article_tier" in article
    version = article.get("pipeline_version")
    modern = version in ("2.3.3", *media_checks.CURRENT)
    if version in media_checks.CURRENT:
        errors.extend(media_checks.validate_contract(article, manifest))
    elif version not in (None, "2.3", "2.3.1", "2.3.2", "2.3.3"):
        errors.append("Unsupported pipeline_version. Use 3.0.0 for new work.")
    tier = article.get("article_tier", "legacy_long")
    if modern and tier not in ("deep_feature", "quick_take"):
        errors.append(f"V{version} article_tier must be deep_feature or quick_take.")
        metrics["writer_gate_passed"] = False
        return errors, warnings, metrics
    if not isinstance(tier, str) or tier not in TIER_RULES:
        errors.append("article_tier must be deep_feature, quick_take or legacy_long.")
        metrics["writer_gate_passed"] = False
        return errors, warnings, metrics
    metrics["article_tier"] = tier
    rule = TIER_RULES[tier]
    v3 = version == media_checks.VERSION
    if v3:
        errors.extend(check_format(article, manifest))
        fmt = article.get("format_type")
        if isinstance(fmt, str) and fmt in FORMATS:
            rule = TierRule(*FORMATS[fmt], (2, 3))
            metrics.update(format_type=fmt, column=article.get("column"), evidence_mode=article.get("evidence_mode"))
    for key, values in (
        ("source_level", {"L1", "L2"}),
        ("cover_playbook", COVER_PLAYBOOKS),
        ("headline_playbook", HEADLINE_PLAYBOOKS),
    ):
        if explicit_tier or key in article:
            value = article.get(key)
            if not isinstance(value, str) or value not in values:
                errors.append(f"{key} must be one of: {', '.join(sorted(values))}.")
    declared = article.get("word_count_cn")
    if not isinstance(declared, int) or declared < 0:
        errors.append("word_count_cn must be a non-negative integer.")
    elif abs(declared - actual) > max(50, int(actual * 0.02)):
        errors.append(f"word_count_cn {declared} differs from measured body length {actual}.")
    exception = article.get("short_form_exception", {})
    approved_short = (
        tier == "legacy_long" and exception.get("approved_by_user") is True
        and has_text(exception.get("reason"))
    )
    min_words, max_words = rule.word_range
    if v3 and not min_words <= actual <= max_words:
        policy = article.get("format_policy")
        if isinstance(policy, dict) and has_text(policy.get("length_reason")) and actual > 0:
            warnings.append(f"Length exception: {actual}, {policy['length_reason']}")
            approved_short = True
    if not min_words <= actual <= max_words and not approved_short:
        errors.append(f"{article.get('format_type') if v3 else tier} body must be {min_words}–{max_words} characters; measured {actual}.")
    policy = article.get("format_policy") if isinstance(article.get("format_policy"), dict) else {}
    chapters = [b.get("block_id") for b in article.get("body", []) if b.get("kind") == "chapter"]
    if chapters and policy.get("allow_structural_headings") is not True:
        errors.append("Structural chapter headings are disabled by default: " + ", ".join(chapters))
    if policy.get("allow_structural_headings") is True and not policy.get("heading_exception_reason"):
        errors.append("Structural headings require format_policy.heading_exception_reason.")
    if manifest is not None:
        for key in (
            "writer_skill", "writer_qa", "word_count_cn", "article_archetype", "format_policy",
            "article_tier", "source_level", "cover_playbook", "headline_playbook",
        ):
            if manifest.get(key) != article.get(key):
                errors.append(f"Manifest {key} does not match article input.")
        if explicit_tier or "cover_playbook" in article:
            for cover in manifest.get("assets", []):
                if cover.get("kind") == "cover" and cover.get("is_placeholder") is not True:
                    short_title = cover.get("cover_short_title")
                    if not has_text(short_title) or not 2 <= len("".join(short_title.split())) <= 8:
                        errors.append(f"{cover.get('asset_id')}: cover_short_title must be 2–8 characters.")
        body_assets = countable_body_assets(manifest)
        gifs = []
        for asset in body_assets:
            if asset["kind"] != "gif":
                continue
            if is_gif_resource(asset):
                gifs.append(asset)
            else:
                errors.append(f"{asset.get('asset_id')}: invalid GIF resource in body.")
        plan = manifest.get("visual_plan", {})
        article_id = article.get("article_id")
        waiver = (
            not modern
            and not gifs and manifest.get("article_id") == article_id
            and approved_gif_exception(plan.get("gif_exception"), article_id)
        )
        metrics.update({
            "body_visual_count": len(body_assets),
            "gif_count": len(gifs),
            "gif_exception_applied": waiver,
        })
        if waiver:
            metrics["gif_exception_reason"] = plan["gif_exception"]["reason"]
        if plan.get("body_visual_count") != len(body_assets):
            errors.append("visual_plan.body_visual_count mismatch.")
        if plan.get("gif_count") != len(gifs):
            errors.append("visual_plan.gif_count mismatch.")
        if not modern and not gifs and not waiver:
            errors.append("Production article requires at least one body GIF or a recorded user-approved pure narrative exception.")
        reason = plan.get("adjustment_reason")
        min_visuals, max_visuals = rule.visual_range
        if not min_visuals <= len(body_assets) <= max_visuals and not has_text(reason):
            errors.append(f"Visual count outside {min_visuals}–{max_visuals} requires adjustment_reason.")
        min_gifs, max_gifs = rule.gif_targets
        if modern:
            min_gifs = max(min_gifs, 2)
            max_gifs = max(max_gifs, 3 if tier == "deep_feature" else 2)
        elif tier == "deep_feature" and article.get("article_archetype") in ("product_experience", "tool_sharing"):
            max_gifs = 3
        if gifs and not min_gifs <= len(gifs) <= max_gifs and not has_text(reason):
            errors.append(f"GIF count outside {min_gifs}–{max_gifs} requires adjustment_reason.")
    if manifest is not None and (v231_runtime.enabled(article) or v231_runtime.enabled(manifest)):
        if v231_runtime.enabled(article):
            v_errs, v_warns, v_metrics = v231_runtime.check_input(article, manifest)
            errors.extend(v_errs)
            warnings.extend(v_warns)
            metrics.update(v_metrics)
        elif article.get("pipeline_version") != manifest.get("pipeline_version"):
            errors.append("Manifest pipeline_version does not match article input.")
    metrics["writer_gate_passed"] = not errors
    return errors, warnings, metrics
