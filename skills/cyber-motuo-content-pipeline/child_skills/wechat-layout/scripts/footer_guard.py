"""One deterministic footer per article, including re-renders and WeChat readback."""
from __future__ import annotations

import html
import re
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

HOOK = "fixed-follow-hook"
QUESTION = "reader-engagement"
BRAND = "brand-follow-card"
COMPONENTS = {HOOK, QUESTION, BRAND}
STRUCTURE = [("open", HOOK), ("open", QUESTION), ("close", QUESTION),
             ("open", BRAND), ("close", BRAND), ("close", HOOK)]
DEFAULT_TITLE = "聊聊你的真实场景"
DEFAULT_PROMPT = "点击文章顶部的公众号名称，关注「赛博墨拓」并点亮星标，继续一起折腾真实的 AI 工作流。"
TEMPLATE = Path(__file__).parent.parent / "templates" / "wechat-components.html"

# A mention of a concept such as 关注成本、回复用户 or an ordinary question
# is not a call to action. Never silently delete suspected footer copy.
REWARD = re.compile(
    r"(?:后台|公众号|私信|评论区|留言区)(?:里|中)?回复|回复(?:关键词|关键字|【|「|\[)"
    r"|(?:回复|私信|扫码)(?:我|作者|账号|公众号)?[^。?!]{0,14}(?:领取|领[本文资配清模]|获取|拿到)"
    r"|(?:关注|点击)[^。?!]{0,14}(?:领[取本文资配清模]|获取(?:本文|配套|资料|清单|模板))"
    r"|(?:免费)?领取(?:本文|配套|资料|清单|模板|附件)|【】"
)
CTA = re.compile(
    r"(?:随手)?点个赞[、,和]?(?:在看|转发)|点赞[、,和]?在看[、,和]?转发|给我个星标"
    r"|(?:作者[:丨/]*卡兹克|投稿或爆料,?请联系|谢谢你看我的文章[,。]?我们[,]?下次再见)"
    r"|关注(?:我们|我[,。!]|本公众号|这个公众号|公众号[「【]|[「【《]?赛博墨拓|不迷路)"
    r"|(?:点击|点开|点下)(?:上方|顶部|文章顶部|蓝字|账号名).{0,12}关注"
    r"|扫码关注|点亮星标|设为星标|点击关注|关注我$|关注公众号[,。!]|点击(?:顶部|上方)账号名[·,、]?关注"
)
INTERACTION = re.compile(
    r"欢迎.{0,6}(?:评论区|留言区|留言|评论)|(?:评论区|留言区)(?:留言|聊聊|告诉我|见)"
    r"|(?:互动问题|读者互动|文末互动|关注引导|扫码关注|关注公众号|点个关注)(?:$|[:,。!])"
)
OLD_IMAGE = re.compile(r"(?:wechat[-_]follow|follow[-_]wechat|brand[-_]follow[-_]card|关注页尾|关注引导图|公众号关注卡)", re.I)
FOOTER_KINDS = COMPONENTS | {"footer", "cta", "follow", "engagement", "follow_card", "follow_prompt", "follow_hook"}


def _squash(value):
    return re.sub(r"[\s\u200b-\u200d\ufeff]+", "", unicodedata.normalize("NFKC", str(value or "")))


def _field(article, key):
    value = article.get(key)
    return value.strip() if isinstance(value, str) else ""


def _manual_copy(text, article):
    text = _squash(text)
    # Quoted UI examples are evidence; an account name in brackets is still a CTA.
    text = re.sub(r"「[^「」]{1,180}」|“[^“”]{1,180}”", lambda m: m[0] if "赛博墨拓" == m[0][1:-1] else "□", text)
    question = _squash(_field(article, "engagement_question")).rstrip("?!。")
    title = _squash(_field(article, "engagement_title") or DEFAULT_TITLE)
    return (any(c in text for c in COMPONENTS)
            or (question and text.rstrip("?!。").endswith(question))
            or (title and text.rstrip("?!。:").endswith(title))
            or REWARD.search(text) or CTA.search(text) or INTERACTION.search(text))


