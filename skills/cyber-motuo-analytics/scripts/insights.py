"""Merge account-days separately from article snapshots and produce comparable insights."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from statistics import median
from hashlib import sha256
import json
import re
from wx_tables import METRICS, normal, get_column

UTC8 = timezone(timedelta(hours=8))
VERSION = "3.0.0"


def now():
    return datetime.now(UTC8).isoformat(timespec="seconds")


def blob(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def hashkey(v):
    return sha256(blob(v).encode("utf8")).hexdigest()


def iso_day(s):
    return date.fromisoformat(s[:10])


def filled(a, fields):
    return {k: a.get(k) for k in fields}


def med(a, key):
    nums = [v[key] for v in a if v.get(key) is not None]
    return median(nums) if nums else None


def matching(a, catalog):
    direct = [v for v in catalog if any(a.get(k) and a[k] == v.get(k) for k in ("msgid", "url"))]
    if direct:
        return direct
    likely = [
        v
        for v in catalog
        if normal(v["title"]) == normal(a["title"])
        and not any(a.get(k) and v.get(k) and a[k] != v[k] for k in ("role", "url", "msgid"))
    ]
    return [
        x
        for x in likely
        if (not x.get("published_at") or x["published_at"][:10] == a["published_at"][:10])
    ]


def merge(db):
    """Raw rows are retained per import. Never add cumulative article snapshots."""
    catalog = [
        json.loads(r[0]) for r in db.execute("SELECT payload FROM catalog ORDER BY issue_id DESC, role")
    ]
    for row in catalog:
        row["column"] = get_column(row.get("column"))
    snapshots = defaultdict(list)
    daily = {}
    warnings = []
    q = """SELECT s.kind,s.payload,i.id,i.name,i.ingested,i.captured
         FROM stats s JOIN imports i ON s.import_id=i.id
         ORDER BY i.captured,i.id,s.id"""
    for kind, payload, import_id, file, ingested, captured in db.execute(q):
        a = json.loads(payload)
        a.update(source=file, imported_at=ingested, captured_at=captured, import_id=import_id)
        if kind == "daily":
            day = a["date"]
            entry = daily.setdefault(day, {"date": day, "sources": {}})
            for k in METRICS:
                if a.get(k) is None:
                    continue
                if entry.get(k) is not None and entry[k] != a[k]:
                    warnings.append(f"{day} 账号日指标 {k} 在不同记录中不一致，取后采集值")
                entry[k] = a[k]
                entry["sources"][k] = file
        else:
            a["column"] = get_column(a.get("column"))
            a["as_of"] = a["stat_date"] or captured[:10]
            base = (a["published_at"][:10], normal(a["title"]))
            snapshots[base].append(a)
    rows = []
    history = []
    joins = Counter()
    for label, bucket in snapshots.items():
        # Use an export's stable ID or URL first. Do not infer identity from matching metrics.
        linked = defaultdict(set)
        for a in bucket:
            if a.get("url") and a.get("msgid"):
                linked[a["url"]].add(a["msgid"])
        for a in bucket:
            ids = linked.get(a.get("url"), set())
            a["stable"] = a.get("msgid") or (next(iter(ids)) if len(ids) == 1 else None) or a.get("url")
        keys = {a["stable"] for a in bucket if a["stable"]}
        roles = {a["role"] for a in bucket if a.get("role")}
        times = {a["published_at"] for a in bucket if len(a["published_at"]) > 10}
        for a in bucket:
            stable = a.pop("stable")
            if stable:
                key = ["wx", stable]
            elif len(keys) == 1 and len(roles) < 2 and len(times) < 2:
                key = ["wx", next(iter(keys))]
            elif keys:
                warnings.append(f"{label[0]} 同题记录存在多个标识，未合并缺标识行，见导入历史")
                continue
            else:
                key = [
                    "fallback",
                    label,
                    a["role"] if len(roles) > 1 else None,
                    a["published_at"] if len(times) > 1 else None,
                ]
            a["key"] = hashkey(key)[:24]
            a["identity_quality"] = "platform" if key[0] == "wx" else "title_date"
            history.append(a)
    bykey = defaultdict(list)
    for a in history:
        bykey[a["key"]].append(a)
    for key, versions in bykey.items():
        versions.sort(
            key=lambda v: (
                v["as_of"],
                bool(v.get("stat_date")),
                v["captured_at"],
                v["import_id"],
                v["line"],
            )
        )
        last = versions[-1]
        same = [
            v for v in versions if v["as_of"] == last["as_of"] and v["import_id"] == last["import_id"]
        ]
        conflict = any(any(v.get(k) != last.get(k) for k in METRICS) for v in same)
        if conflict:
            warnings.append(
                f"{last['as_of']} 同一文件中同文指标冲突，已从汇总隔离，查看原表 {last['source']}"
            )
            continue
        item = filled(
            last,
            (
                "key",
                "title",
                "url",
                "msgid",
                "published_at",
                "stat_date",
                "as_of",
                "source",
                "sheet",
                "line",
                "identity_quality",
                "role",
                "column",
                *METRICS,
            ),
        )
        item["snapshot_count"] = len(versions)
        item.update(
            dict.fromkeys(
                (
                    "issue_id",
                    "article_id",
                    "type",
                    "word_count",
                    "image_count",
                    "gif_count",
                    "format_type",
                    "evidence_mode",
                    "cover_playbook",
                    "headline_playbook",
                )
            )
        )
        matches = matching(item, catalog)
        if len(matches) == 1:
            candidate = matches[0]
            item.update(
                {
                    k: candidate.get(k)
                    for k in (
                        "article_id",
                        "issue_id",
                        "type",
                        "word_count",
                        "image_count",
                        "gif_count",
                        "format_type",
                        "evidence_mode",
                        "cover_playbook",
                        "headline_playbook",
                    )
                }
            )
            for k in ("column", "role"):
                if item.get(k) and candidate.get(k) and item[k] != candidate[k]:
                    warnings.append(
                        f"发布记录与计划的 {k} 不一致，使用报表值，见 {candidate['article_id']}"
                    )
                item[k] = item.get(k) or candidate.get(k)
            if any(item.get(k) and item[k] == candidate.get(k) for k in ("url", "msgid")):
                item["match"] = "platform"
            else:
                item["match"] = "title_only"
            joins[(candidate["issue_id"], candidate["article_id"])] += 1
        elif matches:
            item["match"] = "ambiguous"
            warnings.append(f"{label_safe(item)} 对应多篇草稿，未自动关联")
        else:
            item["match"] = "unmatched"
        item["age_days"] = (
            (iso_day(item["stat_date"]) - iso_day(item["published_at"])).days
            if item["stat_date"]
            else None
        )
        rows.append(item)
    for item in rows:
        if item["match"] == "title_only" and joins[(item["issue_id"], item["article_id"])] > 1:
            warnings.append(f"{label_safe(item)} 多篇同名发表记录共享草稿，未自动关联")
            item["match"] = "ambiguous"
            for k in (
                "issue_id",
                "article_id",
                "type",
                "word_count",
                "image_count",
                "gif_count",
                "format_type",
                "evidence_mode",
                "cover_playbook",
                "headline_playbook",
            ):
                item[k] = None
            raw = bykey[item["key"]][-1]
            for k in ("role", "column"):
                item[k] = raw.get(k)
    unknown = sum(a["stat_date"] is None for a in rows)
    if unknown:
        warnings.append(f"{unknown} 篇没有统计截止日，快照日仅代表文件采集日，不参与同龄比较")
    tentative = sum(a["match"] == "title_only" for a in rows)
    if tentative and db.execute("SELECT v FROM meta WHERE k='mode'").fetchone()[0] != "demo":
        warnings.append(f"{tentative} 篇按唯一同名稿关联，稿件版位与栏目属于待核对的编辑标注")
    days = []
    for d in sorted(daily):
        entry = daily[d]
        for k in METRICS:
            entry.setdefault(k, None)
        if entry["net_followers"] is None and entry["new_followers"] is not None and entry["unfollows"] is not None:
            entry["net_followers"] = entry["new_followers"] - entry["unfollows"]
        days.append(entry)
    return sorted(rows, key=lambda a: a["published_at"], reverse=True), days, catalog, warnings


def label_safe(item):
    return f"{item['published_at'][:10]} {item['key'][:8]}"


def eligible_sample(a):
    """Use only paired measurements and verifiable segmentation from the export."""
    return (
        a.get("match") not in ("title_only", "ambiguous")
        and bool(a.get("column"))
        and bool(a.get("role"))
        and a.get("age_days") is not None
        and a.get("reads") is not None
        and a.get("completion_rate") is not None
    )


def infer(articles, mode):
    groups = defaultdict(list)
    for a in articles:
        if not eligible_sample(a):
            continue
        groups[a["role"], a["column"], a["age_days"]].append(a)
    plain = []
    feedback = []
    for (role, column, age), items in sorted(groups.items()):
        if len(items) < 5:
            continue
        g = {
            "role": role,
            "column": column,
            "age_days": age,
            "n": len(items),
            "median_reads": med(items, "reads"),
            "median_completion_rate": med(items, "completion_rate"),
        }
        for k in ("reads", "completion_rate"):
            g[k + "_n"] = sum(i.get(k) is not None for i in items)
        plain.append(g)
    if mode == "demo":
        feedback.append("演示数据仅供测试，禁止用于正式选题。")
    elif not articles:
        feedback.append("暂无真实发表明细。先导入公众号已发表内容列表，草稿只参与匹配。")
    else:
        for (role, col, age), samples in sorted(groups.items(), key=lambda p: len(p[1]), reverse=True):
            pairs = [a for a in samples if a["completion_rate"] is not None and a["reads"] is not None]
            if len(pairs) < 5:
                continue
            r, c = med(pairs, "reads"), med(pairs, "completion_rate")
            loc = {"lead": "头条", "support_1": "次条一", "support_2": "次条二"}[role]
            f = f"{col} · {loc} 周期为发表日后第 {age} 天止，{len(pairs)} 篇阅读人数中位数 {r:g}，完读中位数 {c:.1%}。"
            if any(a["reads"] < r and a["completion_rate"] > c for a in pairs):
                f += "有文章阅读人数偏低、完读高于组内中位数。先核对送达与来源，再单独试验标题。"
            elif any(a["reads"] > r and a["completion_rate"] < c for a in pairs):
                f += "有文章阅读人数偏高、完读低于组内中位数。优先核对标题承诺与首屏是否对应。"
            else:
                f += "下期保持版位和分发条件，只测试首屏证据图的位置。"
            feedback.append(f)
            if len(feedback) >= 3:
                break
        if not feedback:
            feedback.append(
                f"已有 {len(articles)} 篇发表记录，同栏目、同版位、同统计天数且有阅读和完成率的可信样本不足 5 篇。先补齐元数据与同龄样本，不据此调整选题权重。"
            )
    return plain, feedback


def time_cohorts(articles):
    # A natural-day window is not exactly the same observation time after sending.
    # Require more than one sufficiently populated hour before suggesting a follow-up test.
    groups = defaultdict(lambda: defaultdict(list))
    for a in articles:
        t = a.get('published_at') or ''
        if len(t) < 16 or t[10] != "T" or not eligible_sample(a):
            continue
        key = (a['role'], a['column'], a['age_days'])
        groups[key][t[11:13]].append(a)
    out=[]
    for (role, column, age), hours in sorted(groups.items()):
        valid = {h:v for h,v in hours.items() if len(v)>=5 and len({x['published_at'][:10] for x in v})>=5}
        if len(valid)<2:
            continue
        options = sorted([dict(hour=int(h),n=len(v),reads=med(v,'reads'),completion=med(v,'completion_rate')) for h,v in valid.items()],
                         key=lambda x:(-x['reads'],x['hour']))
        out.append(dict(role=role,column=column,age_days=age,options=options))
    return out


def export(db):
    mode = db.execute("SELECT v FROM meta WHERE k='mode'").fetchone()[0]
    rows, days, cat, ws = merge(db)
    groups, feedback = infer(rows, mode)
    windows = time_cohorts(rows)
    if windows and mode=='live':
        w = windows[0]
        label = {'lead':'头条','support_1':'次条一','support_2':'次条二'}.get(w['role'],w['role'])
        hours = '、'.join(f"{x['hour']}点档（{x['n']}篇）" for x in w['options'][:2])
        feedback.append(f"{w['column']} {label} 同统计日龄可试 {hours}。只建议轮换验证，需控制题材与触达人数。")

    imports = []
    for ident, name, ingested, count, msg, captured in db.execute(
        "SELECT id,name,ingested,rows,warnings,captured FROM imports ORDER BY id DESC"
    ):
        imports.append(dict(id=ident, file=name, imported_at=ingested, captured_at=captured, rows=count))
        ws.extend(f"{name} {w}" for w in json.loads(msg))
    return dict(
        version=VERSION,
        mode=mode,
        generated_at=now(),
        articles=rows,
        time_windows=windows,
        daily=days,
        catalog=cat,
        groups=groups,
        feedback=feedback,
        warnings=list(dict.fromkeys(ws)),
        imports=imports,
    )


def markdown(data, period, end):
    dates = [a["published_at"][:10] for a in data["articles"]] + [d["date"] for d in data["daily"]]
    last = date.fromisoformat(end or max(dates, default=now()[:10]))
    start = last - timedelta(days={"day": 0, "week": 6, "month": 29}[period])
    in_window = lambda s: start <= iso_day(s) <= last
    articles = [a for a in data["articles"] if in_window(a["published_at"])]
    days = [d for d in data["daily"] if in_window(d["date"])]

    def fmt(n, pct=False):
        if n is None:
            return "—"
        return f"{n:.1%}" if pct else f"{n:g}"

    def safe(s):
        return (
            re.sub(r"[\r\n]+", " ", str(s))
            .replace("|", "｜")
            .replace("<", "＜")
            .replace(">", "＞")
            .replace("[", "［")
            .replace("]", "］")
        )

    kind = {"day": "日报", "week": "周报", "month": "近 30 天报告"}[period]
    lines = [
        f"# 赛博墨拓 · {kind}" + ("（虚构演示）" if data["mode"] == "demo" else ""),
        "",
        f"北京时间 {start} 至 {last}，含起止日。",
        "",
        f"窗口内发表 {len(articles)} 篇，取得 {len(days)} 天账号日报。文章显示当前可用的最新累计快照，统计截止日逐行列出，可能晚于所选发表窗口。缺值显示为 —。",
        "",
        "## 发表内容",
        "",
        "| 标题 | 版位 | 专栏 | 统计截止 | 阅读人数 | 分享人数 | 完成率 | 读后关注 |",
        "|---|---|---|---|---:|---:|---:|---:|",
    ]
    for a in articles:
        pos = {"lead": "头条", "support_1": "次条一", "support_2": "次条二"}.get(a["role"], "—")
        lines.append(
            f"| {safe(a['title'])} | {pos} | {a['column'] or '—'} | {a['stat_date'] or '—'} | {fmt(a['reads'])} | {fmt(a['shares'])} | {fmt(a['completion_rate'], True)} | {fmt(a['follows'])} |"
        )
    lines.extend(
        [
            "",
            "## 账号趋势",
            "",
            "| 日期 | 阅读人数 | 分享人数 | 新增 | 取关 | 净增 | 累计关注 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for d in days:
        lines.append(
            "| "
            + d["date"]
            + " | "
            + " | ".join(
                fmt(d.get(k))
                for k in ("reads", "shares", "new_followers", "unfollows", "net_followers", "followers")
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## 下次可验证的改动",
            "",
            *["- " + s for s in infer(articles, data["mode"])[1]],
            "",
            "自然日数据不能证明精确发布后 48 小时表现。账号净增不分摊给单篇。仅比较同版位、同栏目和同统计天数，分发渠道、题材、曝光人数等差异需另核。",
        ]
    )
    if data["warnings"]:
        lines.extend(["", "## 数据提醒（全库）", "", *["- " + safe(w) for w in data["warnings"][:20]]])
    return "\n".join(lines) + "\n"
