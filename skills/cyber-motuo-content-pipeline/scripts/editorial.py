"""Editorial checks for 赛博墨拓. Offline only. Does not write articles or approve reviews."""
from __future__ import annotations

import argparse
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import runpy
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit


_rules = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                            "child_skills/wechat-layout/scripts/format_rules.py"))
FRONT, TEST, TOOLS, BIZ, STORE = COLUMNS = _rules["COLUMNS"]
MODES, FORMATS = _rules["EVIDENCE"], tuple(_rules["FORMATS"])
CHANNELS = ("aihot", "primary", "community", "experiment", "feedback")
GIF_KINDS = ("result", "operation", "comparison", "failure", "fix", "data")
WEIGHTS = (15, 30, 15, 30, 10)
STORY_TYPES = ("direct", "breaking", "business", "profile", "discovery")
ROLES = ("lead", "support_1", "support_2")
# Keep false positives visible to a reviewer instead of quietly rewriting the article.
LINK_ACTION = re.compile(
    r"(?:^|[，。？！、；\s]|请|先|再|直接|不妨)(?:点到|点开|点击|轻触|轻点|按下|戳开|长按|打开)(?:本页|上[面方]|下[面方]|这|文中|文末|「|【|此处|链接|原文|图片|动图|卡片)"
    r"|(?:你可以|请|先看网页[。，]?)\s*(?:点开|点击|点到|打开|下载|长按|扫码)"
    r"|(?:点击|点此|文末|点开|下方|直接)(?:即可|可)?(?:下载|查看原文|领取|访问|扫码)"
    r"|扫码(?:查看|领取|下载|体验)|阅读原文(?:即可|了解|下载)"
)
COPY_ACTION = re.compile(r"(?:复制|照抄|粘贴)(?:下[方面]|这段|这条|以下|代码|提示词)|可以直接把这段.{0,6}发给")
REPLY_ACTION = re.compile(r"(?:后台|公众号|关注后|私信|评论区|留言区).{0,8}(?:回复|发送)|回复.{0,18}领取")
UNQUALIFIED = re.compile(r"零失误|零错误|零失败|无一失误|全程无误|100%\s*正确|全部正确|全都正确|保证成功|百分百成功")
FAILURE = re.compile(r"抄错|反了|错误|出错|修正|修复|颠倒|翻车|失败|报错|超时|不一致|不符")
SENSITIVE = re.compile(r"token|signature|secret|cookie|credential|api[_-]?key|^sig$|^key$", re.I)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def text(v):
    return v.strip() if isinstance(v, str) else ""


def normal(v):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text(v))).casefold()


def obj(v):
    return v if isinstance(v, dict) else {}


def seq(v):
    return v if isinstance(v, list) else []


def distinct_strings(v):
    return isinstance(v, list) and all(text(x) for x in v) and len(set(map(normal, v))) == len(v)


