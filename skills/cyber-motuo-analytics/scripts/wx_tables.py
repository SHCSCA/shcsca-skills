"""WeChat export reader. Restrict local ingestion to known tabular data, never evaluate formulas."""

import csv
import io
import re
import unicodedata
import zipfile
from datetime import date, datetime, time, timedelta
from html.parser import HTMLParser
from itertools import chain, islice
from math import isfinite
from urllib.parse import parse_qsl, urlencode, urlsplit

COLUMNS = ("AI 前沿解读", "AI 深度实测", "AI 工具与教程", "AI 商业探索", "AI 电商实战")
ROLES = ("lead", "support_1", "support_2")
FORMATS = (".xlsx", ".csv", ".tsv", ".xls")
MISSING = {"", "—", "-", "--", "–", "/", "暂无", "暂无数据", "未提供", "null", "n/a", "na", "nan"}
SCAN_NAME = re.compile(
    r"公众号|微信公众|微信[ _-]?(?:文章|图文|内容|数据|导出|粉丝|报表)|图文(?:分析|群发|消息|数据|阅读)|已发表内容|已通知内容|内容分析|用户分析|用户增长|粉丝增长|用户增减|内容数据|文章数据|内容概览|阅读数据|消息分析|数据明细|单篇|文章详情|图文详情|文章趋势|图文趋势|wechat|weixin",
    re.I,
)
FIELDS = {
    "title": "内容标题|图文标题|图文消息标题|标题|文章标题|文章名称|标题名称|作品标题|消息标题|发表内容标题|内容名称|title",
    "published_at": "发表时间|文章发表时间|文章发布时间|发布时间|首次发布时间|群发时间|推送时间|发表日期|发布日期|群发日期|推送日期|发文时间|发送时间|发文日期|published_at",
    "date": "统计截止日期|统计截止时间|数据截止时间|日期|时间|数据日期|统计日期|统计时间|统计日|截止日期|截至日期|数据统计日期|数据截止日期|stat_date|date|ref_date",
    "url": "图文链接|文章链接|原文地址|文章地址|内容链接|链接|图文页链接|文章URL|content_url|url",
    "role": "推送位置|所在位置|版位|文章位置|图文位置|位置|推送顺序|图文顺序|群发位置|消息位置|是否头条|batch_role|role",
    "column": "专栏|合集|所属合集|栏目|column",
    "msgid": "msgid|消息ID|图文消息ID",
    "reads": "总阅读人数|阅读总人数|阅读人数|图文阅读人数|图文页阅读人数|图文页阅读总人数|文章阅读人数|图文页阅读(人数)|内容阅读人数|阅读用户数|阅读人数(人)|全部阅读人数|阅读(人数)|read_user|reads",
    "views": "总阅读次数|阅读总次数|图文阅读次数|图文页阅读次数|阅读次数|阅读量|阅读次数(次)|阅读(次数)|图文页阅读(次数)|read_count|views",
    "shares": "转发人数|总分享人数|分享人数|分享转发人数|转发分享人数|分享用户数|分享(人数)|分享人数(人)|share_user|shares",
    "share_count": "总分享次数|分享次数|分享转发次数|转发次数|分享(次数)|share_count",
    "favorites": "收藏人数|微信收藏人数|总收藏人数|收藏(人数)|collection_user|favorites",
    "favorite_count": "收藏次数|微信收藏次数|favorite_count",
    "likes": "点赞人数|点赞用户数|拇指赞人数|点赞(人数)|点赞用户|like_user|likes",
    "like_count": "点赞次数|点赞数|赞数|like_count",
    "comments": "留言数|留言条数|评论数|评论条数|comment_count|comments",
    "follows": "阅读后关注人数|阅读后关注|阅读后关注用户数|读后关注人数|read_subscribe_user|follows",
    "recommendations": "在看人数|爱心赞人数|推荐人数|zaikan_user",
    "delivered": "送达人数|群发送达人数|推送人数|送达用户数|送达(人数)|delivered",
    "completion_rate": "读完率|完读率|阅读完成率|阅读完读率|图文完读率|read_finish_rate|completion_rate",
    "open_rate": "打开率|图文打开率|推送打开率|公众号消息打开率|open_rate",
    "delivery_read_rate": "阅读送达率|read_delivery_rate|delivery_read_rate",
    "average_seconds": "平均阅读时长(秒)|平均阅读时长(s)|人均阅读时长(秒)|average_seconds",
    "minutes": "平均阅读时长(分钟)|平均阅读时长(分)|平均阅读时长(min)|人均阅读时长(分钟)|read_avg_activetime",
    "duration": "平均阅读时长|人均阅读时长",
    "followers": "累计关注人数|累积关注人数|累计关注用户数|累计用户数|累计粉丝数|累计关注|总用户数|关注总人数|总关注人数|粉丝总数|累计人数|cumulate_user|followers",
    "new_followers": "新关注人数|新增关注人数|新增关注|新关注|新关注用户数|新增用户数|新增粉丝数|新增粉丝|new_user|new_followers",
    "unfollows": "取消关注人数|取消关注|取消关注用户数|取关人数|取消关注数|取关用户数|流失用户数|cancel_user|unfollows",
    "net_followers": "净增关注人数|净增人数|净增关注|净增关注用户数|净增用户数|净增粉丝数|净增粉丝|net_followers",
    "scope": "阅读来源|来源|场景|阅读场景|关注来源|渠道|用户来源|统计范围|场景名称|渠道名称|用户渠道|来源渠道|scene_desc|user_source",
}
AUDIENCE = ("followers", "new_followers", "unfollows", "net_followers")
METRICS = tuple(k for k in list(FIELDS)[7:] if k != "scope")
DEMO_MARK = "赛博墨拓示例数据仅供演示"


