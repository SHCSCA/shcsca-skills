"""Refresh local WeChat statistics and return a compact JSON result to the caller."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from analytics import inputs

HERE = Path(__file__).resolve().parent


def run(db, *parts, partial=False):
    response = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(HERE / "analytics.py"), "--db",
         str(db), *map(str, parts)],
        encoding="utf-8", capture_output=True
    )
    if response.returncode and (not partial or not response.stdout.strip()):
        raise ValueError(f"统计步骤 {parts[0]} 未完成，请核对输入和本机数据库")
    return json.loads(response.stdout)


def atomic(out, obj):
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=out.parent, delete=False, encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(f.name, out)


def candidate_files(args):
    found = {}
    for f in inputs([args.root / "待导入", *args.files]):
        if f.is_file() and not f.is_symlink():
            found[f.resolve()] = False
    if args.downloads:
        for f in inputs([args.downloads], scan=True):
            if f.is_file() and not f.is_symlink():
                found.setdefault(f.resolve(), True)
    return found


# Full details, including the source file and sheet name, stay in the local scan
# and snapshot. Only fixed categories leave the process on stdout.
WARNING_CLASSES = (
    ("单篇明细", "缺少定位信息的单篇趋势已隔离，未计入账号日报"),
    ("统计截止日", "存在无统计截止日的文章，不能用于同龄比较"),
    ("唯一同名稿", "仅按标题关联的专栏与版位有待确认"),
    ("冲突", "同一报表的文章数据冲突，已从汇总隔离"),
    ("同名", "同名稿件无法唯一匹配，请补充公开文章链接或消息标识"),
    ("同题", "同题文章存在多个标识，部分明细没有关联"),
    ("多篇草稿", "存在多个稿件候选，未自动关联"),
    ("计划的", "报表版位或专栏与稿件计划不一致，采用报表标记"),
    ("净增", "原表净增与新增减取关不一致，保留原值"),
    ("账号日指标", "账号日指标不一致，采用后采集的值"),
    ("不明确", "数值或单位不明确，已保留为空"),
    ("没有可用指标", "存在无可用指标的行，已略过"),
    ("日期或标题异常", "存在日期或标题异常的行，已略过"),
    ("测试", "测试数据已隔离"),
    ("演示", "演示数据已隔离"),
    ("表头", "未识别报表表头，请检查格式"),
    ("文件正在写入", "文件正在写入，待稳定后重试"),
    ("xlrd", "二进制 xls 依赖未就绪，请补充 xlrd 或另存为 xlsx"),
    ("openpyxl", "解析 Excel 所需的 openpyxl 未就绪"),
    ("过大", "报表过大，请分批导入"),
)


def public_warnings(notes):
    counts = Counter()
    for note in notes:
        label = next((v for k, v in WARNING_CLASSES if k in note), "有未处理的报表或数据提醒，请查看本地扫描记录")
        counts[label] += 1
    return [label if n == 1 else f"{label}（{n} 项）" for label, n in counts.items()]


def summary(live, count):
    if live.get("mode") != "live":
        raise ValueError("正式复盘不接受测试数据")
    articles, daily = live["articles"], live["daily"]
    days = [row["date"] for row in daily]
    days.extend(row["stat_date"] for row in articles if row.get("stat_date"))
    # Neither file timestamps nor a planned or actual publication date establishes
    # the date through which engagement statistics were measured.
    status = {
        (False, False): "no_data", (False, True): "daily_only",
        (True, False): "article_only", (True, True): "available",
    }[bool(articles), bool(daily)]
    return {
        "mode": "live",
        "data_status": status,
        "catalog": len(live["catalog"]),
        "published": len(articles),
        "days": len(daily),
        "new_rows": count,
        "latest_data_date": max(days, default=None),
        "latest_publish_date": max((row["published_at"][:10] for row in articles), default=None),
        "warnings": public_warnings(live.get("warnings", [])),
        "feedback": live["feedback"],
    }


def refresh(args):
    root, data = args.root, args.root / "数据"
    for path in (root / "待导入", root / "原始报表", root / "复盘", data):
        path.mkdir(exist_ok=True, parents=True)
    db = data / "运营.db"
    if not db.is_file():
        with tempfile.TemporaryDirectory(dir=data) as empty:
            run(db, "scan", empty)
    if run(db, "status").get("mode") != "live":
        raise ValueError("检测到演示数据库，正式复盘已停止")
    for issue in args.issue:
        run(db, "catalog", issue)

    issues, count, index = [], 0, []
    for f, auto in candidate_files(args).items():
        try:
            info = f.stat()
            if info.st_size > 32 * 1024**2:
                raise ValueError("报表过大，单文件上限 32 MiB")
            with tempfile.TemporaryDirectory(prefix="wx-", dir=data) as staging:
                replica = Path(staging) / f.name
                shutil.copy2(f, replica)
                if f.stat().st_size != info.st_size or f.stat().st_mtime_ns != info.st_mtime_ns:
                    raise ValueError("文件正在写入，请稍后重试")
                items = run(db, "scan" if auto else "import", staging if auto else replica, partial=True)
                for item in items:
                    if item["status"] in ("imported", "duplicate"):
                        sha = hashlib.sha256(replica.read_bytes()).hexdigest()
                        saved = root / "原始报表" / sha[:16] / f.name
                        saved.parent.mkdir(exist_ok=True, parents=True)
                        if not saved.exists():
                            shutil.copy2(replica, saved)
                        if item["status"] == "imported":
                            count += item["rows"]
                        index.append(dict(file=f.name, sha256=sha, rows=item.get("rows"), status=item["status"]))
                    elif not auto or item["status"] == "error":
                        issues.append(f.name + "　" + item.get("reason", "未导入"))
        except (OSError, ValueError) as e:
            issues.append(f.name + "　" + str(e)[:140])

    atomic(data / "本次扫描.json", dict(files=index, warnings=issues))
    export_path = data / "运营快照.json"
    run(db, "export", "--out", export_path)
    live = json.loads(export_path.read_text("utf8"))
    if live.get("mode") != "live":
        raise ValueError("演示数据不能用于正式复盘")
    if issues:
        live.setdefault("warnings", []).extend(issues)
        atomic(export_path, live)

    outcome = summary(live, count)
    # Keep the same feedback contract as analytics.py with no raw filenames.
    feedback = {k: live[k] for k in ("version", "generated_at", "mode", "feedback", "groups")}
    feedback.update({k: outcome[k] for k in ("warnings", "data_status", "latest_data_date")})
    atomic(data / "选题反馈.json", feedback)
    for period, title in (("day", "日报"), ("week", "周报"), ("month", "月报")):
        run(db, "report", "--period", period, "--out", root / "复盘" / (title + ".md"))
    print(json.dumps(outcome, ensure_ascii=False), flush=True)
    return 2 if issues else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--issue", action="append", type=Path, default=[])
    parser.add_argument("--downloads", type=Path, help="只扫描微信报表命名的候选文件")
    parser.add_argument("--open", action="store_true", help="兼容旧命令，忽略此参数")
    parser.add_argument("--watch", action="store_true", help="仅在当前窗口存续期间监听文件夹")
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args()
    args.root = args.root.resolve()
    if args.downloads and not args.downloads.is_dir():
        parser.error("下载目录不存在")
    if any(not f.exists() for f in [*args.files, *args.issue]):
        parser.error("输入文件或稿件目录不存在")
    rc = refresh(args)
    if args.watch:
        def snapshot():
            result = []
            for f in candidate_files(args):
                try:
                    info = f.stat()
                except FileNotFoundError:
                    continue
                result.append((str(f), info.st_size, info.st_mtime_ns))
            return sorted(result)
        old = snapshot()
        print("正在监听报表文件变化。关闭此窗口即停止。", file=sys.stderr, flush=True)
        try:
            while True:
                time.sleep(5)
                current = snapshot()
                if current != old:
                    time.sleep(3)
                    if current == snapshot():
                        rc = refresh(args)
                        old = current
        except KeyboardInterrupt:
            pass
    return rc


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    except OSError:
        print("无法访问本机输入或输出，请检查文件状态与权限。", file=sys.stderr)
        sys.exit(2)