def _old_image(*values):
    return any(OLD_IMAGE.search(unquote(str(v or ""))) for v in values if not str(v or "").startswith("data:"))


def _metadata_errors(article):
    errors = []
    prompt = _field(article, "follow_prompt")
    question = _field(article, "engagement_question")
    title = _field(article, "engagement_title") or DEFAULT_TITLE
    keyword = _field(article, "lead_magnet_keyword")
    if article.get("pipeline_version") in ("2.4.0", "3.0.0"):
        ready = article.get("lead_magnet_ready", False)
        if not isinstance(ready, bool) or (ready and not keyword):
            errors.append("lead_magnet_ready must be boolean and true requires a nonempty lead_magnet_keyword.")
        if re.search(r"[\r\n【】<>]", keyword):
            errors.append("lead_magnet_keyword must contain only the real keyword, without brackets or HTML.")
        for field, value in (("engagement_question", question), ("engagement_title", title), ("follow_prompt", prompt)):
            if REWARD.search(_squash(value)) or re.search(r"<[^>]+>|{{|}}", value):
                errors.append(f"{field}: remove manual footer markup or redemption copy. Only 09 renders the claim.")
        if (CTA.search(_squash(title + question)) or _squash(question) == _squash(title)
                or (question and _squash(question) in _squash(prompt))
                or INTERACTION.search(_squash(prompt)) or _squash(prompt).count("关注") > 1
                or (keyword and f"【{keyword}】" in prompt)):
            errors.append("Duplicate or misplaced interaction / follow footer copy in metadata.")
        for field, value in (("engagement_question", question), ("follow_prompt", prompt)):
            clean = _squash(value)
            if clean and len(clean) % 2 == 0 and clean[:len(clean)//2] == clean[len(clean)//2:]:
                errors.append(f"{field}: repeated footer sentence.")
    return errors


def check_footer_input(article, assets):
    """Return actionable errors, retaining all source paragraphs and media for revision."""
    errors = _metadata_errors(article)
    for block in article.get("body", []):
        kind = str(block.get("kind", "")).lower()
        raw = html.unescape(str(block.get("text", "")))
        content = re.sub(r"<[^>]+>", "", raw)
        if (kind in FOOTER_KINDS or any(name in raw for name in COMPONENTS)
                or (kind != "quote" and (_manual_copy(content, article) or _old_image(raw)))):
            errors.append(f"{block.get('block_id')}: suspected manual footer in body. Review this block, keep the conclusion, move CTA to metadata and re-render.")
    for asset in assets:
        if asset.get("embed_in_body") is False or asset.get("kind") == "cover":
            continue
        if (asset.get("kind") in FOOTER_KINDS or asset.get("evidence_role") in FOOTER_KINDS
                or _old_image(*(asset.get(k) for k in ("asset_id", "file", "url", "alt", "story_beat")))):
            errors.append(f"{asset.get('asset_id')}: remove legacy footer image. Only 09 renders the two-part footer.")
    return errors


def render_footer(article):
    """Render from clean metadata. A reply promise must have a verified delivery route."""
    source = TEMPLATE.read_text(encoding="utf-8")
    start = source.index('<section data-component="fixed-follow-hook"')
    prompt = _field(article, "follow_prompt") or DEFAULT_PROMPT
    if article.get("pipeline_version") in ("2.4.0", "3.0.0") and REWARD.search(_squash(prompt)):
        raise ValueError("Remove manual redemption copy from follow_prompt before rendering.")
    keyword = _field(article, "lead_magnet_keyword")
    if article.get("pipeline_version") in ("2.4.0", "3.0.0") and keyword and article.get("lead_magnet_ready") is True:
        prompt += f"在公众号后台回复【{keyword}】领取配套资料。"
    values = {
        "ENGAGEMENT_TITLE": _field(article, "engagement_title") or DEFAULT_TITLE,
        "ENGAGEMENT_QUESTION": _field(article, "engagement_question"),
        "FOLLOW_PROMPT": prompt,
    }
    return re.sub(r"{{(\w+)}}", lambda m: html.escape(values[m[1]]), source[start:].strip())


class _FooterParser(HTMLParser):
    """Keep card boundaries and visible content, independent of HTML quoting and styles."""
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.text = []
        self.lines = [[]]
        self.parts = []
        self.legacy_image = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        component = attrs.get("data-component")
        if component in COMPONENTS:
            self.parts.append(("open", component, len(self.text)))
        if tag in {"img", "video", "audio", "iframe", "svg", "canvas"}:
            self._append("\ufffc")
            self.legacy_image |= _old_image(attrs.get("src"), attrs.get("alt"), attrs.get("data-src"))
        if tag in {"section", "p", "div", "br", "article"}:
            self._newline()
        if tag not in {"img", "br", "hr", "input", "link", "meta", "source", "wbr", "area", "base", "col", "embed", "param", "track"}:
            self.stack.append((tag, component))

    def _newline(self):
        if self.lines[-1]:
            self.lines.append([])

    def _append(self, value):
        self.text.append(value)
        self.lines[-1].append(value)

    def prefix_lines(self, length):
        """Count visible characters so split or stripped inline tags don't affect matching."""
        for line in self.lines:
            if length <= 0:
                break
            text = "".join(line)
            yield text[:length]
            length -= len(text)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            _, marker = self.stack.pop()
            if marker in COMPONENTS:
                self.parts.append(("close", marker, len(self.text)))
        if tag in {"section", "p", "div", "article"}:
            self._newline()

    def handle_data(self, data):
        if any(tag in {"head", "script", "style"} for tag, _ in self.stack):
            return
        value = _squash(data)
        if value:
            self._append(value)

    def structure(self):
        return [(kind, name) for kind, name, _ in self.parts]

    def card(self, opening, closing):
        return "".join(self.text[self.parts[opening][2]:self.parts[closing][2]])


def validate_footer_html(html_text, article, *, readback=False):
    """Validate one HTML article. If WeChat stripped markers, compare the visible suffix."""
    actual = _FooterParser(html_text)
    try:
        expected = _FooterParser(render_footer(article))
    except ValueError as exc:
        return [str(exc)]
    if expected.structure() != STRUCTURE:
        return ["Invalid template. Require one fixed footer with interaction and follow cards in order."]
    errors = _metadata_errors(article)
    suffix = "".join(expected.text)
    visible = "".join(actual.text)
    if not visible.endswith(suffix) or visible.count(suffix) != 1:
        errors.append("Expected exactly one complete footer at the very end of the article.")
    if not readback or actual.parts:
        if actual.structure() != STRUCTURE:
            errors.append("Require one fixed-follow-hook wrapping reader-engagement then brand-follow-card exactly once.")
        elif any(actual.card(i, j) != expected.card(i, j) for i, j in ((0, 5), (1, 2), (3, 4))):
            errors.append("Footer sections have unexpected content. Rebuild from article metadata.")
    # Quote blocks render as <p> and may lose all attributes on the platform.
    # Match the exact number of authored quotations, never suppress additional copies.
    quotes = Counter(_squash(b.get("text")) for b in article.get("body", []) if b.get("kind") == "quote")
    for text in actual.prefix_lines(len(visible) - len(suffix)):
        if quotes[text]:
            quotes[text] -= 1
        elif _manual_copy(text, article):
            errors.append("Suspected duplicate interaction, follow or redemption copy before the footer.")
            break
    if actual.legacy_image:
        errors.append("Remove legacy footer image. Only 09 renders the two-part footer.")
    if visible.count(expected.card(1, 2)) > 1 or visible.count(expected.card(3, 4)) > 1:
        errors.append("Duplicate interaction or brand card content.")
    return errors
