#!/usr/bin/env python3
"""Validate a Cyber Motuo WeChat article preview against its 08 asset manifest.

Standard-library only. This validates structure and local references; it does not
prove that WeChat's editor or mobile client will render the article identically.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse


class MarkupAudit(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.asset_refs: list[tuple[str, str, dict[str, str]]] = []
        self.block_ids: list[str] = []
        self.imgs: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attr = dict(attrs)
        asset_id = attr.get("data-asset-id")
        if asset_id:
            self.asset_refs.append((asset_id, tag, attr))
        block_id = attr.get("data-block-id")
        if block_id:
            self.block_ids.append(block_id)
        if tag.lower() == "img":
            self.imgs.append(attr)


def _local_file(html_path: Path, asset: dict) -> Path | None:
    raw = asset.get("file")
    if not raw:
        return None
    parsed = urlparse(raw)
    if parsed.scheme in ("http", "https", "data"):
        return None
    return (html_path.parent / raw).resolve()


def validate(html_path: Path, manifest_path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    html = html_path.read_text(encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if "{{" in html or "}}" in html:
        errors.append("HTML contains unresolved template tokens.")

    blocks = manifest.get("blocks", [])
    block_ids = [b.get("block_id", "") for b in blocks]
    duplicate_blocks = [k for k, v in Counter(block_ids).items() if k and v > 1]
    if duplicate_blocks:
        errors.append("Duplicate block_id(s): " + ", ".join(duplicate_blocks))
    known_blocks = set(block_ids)

    audit = MarkupAudit()
    audit.feed(html)
    html_blocks = set(audit.block_ids)
    for block_id in known_blocks:
        if block_id not in html_blocks:
            errors.append(f"Manifest block_id not found in HTML: {block_id}")

    assets = manifest.get("assets", [])
    asset_ids = [a.get("asset_id", "") for a in assets]
    duplicate_assets = [k for k, v in Counter(asset_ids).items() if k and v > 1]
    if duplicate_assets:
        errors.append("Duplicate asset_id(s) in manifest: " + ", ".join(duplicate_assets))

    html_refs = [ref[0] for ref in audit.asset_refs]
    duplicate_refs = [k for k, v in Counter(html_refs).items() if v > 1]
    if duplicate_refs:
        errors.append("Duplicate data-asset-id reference(s) in HTML: " + ", ".join(duplicate_refs))

    known_assets = set(asset_ids)
    for ref in html_refs:
        if ref not in known_assets:
            errors.append(f"HTML references asset_id missing from manifest: {ref}")

    for asset in assets:
        asset_id = asset.get("asset_id", "<missing-id>")
        if not asset.get("asset_id"):
            errors.append("An asset has no asset_id.")
            continue

        embedded = asset.get("embed_in_body", True)
        reference_count = html_refs.count(asset_id)
        if embedded and reference_count != 1:
            errors.append(f"{asset_id}: expected exactly one HTML reference, found {reference_count}.")
        if not embedded and reference_count:
            errors.append(f"{asset_id}: embed_in_body=false but it is referenced inside article HTML.")

        placement = asset.get("placement", {})
        anchor = placement.get("anchor_block_id")
        if embedded:
            if not anchor or anchor not in known_blocks:
                errors.append(f"{asset_id}: unresolved placement anchor_block_id: {anchor!r}.")
            else:
                matching = [attrs for ref, _, attrs in audit.asset_refs if ref == asset_id]
                if matching and matching[0].get("data-anchor-block-id") != anchor:
                    errors.append(f"{asset_id}: HTML anchor does not match manifest anchor {anchor}.")

        source = asset.get("source", {})
        source_type = source.get("type")
        is_placeholder = asset.get("is_placeholder") is True
        if not source_type:
            errors.append(f"{asset_id}: source.type is missing.")
        elif is_placeholder:
            if not asset.get("placeholder_note"):
                errors.append(f"{asset_id}: placeholder_note is required for placeholder assets.")
        elif source_type in ("official", "licensed", "screenshot") and not source.get("url"):
            errors.append(f"{asset_id}: source.url is required for {source_type} assets.")
        elif source_type in ("user_supplied", "generated") and not source.get("note"):
            errors.append(f"{asset_id}: source.note is required for {source_type} assets.")

        dims = asset.get("dimensions", {})
        width, height = dims.get("width"), dims.get("height")
        if width is not None or height is not None:
            if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
                errors.append(f"{asset_id}: dimensions must contain positive integer width and height.")
            else:
                ratio = width / height
                if ratio < 0.25 or ratio > 4.5:
                    warnings.append(f"{asset_id}: unusual aspect ratio {ratio:.2f}; confirm intentional crop.")

        kind = asset.get("kind")
        if kind not in ("cover", "image", "gif", "chart"):
            errors.append(f"{asset_id}: unsupported kind {kind!r}.")

        local_path = _local_file(html_path, asset)
        if local_path and not local_path.exists():
            errors.append(f"{asset_id}: local asset file does not exist: {local_path}")

        if kind == "gif" and not is_placeholder:
            file_value = asset.get("file", "")
            url_value = asset.get("url", "")
            mime = asset.get("mime_type", "")
            gif_like = file_value.lower().endswith(".gif") or url_value.lower().endswith(".gif") or "wx_fmt=gif" in url_value.lower() or mime == "image/gif"
            if not gif_like:
                errors.append(f"{asset_id}: non-placeholder GIF must use a GIF file/resource and image/gif MIME.")
            matching = [attrs for ref, _, attrs in audit.asset_refs if ref == asset_id]
            if matching and matching[0].get("data-asset-kind") != "gif":
                errors.append(f"{asset_id}: HTML node must declare data-asset-kind='gif'.")

    for img in audit.imgs:
        if not img.get("src"):
            errors.append("An <img> has an empty src.")
        if not img.get("alt"):
            warnings.append("An <img> has no alt text.")
        src = img.get("src", "")
        if src and not src.startswith("data:") and not src.startswith("http"):
            local = (html_path.parent / src).resolve()
            if not local.exists():
                errors.append(f"Image src does not exist: {src}")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate WeChat article HTML and asset manifest.")
    parser.add_argument("--html", required=True, type=Path, help="HTML preview or article HTML")
    parser.add_argument("--manifest", required=True, type=Path, help="08 asset-manifest.json")
    args = parser.parse_args()
    errors, warnings = validate(args.html.resolve(), args.manifest.resolve())
    for item in warnings:
        print("WARN:", item)
    for item in errors:
        print("ERROR:", item)
    if errors:
        print(f"FAIL: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"PASS: 0 errors, {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
