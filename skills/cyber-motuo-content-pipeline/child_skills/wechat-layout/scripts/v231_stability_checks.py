#!/usr/bin/env python3
"""V2.3.1 cross-model stability guardrails for cyber-motuo-content-pipeline.

Plug into `validate_wechat_layout.py` and `writer_gate.py`:
1. Visual diversity check (pure text_card <= 50% of countable body assets).
2. Fixed footer contract (no `references` block in WeChat HTML; required engagement_question & lead_magnet_keyword).
3. Mobile reading rhythm check (single paragraph <= 140 chars; text gap between visuals <= 500 chars).
4. Brand name typo guard (blocks accidental wrong character in 「赛博墨拓」).
"""

from __future__ import annotations

from html.parser import HTMLParser
from typing import Any, Mapping, Sequence

CORRECT_BRAND = "赛博墨拓"
WRONG_BRAND_TYPO = "赛博墨" + "脱"


class _SourcesSectionParser(HTMLParser):
    """Identify explicit source components or standalone source headings."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found = False
        self.headings = []

    def handle_starttag(self, tag, attrs):
        if dict(attrs).get("data-component", "").lower() in {"references", "sources"}:
            self.found = True
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6", "p", "strong", "b"}:
            self.headings.append((tag, []))

    def handle_data(self, data):
        for _, chunks in self.headings:
            chunks.append(data)

    def handle_endtag(self, tag):
        for index in range(len(self.headings) - 1, -1, -1):
            if self.headings[index][0] == tag:
                _, chunks = self.headings.pop(index)
                title = "".join("".join(chunks).split()).rstrip(":：").lower()
                if title in {"参考资料", "参考信源", "参考来源", "参考文献", "references", "sources"}:
                    self.found = True
                break


def validate_visual_mix(body_assets: Sequence[Mapping[str, Any]], max_text_card_ratio: float = 0.50) -> dict[str, list[str]]:
    """Ensure pure text cards do not exceed 50% of countable body assets."""
    errors: list[str] = []
    warnings: list[str] = []
    countable = [a for a in body_assets if a.get("embedded", True) and not a.get("placeholder", False)]
    if len(countable) < 4:
        return {"errors": errors, "warnings": warnings}

    text_cards = [a for a in countable if str(a.get("kind", "")).lower() == "text_card"]
    ratio = len(text_cards) / len(countable)
    if ratio > max_text_card_ratio:
        warnings.append(
            f"Pure text_card ratio is {ratio:.0%} ({len(text_cards)}/{len(countable)}), exceeding {max_text_card_ratio:.0%}; mix in real screenshots, editorial photos, matplotlib charts, or GIFs."
        )
    return {"errors": errors, "warnings": warnings}


def validate_footer_contract(html_text: str, meta: Mapping[str, Any]) -> dict[str, list[str]]:
    """Enforce zero references block in WeChat HTML and mandatory follow-hook fields."""
    errors: list[str] = []
    sources = _SourcesSectionParser()
    sources.feed(html_text)
    if sources.found:
        errors.append("WeChat body HTML must not render a references/sources block (keep sources in article-record only).")
    if 'data-component="fixed-follow-hook"' not in html_text:
        errors.append("Missing required data-component='fixed-follow-hook' footer block.")
    if not str(meta.get("engagement_question", "")).strip():
        errors.append("Missing required `engagement_question` for reader engagement card.")
    if not str(meta.get("lead_magnet_keyword", "")).strip():
        errors.append("Missing required `lead_magnet_keyword` for fixed follow card.")
    return {"errors": errors, "warnings": []}


def validate_reading_rhythm(
    blocks: Sequence[Mapping[str, Any]],
    max_paragraph_chars: int = 140,
    max_text_gap_chars: int = 500,
) -> dict[str, list[str]]:
    """Check mobile reading rhythm: no text walls (>140 chars) and no visual gaps (>500 chars)."""
    warnings: list[str] = []
    gap_chars = 0
    for idx, blk in enumerate(blocks, start=1):
        btype = str(blk.get("type", "paragraph")).lower()
        if btype in {"image", "gif", "chart", "visual"}:
            gap_chars = 0
            continue
        text = str(blk.get("text", "")).strip()
        length = len(text)
        if btype == "paragraph" and length > max_paragraph_chars:
            warnings.append(f"Block {idx} paragraph length {length} exceeds mobile threshold ({max_paragraph_chars} chars).")
        gap_chars += length
        if gap_chars > max_text_gap_chars:
            warnings.append(f"Visual gap reached {gap_chars} chars by block {idx} (recommended <= {max_text_gap_chars} chars).")
            gap_chars = 0
    return {"errors": [], "warnings": warnings}


def validate_brand_name(text: str) -> list[str]:
    """Guard against accidental brand name typo."""
    if WRONG_BRAND_TYPO in text:
        return [f"Found brand name typo; must use '{CORRECT_BRAND}' consistently."]
    return []
