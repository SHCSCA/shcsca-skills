"""Local-only CLI. Reading a report never creates a campaign or changes a WeChat account."""

import argparse
import json
import os
import random
import re
import sqlite3
import sys
import tempfile
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from insights import UTC8, blob, export, hashkey, markdown, now
from wx_tables import (
    COLUMNS,
    ROLES,
    FORMATS,
    SCAN_NAME,
    DataError,
    QuarantineError,
    as_date,
    get_column,
    parse,
    public_url,
)

DB_VERSION = 1
DDL = """
CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
CREATE TABLE imports(id INTEGER PRIMARY KEY, kind TEXT, name TEXT, digest TEXT, asof TEXT,
 ingested TEXT,captured TEXT, rows INTEGER,warnings TEXT,UNIQUE(digest,asof));
CREATE TABLE stats(id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES imports(id),
 kind TEXT NOT NULL, payload TEXT NOT NULL);
CREATE INDEX by_file ON stats(import_id);
CREATE TABLE catalog(issue_id TEXT,article_id TEXT,role TEXT,payload TEXT,PRIMARY KEY(issue_id,role));
CREATE TABLE catalog_history(issue_id TEXT,article_id TEXT,role TEXT,payload TEXT,created_at TEXT);
"""


def database(path, demo=False):
    if demo and path.exists():
        raise DataError("演示只允许使用全新的数据库文件")
    path.parent.mkdir(parents=True, exist_ok=True)
    if demo:
        with path.open("xb"):
            pass
    db = sqlite3.connect(path, timeout=15)
    try:
        typ = db.execute("PRAGMA user_version").fetchone()[0]
        if typ == 0:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
                raise DataError("已有其他数据库，拒绝写入")
            db.executescript(DDL)
            db.execute("INSERT INTO meta VALUES ('mode',?)", ["demo" if demo else "live"])
            db.execute("INSERT INTO meta VALUES ('app','cyber-motuo-analytics')")
            db.execute(f"PRAGMA user_version={DB_VERSION}")
            db.commit()
        if typ not in (0, DB_VERSION) or db.execute("SELECT v FROM meta WHERE k='app'").fetchone() != (
            "cyber-motuo-analytics",
        ):
            raise DataError("数据库不属于本工具或版本不兼容")
        db.execute("PRAGMA foreign_keys=ON")
        return db
    except Exception:
        db.close()
        raise


def save(path, text, dbfile):
    if path.resolve() == dbfile.resolve() or path.suffix.lower() in (
        ".sqlite",
        ".db",
        ".sqlite3",
        ".xlsx",
        ".csv",
        ".xls",
        ".tsv",
        ".py",
    ):
        raise DataError("输出禁止覆盖数据库、程序或报表")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".motuo-", mode="w", encoding="utf8", delete=False
    ) as out:
        tmp = Path(out.name)
        out.write(text)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def store(db, name, mode, records, ws, digest, asof, captured):
    with db:
        cur = db.execute(
            "INSERT OR IGNORE INTO imports(kind,name,digest,asof,ingested,captured,rows,warnings) VALUES(?,?,?,?,?,?,?,?)",
            [mode, name, digest, asof or "", now(), captured, len(records), blob(ws)],
        )
        if cur.rowcount == 0:
            return dict(file=name, status="duplicate", rows=0)
        db.executemany(
            "INSERT INTO stats(import_id,kind,payload) VALUES(?,?,?)",
            ((cur.lastrowid, k, blob(v)) for k, v in records),
        )
    return dict(file=name, status="imported", rows=len(records), warnings=ws, import_id=cur.lastrowid)


def ingest(db, p, asof=None, scan=False):
    if p.is_symlink() or not p.is_file() or p.suffix.lower() not in FORMATS:
        raise DataError("文件类型不支持或文件不存在")
    st = p.stat()
    if st.st_size > 32 * 1024**2:
        raise DataError("文件超过 32 MB，请分批导出")
    content = p.read_bytes()
    if st.st_size != len(content) or p.stat().st_mtime_ns != st.st_mtime_ns:
        raise DataError("文件仍在写入，稍后重试")
    digest = sha256(content).hexdigest()
    if db.execute("SELECT 1 FROM imports WHERE digest=? AND asof=?", (digest, asof or "")).fetchone():
        return dict(file=p.name, status="duplicate", rows=0)
    records, ws = parse(p, content, asof, scan)
    captured = datetime.fromtimestamp(st.st_mtime, UTC8).isoformat(timespec="seconds")
    return store(db, p.name, "export", records, ws, digest, asof, captured)