class DataError(ValueError):
    pass


class QuarantineError(DataError):
    """A likely article detail file that must not feed account-level totals."""


DETAIL_RE = re.compile(
    r"单篇|单条(?:内容|图文|消息|文章|分析)|单个(?:内容|图文|文章)|"
    r"(?:文章|图文|作品)(?:数据|阅读|分析|统计)?(?:详情|详单|趋势)|"
    r"(?:内容|消息)详情|(?:文章|图文|内容)(?:标题|链接)[:：]|"
    r"mp[.]weixin[.]qq[.]com/s(?:[/?]|$)|article[_ -]?(?:detail|trend)",
    re.I,
)


def clean(v):
    return unicodedata.normalize("NFKC", str(v)).strip() if v is not None else ""


def normal(v):
    return re.sub(r"\s+", "", clean(v)).casefold()


def token(v):
    return re.sub(r"[\s_*:：%()\[\]【】/（）、-]", "", normal(v))


ALIASES = {token(name): k for k, v in FIELDS.items() for name in v.split("|")}
COLMAP = {
    **{normal(x): x for x in COLUMNS},
    "ai前沿": COLUMNS[0],
    "ai实测": COLUMNS[1],
    "ai轻应用": COLUMNS[2],
    "ai商业洞察": COLUMNS[3],
    "ai电商": COLUMNS[4],
}


def get_column(s):
    return COLMAP.get(normal(s))


def get_role(s):
    return {
        "头条": "lead",
        "主文": "lead",
        "主稿": "lead",
        "主条": "lead",
        "1": "lead",
        "1.0": "lead",
        "是": "lead",
        "首条": "lead",
        "2": "support_1",
        "2.0": "support_1",
        "次条一": "support_1",
        "次条1": "support_1",
        "第2条": "support_1",
        "第二条": "support_1",
        "二条": "support_1",
        "从一": "support_1",
        "3": "support_2",
        "3.0": "support_2",
        "次条二": "support_2",
        "次条2": "support_2",
        "第3条": "support_2",
        "第三条": "support_2",
        "三条": "support_2",
        "从二": "support_2",
        **{v: v for v in ROLES},
    }.get(normal(s))


def as_date(v):
    if isinstance(v, datetime):
        d = v
    elif isinstance(v, date):
        d = datetime.combine(v, time())
    else:
        s = clean(v).replace("年", "-").replace("月", "-").replace("日", " ").replace("/", "-")
        if re.fullmatch(r"\d{5}(?:\.\d+)?", s):
            d = datetime(1899, 12, 30) + timedelta(days=float(s))
        else:
            if re.fullmatch(r"\d{8}", s):
                s = f"{s[:4]}-{s[4:6]}-{s[6:]}"
            m = re.fullmatch(
                r"(\d{4})[-.](\d{1,2})[-.](\d{1,2})(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?", s.strip()
            )
            if not m:
                raise DataError("日期缺少年或格式不支持")
            d = datetime(*[int(x or 0) for x in m.groups()])
    if not 2012 <= d.year <= 2100:
        raise DataError("日期超出范围")
    return d.isoformat(timespec="seconds") if d.time() != time() else d.date().isoformat()