def digest(v):
    return sha256(json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def is_public_url(value):
    try:
        u = urlsplit(text(value))
        return bool(u.scheme in ("https", "http") and u.hostname and not (u.username or u.password)
                    and not any(SENSITIVE.search(k) for k, _ in parse_qsl(u.query)))
    except ValueError:
        return False


def local_digest(root, name):
    # Never read an absolute path, parent traversal, URL or empty record.
    name = text(name)
    if not name or ":" in name or name.startswith(("/", "\\")) or ".." in re.split(r"[\\/]", name):
        return None
    try:
        f = (root / name).resolve()
        if not f.is_relative_to(root.resolve()) or not f.is_file() or f.stat().st_size < 1:
            return None
        h = sha256()
        with f.open("rb") as src:
            for chunk in iter(lambda: src.read(262144), b""):
                h.update(chunk)
        return h.hexdigest()
    except (OSError, ValueError, RuntimeError):
        return None


def route(article):
    """Recommend one column by reader task, without overwriting editorial judgement."""
    a = obj(article)
    fmt = text(a.get("format_type"))
    proto = text(a.get("article_archetype"))
    scope = " ".join([text(a.get(k)) for k in ("title", "summary", "reader_question")])
    topic = text(a.get("reader_task"))
    direct = {"ecommerce": STORE, "business": BIZ, "learn": TOOLS, "evaluate": TEST, "understand": FRONT}
    labels = {STORE: "解决真实店铺任务，须先脱敏", BIZ: "判断付费、成本或经营机会",
              TEST: "核实能力、结果与失败边界", TOOLS: "带走可复用的操作", FRONT: "理解变化及影响"}
    if topic in direct:
        column = direct[topic]
    elif re.search(r"亚马逊|跨境电商|电商|Listing|店铺|选品|广告报表|补货|站内广告", scope, re.I):
        column = STORE
    elif fmt == "business" or re.search(r"盈利|获客|利润|变现|商业模式|开销|一人公司", scope):
        column = BIZ
    elif fmt in ("tutorial", "tool") or proto in ("tool_sharing", "methodology_sharing"):
        column = TOOLS
    elif fmt == "review" or proto in ("investigation_experiment", "product_experience"):
        column = TEST
    else:
        column = FRONT
    return {"column": column, "reason": labels[column], "evidence_required": column == TEST}


def score(values, *, timely=True):
    if len(seq(values)) != len(WEIGHTS) or any(type(n) not in (int, float) or not 0 <= n <= 5 for n in values):
        raise ValueError("scores 依次为新闻、传播、增量、读者、视觉的五个 0–5 分。可信度须另行核实。")
    if not timely:
        values = [0, *values[1:]]
    return round(sum(x*w/5 for x, w in zip(values, WEIGHTS)), 2)


def topic_cards(candidates):
    """Give a separate reviewer the reader-facing pitch, without editorial preferences."""
    if not isinstance(candidates, list):
        raise ValueError("候选文件应为数组，或含 candidates 数组")
    cards = [{k: text(obj(c).get(k)) for k in ("id", "question", "benefit")} for c in candidates]
    if any(not all(c.values()) for c in cards) or len({c["id"] for c in cards}) != len(cards):
        raise ValueError("盲评需有不重复的 id 及完整的 question、benefit")
    return {"options": sorted(cards, key=digest),
            "prompt": "当作你还没关注的公众号。你会打开哪些，跳过哪些？可以全跳过。按 id 写选择和理由，说明怎样的证据才值得继续读。"}


def checked_source(url):
    if not is_public_url(url):
        return False
    host = urlsplit(url).hostname.lower().rstrip(".")
    return host != "aihot.news" and not host.endswith(".aihot.news")


def verify_topic(c, result, root):
    """Return a specific gap instead of silently admitting a high-scoring pitch."""
    refs = seq(result.get("evidence"))
    local = [local_digest(root, v) for v in refs if not is_public_url(v)]
    if any(is_public_url(v) and not checked_source(v) for v in refs):
        return "聚合页只作线索，须回原文核实"
    if not (result.get("verified") is True and refs and all(local) and text(result.get("finding"))):
        return "须核对原始依据与发现"
    if result.get("privacy_ok") is not True or result.get("rights_ok") is not True:
        return "待核实隐私和使用权"
    experiment = c["column"] == TEST or c["channel"] == "experiment"
    if experiment and not (local and result.get("executor") in ("assistant", "author")):
        return "缺少独立实测原件或实际执行人"
    if (experiment or c["column"] == TOOLS) and not text(result.get("ai_extra")):
        return "请先比较不用 AI 的做法，说明省下的步骤或新发现"
    if not text(result.get("retell")):
        return "读完能向同事或朋友转述哪一句？先换角度"
    if not text(result.get("rescore_reason")) or not seq(result.get("scores")):
        return "按查证结果独立复评并说明依据，同分也要解释"
    blind = obj(result.get("blind"))
    if not (text(blind.get("reviewer")) and text(blind.get("reason")) and type(blind.get("pick")) is bool):
        return "待独立读者记录打开或跳过的理由"
    return ""


def shortlist(candidates, root, feedback=None, initial=None):
    """Rank research leads separately from evidence-backed stories."""
    if not isinstance(candidates, list):
        raise ValueError("候选文件应为数组，或含 candidates 数组")
    queue, verified, waiting, rejected, warnings = [], [], [], [], []
    first = {}
    pinned = None
    reviewing = any(obj(obj(c).get("result")) for c in candidates)
    for c in candidates:
        if not isinstance(c, dict) or any(not text(c.get(k)) for k in ("id", "event", "question", "benefit")):
            raise ValueError("候选缺少 id / event / question / benefit")
        key = text(c["id"])
        if key in first:
            raise ValueError("重复候选 ID " + key)
        first[key] = digest({k: v for k, v in c.items() if k != "result"})
        if c.get("channel") not in CHANNELS or c.get("column") not in COLUMNS:
            raise ValueError(key + " 的来源渠道或专栏不在约定范围")
        kind = c.get("story_type", "direct")
        impact = text(c.get("impact"))
        if kind not in STORY_TYPES:
            raise ValueError(key + " 的 story_type 不在约定范围")
        if type(c.get("pinned_lead", False)) is not bool:
            raise ValueError(key + " 的 pinned_lead 只能用布尔值")
        if c.get("pinned_lead"):
            if pinned is not None:
                raise ValueError("一次只能指定一篇头条")
            pinned = key
        hkr = c.get("hkr")
        if len(seq(hkr)) != 3 or any(type(x) is not bool for x in hkr):
            raise ValueError(key + " 的 hkr 需分别给出三个布尔值")
        values = c.get("scores")
        result = obj(c.get("result"))
        if len(seq(values)) == 6 or len(seq(result.get("scores"))) == 6:
            warnings.append(key + " 使用旧版六维分，已保留原记录。请按新版五维分别评估初选与复选，另核可信度。")
            waiting.append({"id": key, "reason": "旧评分仅供追溯", "legacy_scores": values})
            continue
        # A consequential story can have a real audience without a personal pain point.
        public_interest = kind != "direct" and hkr[0] and hkr[1] and impact
        if not text(c.get("reader")) or not ((hkr[2] and any(hkr[:2])) or public_interest):
            rejected.append({"id": key, "reason": "请补足读者处境和看点，或交代有悬念、有新知的事件会改变什么"})
            continue
        row = {k: c[k] for k in ("event", "question", "benefit", "column", "channel", "reader")}
        row.update(id=key, story_type=kind, impact=impact, pinned_lead=(key == pinned))
        row["why_now"] = text(c.get("why_now"))
        if not row["why_now"]:
            warnings.append(key + " 缺少今天阅读的理由，本轮新闻价值不计分")
        row["initial_scores"] = values
        row["initial_score"] = score(values, timely=bool(row["why_now"]))
        queue.append(row)
        blind = obj(result.get("blind"))
        rejected_reason = text(result.get("reject"))
        if blind.get("pick") is False and text(blind.get("reason")):
            rejected_reason = "盲评弃选，" + text(blind["reason"])
        if rejected_reason:
            rejected.append({"id": key, "reason": rejected_reason})
            continue
        gap = verify_topic(c, result, root)
        if gap:
            waiting.append({"id": key, "reason": gap})
            continue
        value = score(result["scores"], timely=bool(row["why_now"]))
        if result["scores"] == values:
            warnings.append(key + " 两轮同分，复核重评理由与新增依据")
        bonus = 5 if result.get("executor") == "author" and any(not checked_source(v) for v in result["evidence"]) else 0
        verified.append({**row, "finding": result["finding"], "scores": result["scores"], "final_score": value + bonus,
                         "base_score": value, "author_bonus": bonus, "rescore_reason": result["rescore_reason"],
                         "retell": result["retell"], "blind": {k: blind[k] for k in ("reviewer", "pick", "reason")}})
    if initial is not None:
        earlier = obj(obj(initial).get("selection", initial))
        if earlier.get("phase") != "research" or earlier.get("initial_digests") != first:
            raise ValueError("请核对初选快照。两轮保留同一批候选及原分，只在各项 result 中复评。若换题，另存新一轮。")
    elif reviewing:
        warnings.append("没有关联初选快照，本次排名只能参考。用 --initial 初选结果.json 核对是否漏题或改分。")
    def order(row, value, scores):
        big_story = row["story_type"] != "direct" and bool(row["impact"]) and bool(row["why_now"])
        return -row[value], -int(big_story), -row[scores][0] if big_story else 0

    queue.sort(key=lambda r: order(r, "initial_score", "initial_scores"))
    # Reserve research slots without altering the underlying score or blind order.
    sample = next((r for r in queue if r["channel"] == "experiment"), None)
    reserved = {row["id"] for row in queue if row["pinned_lead"] or row is sample}
    research = [row for row in queue if row["id"] in reserved]
    research += [row for row in queue if row["id"] not in reserved][:6-len(reserved)]
    research.sort(key=lambda r: order(r, "initial_score", "initial_scores"))
    ranked = sorted(verified, key=lambda r: order(r, "final_score", "scores"))
    if len(research) >= 3 and all(r["initial_scores"][1] == 5 for r in research):
        warnings.append("初选队列传播项全部满分，比较具体冲突和转述理由，检查评分能否区分选题。")
    if len(ranked) >= 3 and all(row["scores"][1] == 5 for row in ranked):
        warnings.append("复选传播项全部满分，用盲评的跳过理由检查重复高估。")
    waiting_ids = {w["id"] for w in waiting}
    unexplained = [r["id"] for r in research if r["id"] in waiting_ids]
    if reviewing and unexplained:
        warnings.append("首轮仍有候选没有查完或说明取舍，补查或填写 result.reject 后再定稿。")
    picks, events, benefits = [], set(), set()
    # Position is independent of ranking. Never replace a requested but unverified lead.
    lineup = sorted(ranked, key=lambda r: not r["pinned_lead"])
    vacant = pinned is not None and not any(r["pinned_lead"] for r in lineup)
    slots = ROLES[1:] if vacant else ROLES
    if reviewing and vacant:
        warnings.append("指定头条尚未通过，保留空位。请补证或换角度重新盲评。")
    for row in lineup:
        event, benefit = normal(row["event"]), normal(row["benefit"])
        if event in events or benefit in benefits:
            continue
        picks.append({**row, "batch_role": slots[len(picks)]})
        events.add(event)
        benefits.add(benefit)
        if len(picks) == len(slots):
            break
    return {"phase": "review" if reviewing else "research", "initial_digests": first,
            "initial_checked": initial is not None, "candidate_count": len(candidates),
            "research_queue": research, "ranking": ranked, "recommended": picks,
            "pinned_lead": pinned, "missing_positions": [k for k in ROLES if k not in {p["batch_role"] for p in picks}],
            "pending": waiting,
            "rejected": rejected, "warnings": warnings, "unresolved": unexplained,
            "feedback": seq(feedback)[:2], "note": "分数是编辑预估。允许全弃，缺位先补采。历史反馈与模拟盲评都不代表实际点击率。"}


class ReaderView(HTMLParser):
    """Inspect only elements the reader could actually use in the article body."""
    def __init__(self, html):
        super().__init__()
        self.links, self.chunks = set(), []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and is_public_url(href):
            self.links.add(href)

    def handle_data(self, data):
        self.chunks.append(data)


def action_promises(a):
    items = [(text(b.get("block_id")), text(b.get("text"))) for b in seq(a.get("body")) if isinstance(b, dict)]
    items += [(k, text(a.get(k))) for k in ("title", "summary", "follow_prompt", "engagement_question")]
    if a.get("lead_magnet_ready") is True:
        yield "lead_magnet_keyword", "reply"
    for key, phrase in items:
        if REPLY_ACTION.search(phrase):
            yield key, "reply"
        if COPY_ACTION.search(phrase):
            yield key, "copy"
        if LINK_ACTION.search(phrase):
            yield key, "link"


def copy_hint(article, key):
    blocks = [b for b in seq(article.get("body")) if isinstance(b, dict)]
    for b, following in zip(blocks, blocks[1:]):
        if b.get("block_id") == key:
            return text(following.get("text"))[:40]
    return ""


def action_issues(a, record, view):
    refs = {(e.get("block_id"), e.get("kind")): e for e in seq(record.get("actions"))
            if isinstance(e, dict) and text(e.get("block_id")) and text(e.get("kind"))}
    visible = normal("".join(view.chunks))
    issues = []
    for block, kind in dict.fromkeys(action_promises(a)):
        item = obj(refs.get((block, kind)))
        val = text(item.get("target"))
        checked = text(item.get("checked"))
        if kind == "link":
            if val and val in view.links and checked:
                continue
            # A walkthrough of an external tool may refer to the reader's own screens.
            if item.get("external_tool") is True and val and checked:
                phrase = next((text(b.get("text")) for b in seq(a.get("body"))
                               if isinstance(b, dict) and b.get("block_id") == block), "")
                if val in phrase and re.search(r"打开你|你自己的|你的|本地|客户端|编辑器|浏览器|后台|软件", phrase):
                    continue
            issues.append(f"{block} 提示点击或下载，需读者可用的对应链接和核对记录。只有 GIF 请写「等动图切到…」。")
        elif kind == "copy":
            if not item and a.get("pipeline_version") == "2.4.0":
                val = copy_hint(a, block)
            if not val or len(normal(val)) < 6 or normal(val) not in visible:
                issues.append(f"{block} 承诺可复制，正文需有实际可复制的文字，并在 actions 记录可见片段。")
        else:
            if not (a.get("lead_magnet_ready") is True and val and checked
                    and val == text(a.get("lead_magnet_keyword")) and normal(val) in visible):
                issues.append(f"{block} 承诺回复领取，需真实关键词、正文可见、渠道已验证并有记录。")
    return issues


def parts(folder):
    a, m = [load(folder / n) for n in ("article-input.json", "asset-manifest.json")]
    if not isinstance(a, dict) or not isinstance(m, dict):
        raise ValueError("稿件与清单须为 JSON 对象")
    return a, m


def cover_asset(m):
    return next((x for x in seq(m.get("assets")) if obj(x).get("kind") == "cover"), {})


def cover_text(m):
    return text(cover_asset(m).get("cover_short_title"))


def template(a, m):
    return {
        "article_id": a.get("article_id"), "title": a.get("title"), "short_title": cover_text(m),
        **({"cover_text_mode": "scene"} if cover_asset(m).get("cover_text_mode") == "scene" else {}),
        "headline_options": [a.get("title"), "", "", "", ""], "chosen_reason": "",
        "blind_reviews": [{"reviewer": "", "audience": "", "pick": "", "expectation": "", "risk": ""}],
        "claims": [{"claim": "", "block_ids": [], "evidence": [], "limit": ""}],
        "experiment": {} if a.get("evidence_mode") == "public_source" else {
            "executor": "", "task": "", "environment": "", "expected": "", "observed": "",
            "boundary": "", "artifacts": []},
        "cover_options": ["", "", ""], "cover_choice": "",
        "gif_roles": {x["asset_id"]: {"kind": "", "change": ""} for x in seq(m.get("assets"))
                      if isinstance(x, dict) and x.get("kind") == "gif" and x.get("embed_in_body") is not False},
        "actions": [{"block_id": b, "kind": k, "target": copy_hint(a, b) if k == "copy" else "", "checked": ""}
                    for b, k in dict.fromkeys(action_promises(a))],
        "approval": {"reviewer": "", "title_evidence_checked": False, "privacy_checked": False,
                     "digest": ""}
    }


def blind(record):
    options = seq(record.get("headline_options"))
    if len(options) < 2 or not distinct_strings(options):
        raise ValueError("请先填写互不雷同的标题候选")
    return {"options": sorted(options, key=digest), "short_title": record.get("short_title"),
            "prompt": "只按拟定读者身份选择一条或弃选。复述你看到的事件，点开后期待的证据、误读风险和不懂的词。"}


def title_numbers(s):
    s = unicodedata.normalize("NFKC", text(s))
    s = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", s)
    return set(re.findall(r"\d+(?:\.\d+)?%?", s))


def audit(folder, strict=False):
    folder = Path(folder)
    a, m = parts(folder)
    record_path = folder / "editorial.json"
    record = obj(load(record_path)) if record_path.is_file() else {}
    html = folder / "article.wechat.html"
    view = ReaderView(html.read_text("utf-8-sig") if html.is_file() else "")
    errors, warnings = [], []
    version = a.get("pipeline_version")
    modern = version == "3.0.0"
    findings = errors if strict and modern else warnings
    if strict and not modern and version != "2.4.0":
        errors.append("仅支持 3.0.0 新稿及 2.4.0 旧稿审阅")
    if not modern:
        warnings.append("旧稿仅做编辑建议，不标记为 V3 审核通过。")
    if not html.is_file():
        findings.append("缺少 article.wechat.html，尚无法核对实际读者操作。")
    findings.extend(action_issues(a, record, view))
    title, short = text(a.get("title")), cover_text(m)
    body = {text(b.get("block_id")): text(b.get("text")) for b in seq(a.get("body")) if isinstance(b, dict)}
    full = "\n".join(body.values())
    if UNQUALIFIED.search(title + " " + short) and FAILURE.search(full):
        findings.append("标题或短字承诺全部成功，正文有失败或修正。缩小主张并核对原始记录。")
    if not 16 <= len(normal(title)) <= 28:
        warnings.append("检查标题在微信列表的实际换行。建议 16–28 字。")
    cover = cover_asset(m)
    if problem := _rules["cover_error"](cover, a, m, record):
        findings.append(problem)
    if title != text(m.get("article_title")):
        findings.append("标题或封面短字与清单不符")
    suggestion = route(a)
    if modern:
        for key, allowed in (("column", COLUMNS), ("format_type", FORMATS), ("evidence_mode", MODES)):
            if a.get(key) not in allowed or a.get(key) != m.get(key):
                findings.append(f"{key} 缺失、不在允许值内或与素材清单不一致")
        if a.get("column") != suggestion["column"]:
            warnings.append("按主要读者任务建议「" + suggestion["column"] + "」，编辑可自行决定。")
        if not record:
            findings.append("缺 editorial.json。运行 init 并完成证据与盲读记录。")
    evidence = {}
    if record:
        if (record.get("article_id") != a.get("article_id") or text(record.get("title")) != title
                or text(record.get("short_title")) != short):
            findings.append("editorial.json 与文章或双封短字不匹配，请重审")
        choices = seq(record.get("headline_options"))
        if len(choices) < 5 or not distinct_strings(choices) or title not in choices or not text(record.get("chosen_reason")):
            findings.append("请记录至少 5 个不同标题、入选标题和选用理由")
        if choices and all(text(choice).endswith(("？", "?")) for choice in choices):
            warnings.append("候选全是问句。试一条直接交代事件、行动或结果的陈述句，再比较打开理由。")
        reviews = seq(record.get("blind_reviews"))
        if not reviews or not all(all(text(obj(r).get(k)) for k in ("audience", "reviewer", "expectation", "risk"))
                                  and obj(r).get("pick") in choices + ["弃选"] for r in reviews):
            findings.append("至少一次独立盲读，须记录读者、选择、预期与风险")
        elif all(obj(r).get("pick") == "弃选" for r in reviews):
            findings.append("标题全被弃选。先改标题或角度再盲读，问题出在主题时重选题。")
        covers = seq(record.get("cover_options"))
        if len(covers) < 3 or not distinct_strings(covers) or not text(record.get("cover_choice")):
            findings.append("记录三个封面构思与最终取舍，方案可用文字或草案")
        claims = seq(record.get("claims"))
        cited = []
        for i, row in enumerate(claims, 1):
            claim = obj(row)
            block_ids = seq(claim.get("block_ids"))
            refs = seq(claim.get("evidence"))
            if not (text(claim.get("claim")) and text(claim.get("limit")) and refs and block_ids
                    and all(text(k) and body.get(text(k)) for k in block_ids)):
                findings.append(f"主张 {i} 缺少具体结论、已有段落、来源或适用限制")
                continue
            cited.extend(text(k) for k in block_ids)
            for ref in refs:
                if is_public_url(ref):
                    if not checked_source(ref):
                        findings.append(f"主张 {i} 请回到独立原文或本地证据，聚合页只作线索")
                elif text(ref) and (sha := local_digest(folder, ref)):
                    evidence[ref] = sha
                else:
                    findings.append(f"主张 {i} 的来源不可用，请核对本地文件或无凭证的公开原文网址")
        if not claims:
            findings.append("缺少标题主张及正文证据")
        if cited and not set(cited).intersection(list(body)[:3]):
            warnings.append("首屏前三段没有被引用的证据，请确认第一条线索是否出现过晚。")
        unsupported = (title_numbers(title) | title_numbers(short)) - title_numbers("\n".join(body[k] for k in cited))
        if unsupported:
            findings.append("标题或封面数字未出现在对应证据段落：" + "、".join(sorted(unsupported)))
        if modern:
            check_experiment(a, record, folder, evidence, findings)
    media = {}
    animated = []
    for asset in seq(m.get("assets")):
        if not isinstance(asset, dict) or (asset.get("kind") != "cover" and asset.get("embed_in_body") is False):
            continue
        key = text(asset.get("asset_id"))
        if asset.get("kind") == "gif":
            animated.append(key)
        # Exclude CDN URLs, encodings of relative paths and upload status. Content bytes must match.
        hashes = [local_digest(folder, asset.get("file"))]
        if asset.get("kind") == "cover":
            hashes.append(local_digest(folder, asset.get("square_file")))
        if not all(hashes):
            findings.append(f"{key} 的素材不可读，不能锁定当前稿件")
        media[key] = [asset.get("kind"), hashes, asset.get("placement"), asset.get("alt")]
    if len(animated) < 2:
        findings.append("每篇至少两张不同的正文动图")
    if record:
        changes = []
        for k in animated:
            role = obj(obj(record.get("gif_roles")).get(k))
            changes.append(text(role.get("change")))
            if role.get("kind") not in GIF_KINDS or not text(role.get("change")):
                findings.append(f"{k} 需要实际变化和动图职责")
        if not distinct_strings(changes):
            findings.append("动图的变化描述为空或重复，不能用同一动作凑数")
    lock = digest({
        "article": {k: a.get(k) for k in ("pipeline_version", "issue_id", "article_id", "batch_role", "title",
                    "author", "summary", "format_type", "column", "source_level", "evidence_mode", "body",
                    "engagement_question", "follow_prompt", "lead_magnet_keyword", "lead_magnet_ready")},
        "short_title": short, "media": media, "evidence": evidence,
        # Preserve all existing approvals for the original short-title contract.
        **({"cover_text_mode": "scene"} if cover.get("cover_text_mode") == "scene" else {}),
        "reader_links": sorted(view.links), "visible_text": digest("".join(view.chunks)),
        "record": {k: v for k, v in record.items() if k != "approval"}
    })
    if record:
        review = obj(record.get("approval"))
        if (review.get("digest") != lock or not text(review.get("reviewer"))
                or review.get("title_evidence_checked") is not True or review.get("privacy_checked") is not True):
            findings.append("当前版本缺少有效的标题与隐私复核。审阅后填写 approval，改稿或换图后旧审核失效。")
    return {"status": "blocked" if errors else "pass" if modern and strict else "review",
            "article_id": a.get("article_id"), "digest": lock, "errors": errors, "warnings": warnings,
            "column_suggestion": suggestion["column"], "review_only": not (strict and modern)}


def check_experiment(a, record, folder, evidence, findings):
    mode = a.get("evidence_mode")
    if mode == "public_source":
        if a.get("source_level") != "L2":
            findings.append("仅公开资料，成稿来源应标 L2")
        if (a.get("column") == TEST or a.get("format_type") == "review"
                or a.get("article_archetype") in ("investigation_experiment", "product_experience")):
            findings.append("独立实测或产品体验需要实际运行记录")
        return
    exp = obj(record.get("experiment"))
    expected = {"assistant_test": ("assistant",), "author_test": ("author",),
                "mixed": ("assistant", "author", "both")}
    if a.get("source_level") != "L1" or exp.get("executor") not in expected.get(mode, ()):
        findings.append("实测须标 L1 且实际执行人应与 evidence_mode 一致")
    if any(not text(exp.get(k)) for k in ("task", "environment", "expected", "observed", "boundary")):
        findings.append("补齐实验任务、环境、事先判据、观察结果与适用边界")
    files = seq(exp.get("artifacts"))
    valid = False
    for item in files:
        sha = local_digest(folder, item)
        if sha and text(item) not in ("editorial.json", "article-input.json", "asset-manifest.json",
                                      "article.wechat.html", "layout-report.json"):
            evidence[item] = sha
            valid = True
        else:
            findings.append("实测原件缺失或引用了本篇成稿本身")
    if not valid:
        findings.append("实测需至少一份可复核的本地实验原件")
    if exp.get("executor") == "assistant" and re.search(r"我(?:亲自|亲手|本人|亲测)|我实测", text(a.get("title")) +
            "".join(text(obj(b).get("text")) for b in seq(a.get("body")))):
        findings.append("助手实跑不能署成博主本人亲测")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "route", "blind", "audit", "shortlist", "topic-blind"):
        cmd = commands.add_parser(name)
        cmd.add_argument("path", type=Path, help="文章目录；shortlist、topic-blind 使用候选 JSON 路径")
        cmd.add_argument("--out", type=Path, help="另存 JSON，不覆盖已存在文件")
        if name == "audit":
            cmd.add_argument("--strict", action="store_true")
        if name == "shortlist":
            cmd.add_argument("--feedback", type=Path)
            cmd.add_argument("--initial", type=Path, help="原始初选结果，复选时核对候选和初分")
    args = parser.parse_args(argv)
    try:
        if args.command == "topic-blind":
            data = load(args.path)
            result = topic_cards(data if isinstance(data, list) else obj(data).get("candidates"))
        elif args.command == "shortlist":
            data = load(args.path)
            feedback = None
            if args.feedback:
                source = obj(load(args.feedback))
                if source.get("mode") != "live":
                    raise ValueError("复盘输入须为 live。演示数据不能参与真实选题。")
                feedback = [x for x in seq(source.get("feedback")) if text(x)]
            result = shortlist(data if isinstance(data, list) else obj(data).get("candidates"), args.path.parent, feedback,
                               load(args.initial) if args.initial else None)
        elif args.command == "audit":
            result = audit(args.path, args.strict)
        elif args.command == "blind":
            result = blind(obj(load(args.path / "editorial.json")))
        elif args.command == "route":
            result = route(load(args.path / "article-input.json"))
        else:
            result = template(*parts(args.path))
        out = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf8") as f:
                f.write(out)
        else:
            print(out, end="")
        return 2 if result.get("errors") else 0
    except (ValueError, OSError, TypeError, KeyError) as error:
        print(json.dumps({"status": "blocked", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
