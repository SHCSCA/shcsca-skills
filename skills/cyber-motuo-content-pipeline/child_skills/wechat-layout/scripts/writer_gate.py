"""Khazix Writer production gate shared by the WeChat renderer and validator."""
from __future__ import annotations
import re

REQUIRED_FILES = {
    "skills/khazix-writer/SKILL.md",
    "skills/khazix-writer/references/content_methodology.md",
    "skills/khazix-writer/references/style_examples.md",
}
ARCHETYPES = {"investigation_experiment", "product_experience", "phenomenon_analysis", "tool_sharing", "methodology_sharing"}

def measured_word_count(article):
    text = "".join(str(b.get("text", "")) for b in article.get("body", []))
    return len(re.sub(r"\\s+", "", text))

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
    declared = article.get("word_count_cn")
    if not isinstance(declared, int) or declared < 0:
        errors.append("word_count_cn must be a non-negative integer.")
    elif abs(declared - actual) > max(50, int(actual * 0.02)):
        errors.append(f"word_count_cn {declared} differs from measured body length {actual}.")
    exception = article.get("short_form_exception", {})
    approved_short = exception.get("approved_by_user") is True and bool(exception.get("reason"))
    if not 4000 <= actual <= 8000 and not approved_short:
        errors.append(f"Standard long-form body must be 4000–8000 characters; measured {actual}.")
    policy = article.get("format_policy", {})
    chapters = [b.get("block_id") for b in article.get("body", []) if b.get("kind") == "chapter"]
    if chapters and policy.get("allow_structural_headings") is not True:
        errors.append("Structural chapter headings are disabled by default: " + ", ".join(chapters))
    if policy.get("allow_structural_headings") is True and not policy.get("heading_exception_reason"):
        errors.append("Structural headings require format_policy.heading_exception_reason.")
    if manifest is not None:
        for key in ("writer_skill", "writer_qa", "word_count_cn", "article_archetype", "format_policy"):
            if manifest.get(key) != article.get(key):
                errors.append(f"Manifest {key} does not match article input.")
        body_assets = [a for a in manifest.get("assets", []) if a.get("kind") != "cover" and a.get("embed_in_body") is not False]
        gifs = [a for a in body_assets if a.get("kind") == "gif"]
        plan = manifest.get("visual_plan", {})
        metrics.update({"body_visual_count": len(body_assets), "gif_count": len(gifs)})
        if plan.get("body_visual_count") != len(body_assets):
            errors.append("visual_plan.body_visual_count mismatch.")
        if plan.get("gif_count") != len(gifs):
            errors.append("visual_plan.gif_count mismatch.")
        if not gifs:
            errors.append("Production article requires at least one body GIF.")
        reason = plan.get("adjustment_reason", "")
        if not 15 <= len(body_assets) <= 22 and not reason:
            errors.append("Visual count outside 15–22 requires adjustment_reason.")
        if not 2 <= len(gifs) <= 4 and not reason:
            errors.append("GIF count outside 2–4 requires adjustment_reason.")
    metrics["writer_gate_passed"] = not errors
    return errors, warnings, metrics