def inputs(sources, scan=False):
    visited = set()
    for src in sources:
        options = sorted(src.iterdir()) if src.is_dir() else [src]
        for p in options:
            if src.is_dir() and (
                not p.is_file() or p.name.startswith((".", "~$")) or p.suffix.lower() not in FORMATS
            ):
                continue
            if scan and not SCAN_NAME.search(p.name):
                continue
            if p.resolve() in visited:
                continue
            visited.add(p.resolve())
            yield p


def read_json(path):
    return json.loads(path.read_text("utf-8-sig"))


def reject_test_inputs(folder, metadata=None):
    if (
        any(part.upper() == "TEST_ONLY" for part in folder.resolve().parts)
        or any((folder / marker).exists() for marker in ("TEST_ONLY", "TEST_ONLY.txt"))
        or (metadata or {}).get("test_only")
    ):
        raise DataError("TEST_ONLY 测试稿不得写入正式稿件索引")


def add_catalog(db, base):
    reject_test_inputs(base)
    for name in ("issue.json", "issue-manifest.json"):
        if (base / name).is_file():
            reject_test_inputs(base, read_json(base / name))
    mapping = read_json(base / "column-map.json") if (base / "column-map.json").is_file() else {}
    if not isinstance(mapping, dict):
        raise DataError("column-map.json 应为 ID 与专栏的对象")
    pending = []
    for role in ROLES:
        folder = base / role
        if not (folder / "article-input.json").exists():
            continue
        a = read_json(folder / "article-input.json")
        reject_test_inputs(folder, a)
        if (folder / "layout-report.json").is_file():
            reject_test_inputs(folder, read_json(folder / "layout-report.json"))
        if a.get("batch_role") != role or not all(
            isinstance(a.get(x), str) and a[x].strip() for x in ("issue_id", "article_id", "title")
        ):
            raise DataError(f"{role} 缺稿件标识、标题或版位不符")
        col = a.get("column") or mapping.get(a["article_id"])
        if col and get_column(col) is None:
            raise DataError(f"{a['article_id']} 专栏不在五项清单")
        entry = dict(
            issue_id=a["issue_id"],
            article_id=a["article_id"],
            role=role,
            title=a["title"],
            column=get_column(col),
            type=a.get("article_type"),
            format_type=a.get("format_type"),
            headline_playbook=a.get("headline_playbook"),
            cover_playbook=a.get("cover_playbook"),
            evidence_mode=a.get("evidence_mode"),
            word_count=a.get("word_count_cn"),
            image_count=None,
            gif_count=None,
            published_at=None,
            url=public_url(a.get("published_url")),
            msgid=None,
        )
        if re.fullmatch(r"\d+_\d+", str(a.get("published_msgid"))):
            entry["msgid"] = str(a["published_msgid"])
        if a.get("published_at"):
            entry["published_at"] = as_date(a["published_at"])
        if (folder / "asset-manifest.json").is_file():
            m = read_json(folder / "asset-manifest.json")
            reject_test_inputs(folder, m)
            if (
                any(m.get(k) != a.get(k) for k in ("issue_id", "batch_role", "article_id"))
                or m.get("article_title") != a["title"]
            ):
                raise DataError("素材记录与稿件版本不符")
            media = [
                v
                for v in m.get("assets", [])
                if v.get("embed_in_body") and v.get("kind") != "cover" and not v.get("is_placeholder")
            ]
            entry["image_count"] = len(media)
            entry["gif_count"] = sum(v.get("kind") == "gif" for v in media)
        pending.append(entry)
    if (
        not pending
        or len({v["issue_id"] for v in pending}) != 1
        or len({v["article_id"] for v in pending}) != len(pending)
    ):
        raise DataError("批次为空、混用期号或单篇 ID 重复")
    count = 0
    with db:
        for item in pending:
            vals = [item["issue_id"], item["article_id"], item["role"], blob(item)]
            old = db.execute(
                "SELECT payload FROM catalog WHERE issue_id=? AND role=?",
                (item["issue_id"], item["role"]),
            ).fetchone()
            if old == (vals[3],):
                continue
            db.execute("INSERT OR REPLACE INTO catalog VALUES(?,?,?,?)", vals)
            db.execute("INSERT INTO catalog_history VALUES(?,?,?,?,?)", [*vals, now()])
            count += 1
    return dict(
        status="catalogued",
        issue_id=pending[0]["issue_id"],
        changed=count,
        slots=len(pending),
        missing_columns=sum(not a["column"] for a in pending),
    )


