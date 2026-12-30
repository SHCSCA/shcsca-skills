"""Editorial format is independent of the placement metadata used for distribution."""
VERSION = "3.0.0"
COLUMNS = ("AI 前沿解读", "AI 深度实测", "AI 工具与教程", "AI 商业探索", "AI 电商实战")
FORMATS = {
    # words, visible editorial assets
    "breaking_news": ((800, 1500), (5, 8)),
    "launch": ((1500, 2500), (7, 12)),
    "analysis": ((2500, 4500), (10, 16)),
    "review": ((2500, 6000), (12, 22)),
    "tutorial": ((1200, 3500), (8, 18)),
    "business": ((2000, 4000), (8, 15)),
    "tool": ((800, 1800), (5, 10)),
}
EVIDENCE = ("author_test", "assistant_test", "public_source", "mixed")


def cover_error(cover, article, manifest, editorial=None):
    """Scene is opt-in per V3 dual-cover asset. An omitted title is never an opt-in."""
    mode = cover.get("cover_text_mode", "short")
    title = cover.get("cover_short_title")
    if mode == "scene":
        if article.get("pipeline_version") != VERSION or title != "":
            return "场景封面仅支持新版，cover_short_title 必须显式填空字符串。"
    elif mode == "short":
        if not isinstance(title, str) or not 2 <= len("".join(title.split())) <= 8:
            return "cover_short_title 需要 2–8 字的短标题。"
    else:
        return "cover_text_mode 仅可选 short 或 scene。"
    for item in (article, manifest, editorial or {}):
        if item.get("cover_text_mode", mode) != mode:
            return "cover_text_mode 与封面记录不匹配。"
    if "cover_short_title" in article and article["cover_short_title"] != title:
        return "文章 cover_short_title 与双封短字不匹配。"
    if editorial and mode == "scene" and editorial.get("short_title") != "":
        return "场景封面的 editorial.short_title 应为空字符串。"
    return ""


def check_format(a, m):
    errors = []
    for key, choices in (("column", COLUMNS), ("format_type", tuple(FORMATS)), ("evidence_mode", EVIDENCE)):
        if a.get(key) not in choices:
            errors.append(f"{key} must be one of {', '.join(choices)}.")
        if m is not None and a.get(key) != m.get(key):
            errors.append(f"Manifest {key} does not match the article.")
    source = a.get("evidence_mode")
    if source == "public_source" and a.get("source_level") != "L2":
        errors.append("Public evidence must be L2.")
    if source in ("author_test", "assistant_test", "mixed") and a.get("source_level") != "L1":
        errors.append("Test records must be marked L1 and identify the actual tester.")
    if (a.get("column") == COLUMNS[1] or a.get("format_type") == "review" or
            a.get("article_archetype") in ("investigation_experiment", "product_experience")):
        if source == "public_source" or a.get("source_level") != "L1":
            errors.append("Original testing requires independent execution evidence.")
    if not isinstance(a.get("format_policy"), dict):
        errors.append("Missing format_policy object.")
    if a.get("lead_magnet_ready") is True and not str(a.get("redemption_evidence") or "").strip():
        errors.append("Delivery claims require a verified redemption_evidence reference.")
    return errors
