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
WEIGHTS = (20, 25, 20, 15, 15, 5)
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


def score(values):
    if len(seq(values)) != 6 or any(type(n) not in (int, float) or not 0 <= n <= 5 for n in values):
        raise ValueError("scores 依次为新闻、传播、增量、读者、可信度、视觉的六个 0–5 分")
    return round(sum(x*w/5 for x, w in zip(values, WEIGHTS)), 2)


def shortlist(candidates, root, feedback=None):
    """Rank research leads separately from evidence-backed stories."""
    if not isinstance(candidates, list):
        raise ValueError("候选文件应为数组，或含 candidates 数组")
    queue, verified, waiting = [], [], []
    ids = set()
    for c in candidates:
        if not isinstance(c, dict) or any(not text(c.get(k)) for k in ("id", "event", "question", "benefit")):
            raise ValueError("候选缺少 id / event / question / benefit")
        key = text(c["id"])
        if key in ids:
            raise ValueError("重复候选 ID " + key)
        ids.add(key)
        if c.get("channel") not in CHANNELS or c.get("column") not in COLUMNS:
            raise ValueError(key + " 的来源渠道或专栏不在约定范围")
        hkr = c.get("hkr")
        if len(seq(hkr)) != 3 or any(type(x) is not bool for x in hkr):
            raise ValueError(key + " 的 hkr 需分别给出三个布尔值")
        if sum(hkr) < 2:
            waiting.append({"id": key, "reason": "读者问题、意外或知识增量不足，换角度"})
            continue
        row = {k: c[k] for k in ("id", "event", "question", "benefit", "column", "channel")}
        row["initial_score"] = score(c.get("scores"))
        queue.append(row)
        result = obj(c.get("result"))
        refs = seq(result.get("evidence"))
        local = [local_digest(root, v) for v in refs if not is_public_url(v)]
        checked = all(result.get(k) is True for k in ("verified", "privacy_ok", "rights_ok"))
        need_test = c["column"] == TEST or c["channel"] == "experiment"
        if not (checked and text(result.get("finding")) and refs and all(local)
                and (not need_test or (local and result.get("executor") in ("assistant", "author")))):
            waiting.append({"id": key, "reason": "待原始依据、小样结果、授权或隐私复核"})
            continue
        bonus = 5 if result.get("executor") == "author" and local else 0
        value = score(result.get("scores"))
        verified.append({**row, "finding": result["finding"], "final_score": value + bonus,
                         "base_score": value, "author_bonus": bonus})
    queue.sort(key=lambda r: -r["initial_score"])
    # Never let one score crowd out every proposed original test.
    sample = next((r for r in queue if r["channel"] == "experiment"), None)
    research = queue[:6]
    if sample and sample not in research:
        research = research[:5] + [sample]
    ranked = sorted(verified, key=lambda r: -r["final_score"])
    picks, events, benefits = [], set(), set()
    for row in ranked:
        event, benefit = normal(row["event"]), normal(row["benefit"])
        if event in events or benefit in benefits:
            continue
        picks.append({**row, "batch_role": ROLES[len(picks)]})
        events.add(event)
        benefits.add(benefit)
        if len(picks) == 3:
            break
    return {"candidate_count": len(candidates), "research_queue": research, "ranking": ranked,
            "recommended": picks, "missing_positions": list(ROLES[len(picks):]), "pending": waiting,
            "feedback": seq(feedback)[:2], "note": "建议顺序供复核。历史反馈只提问题，不直接加分，未验证的选题不得成刊。"}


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


def cover_text(m):
    return next((text(x.get("cover_short_title")) for x in seq(m.get("assets"))
                 if isinstance(x, dict) and x.get("kind") == "cover"), "")


def template(a, m):
    return {
        "article_id": a.get("article_id"), "title": a.get("title"), "short_title": cover_text(m),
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
            "prompt": "只按拟定读者身份选择一条或弃选。复述点开后期待看到的证据、风险与不懂的词。"}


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
    if not 2 <= len(normal(short)) <= 8:
        findings.append("封面需要 2–8 字的短标题")
    if title != text(m.get("article_title")) or (a.get("cover_short_title") and short != text(a.get("cover_short_title"))):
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
        reviews = seq(record.get("blind_reviews"))
        if not reviews or not all(all(text(obj(r).get(k)) for k in ("audience", "reviewer", "expectation", "risk"))
                                  and obj(r).get("pick") in choices + ["弃选"] for r in reviews):
            findings.append("至少一次独立盲读，须记录读者、选择、预期与风险")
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
                    host = urlsplit(ref).hostname.lower()
                    if host == "aihot.news" or host.endswith(".aihot.news"):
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
    for name in ("init", "route", "blind", "audit", "shortlist"):
        cmd = commands.add_parser(name)
        cmd.add_argument("path", type=Path, help="文章目录；shortlist 使用候选 JSON 路径")
        cmd.add_argument("--out", type=Path, help="另存 JSON，不覆盖已存在文件")
        if name == "audit":
            cmd.add_argument("--strict", action="store_true")
        if name == "shortlist":
            cmd.add_argument("--feedback", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "shortlist":
            data = load(args.path)
            feedback = None
            if args.feedback:
                source = obj(load(args.feedback))
                if source.get("mode") != "live":
                    raise ValueError("复盘输入须为 live。演示数据不能参与真实选题。")
                feedback = [x for x in seq(source.get("feedback")) if text(x)]
            result = shortlist(data if isinstance(data, list) else obj(data).get("candidates"), args.path.parent, feedback)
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