def demo_data(db):
    """Deterministic, fictional sample, never imported into production."""
    rnd = random.Random(30614)
    rng = rnd.randint
    titles = [
        [
            "模型开始替人谈判，最后谁来拍板？",
            "一张手绘图，考住了几位 AI 助手？",
            "当语音助手学会打断你",
            "创意工具的下一站在哪儿？",
            "带记忆的模型，记住了什么？",
            "让 AI 解释自己，能信几分？",
            "藏在一次更新里的三个信号",
        ],
        [
            "同一份账单，两个模型算出了不同的数",
            "让 AI 做表格，谁漏掉了最后一行？",
            "给三个模型出一道排班题",
            "写完代码之后，再让它自己查错",
            "AI 能从截图还原网页吗？",
            "测完十轮修改，旧要求还在吗？",
            "把长文压成卡片，细节还剩多少？",
        ],
        [
            "给客服的回复留一道检查",
            "把重复核对交给一段脚本",
            "一人团队如何把报价算清楚",
            "给店铺做个异常提醒",
            "用模板整理产品反馈",
            "一个人能维护三种订阅吗？",
            "给周报附上一份可以重跑的表",
        ],
    ]
    counts = 4200
    rows = []
    for di in range(28):
        day = (date(2026, 11, 17) + timedelta(days=di)).isoformat()
        add = rng(10, 54)
        loss = rng(0, 12)
        counts += add - loss
        rows.append(
            (
                "daily",
                dict(
                    date=day,
                    reads=rng(1050, 3600),
                    views=rng(4000, 5200),
                    shares=rng(46, 222),
                    followers=counts,
                    new_followers=add,
                    unfollows=loss,
                    net_followers=add - loss,
                    sheet="示例",
                    line=di + 1,
                ),
            )
        )
        for i, role in enumerate(ROLES):
            idx = (di + i) % 7
            col = i if i < 2 else [2, 2, 3, 4, 2, 3, 2][idx]
            if di % 5 == 1 and i < 2:
                col = 1 - i
            t = titles[col if i < 2 else 2][idx] + f" · 模拟第 {di // 7 + 1} 期"
            n = rng(710, 2410) if i == 0 else rng(161, 940)
            a = dict(
                title=t,
                url=None,
                role=role,
                column=COLUMNS[col],
                msgid=None,
                published_at=day + "T20:30:00",
                stat_date=day,
                reads=n,
                views=n + rng(50, 250),
                shares=rng(7, n // 9),
                completion_rate=rng(40, 89) / 100,
                open_rate=rng(35, 248) / 1000,
                average_seconds=rng(41, 193),
                comments=rng(0, 26),
                favorites=rng(8, 105),
                likes=rng(9, 123),
                follows=rng(0, 15),
                sheet="演示",
                line=di * 3 + i + 1,
            )
            rows.append(("article", a))
            values = dict(
                issue_id=day + "-SAMPLE",
                article_id=f"DEMO-{di:02}-{i}",
                title=t,
                role=role,
                column=COLUMNS[col],
                type="sample",
                word_count=3200 if not i else 1470,
                image_count=11 if not i else 6,
                gif_count=3 if not i else 2,
            )
            db.execute(
                "INSERT INTO catalog VALUES(?,?,?,?)",
                [values["issue_id"], values["article_id"], role, blob(values)],
            )
    return store(
        db, "模拟数据 · 仅供演示", "demo", rows, [], hashkey(rows), "", "2026-12-14T23:59:00+08:00"
    )


def cli():
    p = argparse.ArgumentParser(description="赛博墨拓 · 本机运营数据，所有命令无需公众号登录")
    p.add_argument("--db", type=Path, required=True, help="一个账号一个 SQLite 文件")
    sp = p.add_subparsers(required=True, dest="cmd")
    for name in ("import", "scan"):
        q = sp.add_parser(name)
        q.add_argument("paths", nargs="+" if name == "import" else "*", type=Path)
        q.add_argument(
            "--as-of",
            type=date.fromisoformat,
            help="报表已确认的统计截止日 YYYY-MM-DD，仅给未带日期的文章补值",
        )
    q = sp.add_parser("catalog")
    q.add_argument("issues", nargs="+", type=Path)
    for name in ("report", "export", "feedback", "history"):
        q = sp.add_parser(name)
        q.add_argument("--out", type=Path, required=True)
        if name == "report":
            q.add_argument("--period", choices=["day", "week", "month"], default="week")
            q.add_argument("--end", type=date.fromisoformat)
    sp.add_parser("demo")
    sp.add_parser("status")
    return p.parse_args()


def main(args):
    if args.cmd in ("report", "export", "history", "feedback", "status") and not args.db.is_file():
        raise DataError("请先导入报表或登记本地稿件")
    if args.db.suffix.lower() not in (".db", ".sqlite", ".sqlite3"):
        raise DataError("数据库请使用 .db、.sqlite 或 .sqlite3 后缀")
    db = database(args.db, args.cmd == "demo")
    try:
        mode = db.execute("SELECT v FROM meta WHERE k='mode'").fetchone()[0]
        if args.cmd in ("import", "scan", "catalog") and mode != "live":
            raise DataError("演示库不得写入真实数据，请更换 --db")
        if args.cmd == "demo":
            return demo_data(db)
        if args.cmd == "catalog":
            return [add_catalog(db, p) for p in args.issues]
        if args.cmd in ("import", "scan"):
            scan = args.cmd == "scan"
            sources = args.paths or [Path.home() / "Downloads"]
            if scan and not all(p.is_dir() for p in sources):
                raise DataError("scan 需要目录")
            outputs = []
            for path in inputs(sources, scan):
                try:
                    outputs.append(ingest(db, path, args.as_of.isoformat() if args.as_of else None, scan))
                except QuarantineError as exc:
                    outputs.append(dict(file=path.name, status="error", reason=str(exc)))
                except DataError as exc:
                    outputs.append(dict(file=path.name, status="skipped", reason=str(exc)))
                except ImportError as exc:
                    outputs.append(
                        dict(file=path.name, status="error", reason="缺少依赖 " + str(exc.name))
                    )
                except Exception as exc:
                    outputs.append(
                        dict(file=path.name, status="error", reason="文件读取失败 " + type(exc).__name__)
                    )
            return outputs
        if args.cmd == "history":
            result = {
                "mode": mode,
                "records": [
                    dict(import_id=i, kind=k, file=f, captured_at=d, data=json.loads(v))
                    for i, k, f, d, v in db.execute(
                        "SELECT s.import_id,s.kind,i.name,i.captured,s.payload FROM stats s JOIN imports i ON i.id=s.import_id ORDER BY i.id,s.id"
                    )
                ],
                "catalog_revisions": [
                    dict(created_at=ts, data=json.loads(v))
                    for ts, v in db.execute(
                        "SELECT created_at,payload FROM catalog_history ORDER BY rowid"
                    )
                ],
            }
        else:
            result = export(db)
            if args.cmd == "feedback":
                result = {
                    k: result[k]
                    for k in ("version", "generated_at", "mode", "feedback", "groups", "warnings")
                }
            if args.cmd == "status":
                return dict(
                    mode=mode,
                    **{
                        k: len(result[k]) for k in ("articles", "daily", "catalog", "imports", "warnings")
                    },
                )
        text = (
            markdown(result, args.period, args.end.isoformat() if args.end else None)
            if args.cmd == "report"
            else json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        )
        save(args.out, text, args.db)
        return dict(status="ok", mode=mode, output=str(args.out))
    finally:
        db.close()


if __name__ == "__main__":
    try:
        args = cli()
        result = main(args)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        if args.cmd in ("import", "scan") and (
            any(i["status"] == "error" for i in result)
            or (args.cmd == "import" and (not result or any(i["status"] == "skipped" for i in result)))
        ):
            sys.exit(2)
    except (DataError, OSError, ValueError, sqlite3.Error) as exc:
        print("操作未完成：" + str(exc), file=sys.stderr)
        sys.exit(2)