def metric(key, v, header):
    s = clean(v).lower()
    if s in MISSING:
        return None
    if key in ("minutes", "duration", "average_seconds"):
        if isinstance(v, time):
            return v.hour * 3600 + v.minute * 60 + v.second
        if isinstance(v, timedelta):
            return v.total_seconds()
        units = re.fullmatch(r"(?:(\d+)分(?:钟)?)?([\d.]+)秒", s.replace(" ", ""))
        if units:
            return 60 * int(units.group(1) or 0) + float(units.group(2))
        if re.fullmatch(r"\d+(?::[0-5]\d){1,2}", s):
            return sum(int(x) * 60**i for i, x in enumerate(reversed(s.split(":"))))
        if key == "duration":
            raise DataError("平均时长缺失单位")
        n = float(s) * (60 if key == "minutes" else 1)
        if not isfinite(n) or n < 0:
            raise DataError("时长异常")
        return round(n, 4)
    if key.endswith("_rate"):
        n = float(s.rstrip("%"))
        # Excel percentage cells are stored as fractions, text values keep their sign.
        if s.endswith("%") or n > 1 or (not isinstance(v, (int, float)) and "%" in clean(header)):
            n /= 100
        if not isfinite(n) or not 0 <= n <= 1:
            raise DataError("比例超出范围")
        return n
    s = s.removesuffix("人").removesuffix("次").removesuffix("条")
    if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.0+)?", s):
        raise DataError("人数或次数缺少精确数值")
    n = int(s.replace(",", "").split(".")[0])
    if abs(n) > 9_007_199_254_740_991 or (n < 0 and key != "net_followers"):
        raise DataError("不合理的计数值")
    return n


def public_url(raw):
    # Do not retain login URLs or any query credentials.
    try:
        x = urlsplit(clean(raw))
    except ValueError:
        return None
    if (
        x.scheme not in ("http", "https")
        or x.hostname != "mp.weixin.qq.com"
        or not re.fullmatch(r"/s(?:/[\w-]+)?", x.path)
    ):
        return None
    q = dict(parse_qsl(x.query))
    if x.path == "/s":
        if not all(q.get(k) for k in ("__biz", "mid", "idx", "sn")):
            return None
        return "https://mp.weixin.qq.com/s?" + urlencode({k: q[k] for k in ("__biz", "mid", "idx", "sn")})
    return "https://mp.weixin.qq.com" + x.path


class HTMLTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        if tag == "tr" and self.tables:
            self.tables[-1].append([])
        if tag in ("th", "td"):
            self.cell = ""

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.tables and self.tables[-1] and self.cell is not None:
            self.tables[-1][-1].append(self.cell)
            self.cell = None

    def handle_data(self, d):
        if self.cell is not None:
            self.cell += d


