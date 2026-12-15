#!/usr/bin/env python3
"""Offline one-lead, two-support handoff and ordered draft readback comparison."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from footer_guard import validate_footer_html
from media_checks import ROLE_TIERS, VERSION, CURRENT
from render_wechat_article import local_path, render_article
from validate_wechat_layout import validate

ORDER = tuple((role, ROLE_TIERS[role]) for role in ("lead", "support_1", "support_2"))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def required(record, key):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"缺少 {key}")
    return value.strip()


def canonical(text):
    return re.sub(r"[\s\u200b\ufeff]+", "", text)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Body(HTMLParser):
    """Preserve each image's position in text even if the platform rewrites wrappers."""
    def __init__(self, content):
        super().__init__(convert_charrefs=True)
        self.parts = [""]
        self.images = []
        self.feed(content)
        self.close()

    def handle_data(self, data):
        self.parts[-1] += canonical(data)

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            attrs = dict(attrs)
            self.images.append(attrs.get("data-src") or attrs.get("src") or "")
            self.parts.append("")


def check_url(url):
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("非公开素材地址")
    if any(re.search(r"token|secret|credential|signature|cookie|api[_-]?key|^sig$|^key$", k, re.I)
           for k, _ in parse_qsl(parsed.query)):
        raise ValueError("素材地址含凭据，需替换后再交接")


def prepare_article(folder, role, tier, out_dir):
    art = folder / "article-input.json"
    man = folder / "asset-manifest.json"
    html = folder / "article.wechat.html"
    article, manifest, report = load(art), load(man), load(folder / "layout-report.json")
    ids = dict(issue_id=required(article, "issue_id"), article_id=required(article, "article_id"),
               batch_role=role, article_tier=tier, pipeline_version=article.get("pipeline_version"))
    if ids["pipeline_version"] not in CURRENT:
        raise ValueError("不支持该版本")
    if any(obj.get(k) != value for obj in (article, manifest) for k, value in ids.items()):
        raise ValueError("稿型、版本、顺序或清单标识不符")
    title = required(article, "title")
    if (manifest.get("article_title") != title or report.get("wechat_ready") is not True
            or report.get("validation_errors")):
        raise ValueError("标题不符或排版尚未就绪")
    errors, _ = validate(html, man, art)
    if errors:
        raise ValueError("单篇校验失败，请先运行 validate_wechat_layout.py")
    content = html.read_text(encoding="utf-8")
    generated, _, fresh = render_article(article, {**manifest, "_manifest_dir": str(folder)},
                                          folder, "production")
    if generated != content or not fresh["wechat_ready"]:
        raise ValueError("正文、尾区或素材与重新渲染结果不符")
    for key in ("issue_id", "batch_role", "article_title", "article_id", "pipeline_version",
                "style_preset", "writer_gate_passed", "gif_mobile_playback_confirmed",
                "dual_cover_mobile_verified", "footer_verified", "writer_gate_errors",
                "v231_output_errors", "placeholder_asset_ids", "assets_missing_wechat_url",
                "gif_asset_ids", "body_block_count", "embedded_asset_count", "cover_asset_ids", "rendered_assets"):
        if key not in fresh or report.get(key) != fresh[key]:
            raise ValueError(f"旧报告或报告内容不符，检查 {key}")
    covers = [a for a in manifest["assets"] if a["kind"] == "cover"]
    if len(covers) != 1:
        raise ValueError("必须有且仅有一组双封")
    cover = covers[0]
    entry = dict(**ids, title=title, author=required(article, "author"),
                 digest=required(article, "summary"), content=content,
                 cover_url=required(cover, "url"))
    if cover.get("thumb_media_id"):
        entry["thumb_media_id"] = required(cover, "thumb_media_id")
    for url in [entry["cover_url"], *Body(content).images]:
        check_url(url)
    for field in ("file", "square_file"):
        image = local_path(folder, required(cover, field))
        entry[field] = Path(os.path.relpath(image, out_dir)).as_posix()
        entry[field + "_sha256"] = digest(image.read_bytes())
    return entry