def read_tables(path, b):
    if b.startswith(b"PK"):
        import openpyxl

        with zipfile.ZipFile(io.BytesIO(b)) as zipped:
            if sum(f.file_size for f in zipped.infolist()) > 128 * 1024**2:
                raise DataError("工作簿解压后超过 128MB")
        with io.BytesIO(b) as data:
            wb = openpyxl.load_workbook(data, data_only=True, read_only=True, keep_links=False)
            try:
                for sheet in wb:
                    if sheet.sheet_state == "visible":
                        if (sheet.max_row or 0) > 100002 or (sheet.max_column or 0) > 384:
                            raise DataError("报表过大，请按月拆分")
                        yield sheet.title, sheet.values
            finally:
                wb.close()
    elif b[:4] == bytes.fromhex("D0CF11E0"):
        try:
            import xlrd
        except ImportError:
            import sys
            from pathlib import Path as DependencyPath
            local_lib = DependencyPath.home() / ".codex/motuo-private/python"
            if not local_lib.is_dir():
                raise DataError("二进制 xls 需另存 xlsx，或安装 xlrd")
            sys.path.append(str(local_lib))
            try:
                import xlrd
            except ImportError as exc:
                raise DataError("二进制 xls 需另存 xlsx，或安装 xlrd") from exc
            finally:
                sys.path.pop()
        wb = xlrd.open_workbook(file_contents=b)
        for sh in wb.sheets():

            def rows(sh):
                for r in range(sh.nrows):
                    yield [
                        xlrd.xldate_as_datetime(c.value, wb.datemode)
                        if c.ctype == xlrd.XL_CELL_DATE
                        else c.value
                        for c in sh.row(r)
                    ]

            yield sh.name, rows(sh)
    else:
        encs = ["utf-16"] if b.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "gb18030"]
        for enc in encs:
            try:
                t = b.decode(enc)
                break
            except UnicodeError:
                pass
        else:
            raise DataError("无法识别编码")
        if re.search(r"<table(?:\s|>)", t[:16384], re.I):
            h = HTMLTable()
            h.feed(t)
            for i, rows in enumerate(h.tables):
                yield "HTML" + str(i + 1), iter(rows)
        else:
            try:
                dialect = csv.Sniffer().sniff(t[:8192], delimiters=",\t;")
            except csv.Error:
                dialect = None
            rows = (
                csv.reader(io.StringIO(t, newline=""), dialect)
                if dialect
                else csv.reader(
                    io.StringIO(t, newline=""), delimiter=max((",", "\t", ";"), key=t[:8192].count)
                )
            )
            yield "文本", rows


def identify(head, prev=()):
    fields = {}
    duplicates = set()
    parent = ""
    for i, v in enumerate(head):
        if i < len(prev) and clean(prev[i]):
            parent = token(prev[i])
        h = token(v)
        key = ALIASES.get(h)
        if not key and h in ("人数", "次数", "用户数") and parent:
            key = ALIASES.get(parent + h)
        if not key and not h and prev and i < len(prev):
            key = ALIASES.get(token(prev[i]))
        if key:
            if key in fields:
                duplicates.add(key)
            fields[key] = i
    if "title" in fields and "published_at" in fields:
        kind = "article"
    elif "date" in fields and "title" not in fields:
        kind = "daily"
    else:
        return None
    if not set(fields).intersection(METRICS):
        return None
    if kind == "article" and not set(fields).intersection(
        {"reads", "views", "shares", "follows", "completion_rate", "delivered", "favorites"}
    ):
        return None
    return kind, fields, duplicates


def scan_header_allowed(name, cols, head):
    """Unattended scans require a marker in addition to known metrics."""
    normalized = normal(name)
    if re.search(r"小红书|微博|抖音|b站|哔哩哔哩|知乎|视频号|快手|头条号|百家号", normalized):
        return False
    if re.search(r"公众号|微信公众|已通知内容|已发表内容|图文群发|图文消息|wechatmp|weixinmp", normalized):
        return True
    labels = "".join(normal(k) for k in head)
    if re.search(r"微信收藏|阅读送达率|图文页|图文消息|公众号消息|在看人数|搜一搜|微信搜索", labels):
        return True
    if re.search(r"用户增长|用户增减|粉丝增长|用户分析", normalized):
        return {"new_followers", "unfollows", "followers"}.issubset(cols)
    if re.search(r"微信|wechat|weixin", normalized):
        return "reads" in cols and bool(set(cols) & {"shares", "views", "follows", "completion_rate"})
    return "reads" in cols and "follows" in cols and "delivered" in cols


def parse_table(sheet, rows, asof, strict_scan=False, filename=""):
    rows = iter(rows)
    start = list(islice(rows, 40))
    if not start:
        return [], [], False
    if any(DEMO_MARK in clean(v) for row in start for v in row):
        raise DataError("演示数据必须使用 demo 子命令")
    chosen = None
    for idx, row in enumerate(start):
        for prev in ([], start[idx - 1] if idx else []):
            ht = identify(row, prev)
            if not ht:
                continue
            kind, cols, dups = ht
            if dups:
                continue
            score = len(cols)
            if chosen is None or score > chosen[0]:
                chosen = (score, idx, kind, cols)
    # Missing an article identifier must not turn a per-article trend into an
    # account daily total. Inspect metadata only, never article text in data rows.
    end = chosen[1] if chosen else len(start)
    hints = [filename, sheet]
    hints.extend("".join(clean(v) for v in row if clean(v)) for row in start[:end])
    if (not chosen or chosen[2] != "article") and any(DETAIL_RE.search(normal(t)) for t in hints):
        return [], [f"{sheet} 单篇明细缺少文章标题或发表时间，已隔离，未计入账号日统计"], False
    if not chosen:
        return [], [], False
    score, idx, kind, cols = chosen
    if strict_scan and (
        score < (4 if kind == "article" else 3) or not scan_header_allowed(filename, cols, start[idx])
    ):
        return [], [], False
    if "scope" not in cols and any(
        t in normal(sheet) for t in ("来源分布", "阅读来源", "来源分析", "按渠道", "来源明细", "分渠道")
    ):
        return [], [], False
    head = start[idx]
    warnings = []
    out = []
    for number, row in enumerate(chain(start[idx + 1 :], rows), idx + 2):
        if number > 100002:
            raise DataError("行数过多，请拆分")

        def val(k):
            j = cols.get(k, len(row))
            return row[j] if j < len(row) else None

        def warn(reason):
            if len(warnings) < 25:
                warnings.append(f"{sheet} 第{number}行 {reason}")

        if not any(clean(x) for x in row):
            continue
        if "scope" in cols and normal(val("scope")) not in (
            "",
            "合计",
            "总计",
            "全部",
            "全部来源",
            "全部渠道",
            "汇总",
            "所有",
            "all",
        ):
            continue
        a = {}
        try:
            if kind == "article":
                title = str(val("title") or "").strip()
                if not title or clean(title) in {"总计", "汇总", "合计", "全部"}:
                    continue
                if len(title) > 512:
                    raise DataError("异常标题长度")
                msg = clean(val("msgid"))
                if not re.fullmatch(r"\d+_\d+", msg):
                    msg = None
                pub = as_date(val("published_at"))
                stat = as_date(val("date"))[:10] if normal(val("date")) not in MISSING else asof
                if stat and stat < pub[:10]:
                    raise DataError("统计截止日早于发表日")
                a.update(
                    title=title,
                    published_at=pub,
                    stat_date=stat,
                    url=public_url(val("url")),
                    msgid=msg,
                    role=get_role(val("role")) or (get_role(msg.split("_")[1]) if msg else None),
                    column=get_column(val("column")),
                )
            else:
                a["date"] = as_date(val("date"))[:10]
        except (ValueError, TypeError, OverflowError):
            warn("日期或标题异常，跳过")
            continue
        for k in METRICS:
            if k not in cols:
                continue
            field = "average_seconds" if k in ("duration", "minutes") else k
            try:
                a[field] = metric(k, val(k), head[cols[k]])
            except (ValueError, TypeError, OverflowError):
                a[field] = None
                warn(f"{k} 值或单位不明确，置空")
        if not any(a.get(k) is not None for k in (*METRICS, "average_seconds")):
            warn("没有可用指标，跳过")
            continue
        if kind == "daily" and a.get("new_followers") is not None and a.get("unfollows") is not None:
            delta = a["new_followers"] - a["unfollows"]
            if a.get("net_followers") is None:
                a["net_followers"] = delta
            elif a.get("net_followers") != delta:
                warn("原表净增与新增减取关不符，保留原值")
        a["sheet"] = sheet
        a["line"] = number
        out.append((kind, a))
    return out, warnings, True


def parse(path, b, asof=None, strict_scan=False):
    allrows = []
    warnings = []
    eligible = False
    for sheet, rows in read_tables(path, b):
        part, ws, ok = parse_table(sheet, rows, asof, strict_scan, path.name)
        if ok:
            eligible = True
        allrows.extend(part)
        warnings.extend(ws)
    if not eligible and warnings:
        raise QuarantineError("，".join(warnings[:3]))
    if not eligible:
        raise DataError("未识别微信明细或汇总表头，检查重复列与字段")
    if not allrows:
        raise DataError("没有可用统计行，检查日期、统计口径或分来源行")
    return allrows, warnings