def prepare_issue(folders, out_dir):
    if len(folders) != 3:
        raise ValueError("必须按序提供一主两从共三篇")
    articles = []
    for folder, (role, tier) in zip(folders, ORDER):
        try:
            articles.append(prepare_article(folder, role, tier, out_dir))
        except ValueError as error:
            raise ValueError(f"{role} 校验失败，{error}") from error
    if len({a["pipeline_version"] for a in articles}) != 1:
        raise ValueError("不可混用批次版本")
    if len({a["issue_id"] for a in articles}) != 1:
        raise ValueError("稿件不属于同一批")
    for key in ("article_id", "title", "cover_url", "file_sha256", "square_file_sha256", "thumb_media_id"):
        values = [canonical(a[key]) for a in articles if a.get(key)]
        if len(set(values)) != len(values):
            raise ValueError(f"三篇重复使用 {key}")
    # Each article must offer its own interaction and independent demonstrations.
    questions, gif_bytes, gif_urls = set(), set(), set()
    for folder in folders:
        question = canonical(required(load(folder / "article-input.json"), "engagement_question")).rstrip("？?！!。")
        if question in questions:
            raise ValueError("三篇的互动问题须各自对应正文")
        questions.add(question)
        for asset in load(folder / "asset-manifest.json")["assets"]:
            if asset.get("kind") == "gif" and asset.get("embed_in_body") is not False:
                sha = digest(local_path(folder, asset["file"]).read_bytes())
                if sha in gif_bytes or asset["url"] in gif_urls:
                    raise ValueError("三篇的动态演示重复")
                gif_bytes.add(sha)
                gif_urls.add(asset["url"])
    body_text = ["".join(canonical(b["text"]) for b in load(f / "article-input.json")["body"])
                 for f in folders]
    if len(set(body_text)) != 3:
        raise ValueError("三篇正文有重复")
    # Exclude delivery path names so the same issue stays identifiable in another folder.
    payload = [{k: v for k, v in a.items() if k not in ("file", "square_file")} for a in articles]
    fingerprint = digest(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode())
    return dict(issue_id=articles[0]["issue_id"], pipeline_version=articles[0]["pipeline_version"], fingerprint=fingerprint,
                status="ready_for_draft", articles=articles)


def compare(issue, folders, remote, draft_id):
    errors, pending = [], []
    entries = remote.get("articles")

    def match(expected, actual, field):
        if not isinstance(actual, str) or not actual.strip() or not expected:
            pending.append(field)
        elif actual.strip() != expected:
            errors.append(field)

    match(draft_id, remote.get("draft_id"), "draft_id")
    match(issue["issue_id"], remote.get("issue_id"), "issue_id")
    if "fingerprint" in remote:
        match(issue["fingerprint"], remote["fingerprint"], "fingerprint")
    if not isinstance(entries, list):
        pending.append("articles")
    elif len(entries) != 3:
        errors.append("articles.count")
    else:
        for folder, local, got in zip(folders, issue["articles"], entries):
            role = local["batch_role"]
            if not isinstance(got, dict):
                pending.append(role)
                continue
            for k in ("title", "author", "digest", "issue_id", "draft_id", "article_id", "batch_role"):
                if k in ("title", "author", "digest") or k in got:
                    match(draft_id if k == "draft_id" else local[k], got.get(k), f"{role}.{k}")
            if got.get("cover_url") or not (got.get("thumb_media_id") and local.get("thumb_media_id")):
                match(local["cover_url"], got.get("cover_url"), f"{role}.cover_url")
            if got.get("thumb_media_id") and local.get("thumb_media_id"):
                match(local["thumb_media_id"], got["thumb_media_id"], f"{role}.thumb_media_id")
            content = got.get("content")
            if not isinstance(content, str) or not content.strip():
                pending.append(f"{role}.content")
                continue
            expected, actual = Body(local["content"]), Body(content)
            if expected.parts != actual.parts:
                errors.append(f"{role}.text_or_image_placement")
            if expected.images != actual.images:
                errors.append(f"{role}.images")
            article = load(folder / "article-input.json")
            if validate_footer_html(content, article, readback=True):
                errors.append(f"{role}.footer")
    status = "mismatch" if errors else "pending_verification" if pending else "readback_match"
    return dict(issue_id=issue["issue_id"], fingerprint=issue["fingerprint"], draft_id=draft_id,
                status=status, mismatched=errors, unverified=pending)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folders", nargs=3, type=Path, metavar="ARTICLE_DIR")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--readback", type=Path)
    ap.add_argument("--draft-id", help="草稿创建回执中的 ID")
    args = ap.parse_args(argv)
    if args.draft_id and not args.readback:
        ap.error("--draft-id 仅用于回读比对")
    if args.out.exists():
        ap.error("输出文件已存在，请使用新的文件名并检查上一份结果")
    try:
        issue = prepare_issue(args.folders, args.out.parent)
        result = compare(issue, args.folders, load(args.readback), args.draft_id) if args.readback else issue
        with args.out.open("x", encoding="utf-8") as output:
            json.dump(result, output, ensure_ascii=False, indent=2)
    except (OSError, ValueError, AttributeError, KeyError, TypeError, IndexError) as error:
        ap.error(f"合刊检查未通过，{error}")
    print(result["status"])
    return 0 if result["status"] in ("ready_for_draft", "readback_match") else 1


if __name__ == "__main__":
    raise SystemExit(main())
