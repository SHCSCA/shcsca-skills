"""Check evidence links, asset revisions and completed reviews. Never score a picture."""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath
import re

# Order also defines the compact score array in the review record.
WEIGHTS = (20, 20, 20, 10, 10, 10, 10)
SENSITIVE = re.compile(
    r"\b(?:\d[\d,.\s]*\+?\s*[-‑ ]?(?:minutes?|mins?|cycles?|hours?|hrs?|years?|tests?)"
    r"|cUPC|NSF(?:[/\s-]*ANSI)?(?:[\s-]*\d+)?|DOE|CEC|[a-z]+[\s-]certified"
    r"|certified|lead[- ]free|rust[- ]free|leak[- ]free|anti[- ]peeling|waterproof|IP\d\d)\b"
    r"|\d[\d,.]*\s*(?:%|万次|次|分钟|小时)|防掉漆|永不生锈|认证标志", re.I
)


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def asset_path(base, name):
    """Use project assets only, including when resolving symlinks."""
    if (not filled(name) or Path(name).is_absolute() or PureWindowsPath(name).drive
            or name.startswith("\\") or re.match(r"^[a-zA-Z][\w+.-]*:", name)):
        raise ValueError("素材只接受项目内的相对路径")
    root = Path(base).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"素材缺失或超出项目目录 {Path(name).name}")
    return path


def fingerprint(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def digests(data, base):
    """Bind a review to local source bytes, words and the relevant evidence only."""
    if not isinstance(data, dict) or not isinstance(data.get("facts"), dict):
        raise ValueError("缺少本款事实 facts 字典")
    rows = data.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("缺少 rows 列表")
    hashes = {}
    for row in rows:
        if not isinstance(row, dict) or not filled(row.get("id")):
            raise ValueError("图位缺少 id")
        key = row["id"]
        if key != key.strip() or key in hashes:
            raise ValueError(f"图号重复或带首尾空格 {key}")
        evidence = row.get("evidence")
        if not isinstance(evidence, list) or not evidence or not all(map(filled, evidence)):
            raise ValueError(f"{key} 缺少 evidence 事实 ID 列表")
        content = {k: v for k, v in row.items() if k != "review"}
        if row.get("kind") != "qa" and not filled(row.get("reference")):
            raise ValueError(f"{key} 缺少独立参考图")
        for field in ("reference", "original", "previous"):
            path = row.get(field)
            if path:
                try:
                    asset = asset_path(base, path)
                except (ValueError, RuntimeError, OSError) as exc:
                    raise ValueError(f"{key} {field} {exc}") from exc
                content[field] = [path, sha256(asset.read_bytes()).hexdigest()]
        facts = {k: data["facts"].get(k) for k in evidence}
        scope = [data.get(s) for s in ("product", "site", "variant")]
        hashes[key] = fingerprint([scope, content, facts])
    return {"rows": hashes, "set": fingerprint([data.get("version"), list(hashes.items())])}


def validate(data, base):
    try:
        hashes = digests(data, base)
    except (ValueError, OSError, TypeError) as exc:
        return [str(exc)]
    errors = []
    visual = False
    pairs, frames, singles = {}, {}, set()
    for row in data["rows"]:
        key = row["id"]
        qa = row.get("kind") == "qa"
        visual |= not qa
        if key == "M01" and (qa or row.get("copy") not in ("无文案", "画面无文案", "无文字", "无字")):
            errors.append(f"{key} 白底首图必须无文案")
        if not qa and key.startswith("A"):
            if key.endswith(("-D", "-M")):
                pair = pairs.setdefault(key[:-2], {})
                pair[key[-1]] = row
                match = re.fullmatch(r"(A\d+)-F([1-9]\d*)-[DM]", key)
                if match:
                    module, frame = match.groups()
                    counts, seen = frames.setdefault(module, (set(), set()))
                    seen.add(int(frame))
                    count = row.get("frame_count")
                    if count is not None:
                        if type(count) is not int or not 2 <= count <= 100:
                            errors.append(f"{key} frame_count 无效")
                        else:
                            counts.add(count)
                elif re.fullmatch(r"A\d+-[DM]", key):
                    singles.add(key[:-2])
                else:
                    errors.append(f"{key} 请使用 A01-D、A02-F1-M 等标准编号")
            elif row.get("dual"):
                errors.append(f"{key} 双端图应分成 -D 和 -M 两行")
        allowed = []
        for fact_id in row["evidence"]:
            fact = data["facts"].get(fact_id)
            if (not isinstance(fact, dict) or fact.get("level") not in ("A", "B")
                    or fact.get("verified") is not True
                    or not all(filled(fact.get(k)) for k in ("source", "text"))):
                errors.append(f"{key} 事实 {fact_id} 缺来源、未核实或等级不足")
                continue
            if fact["level"] == "A":
                phrases = fact.get("allowed", [])
                if not isinstance(phrases, list) or not all(map(filled, phrases)):
                    errors.append(f"{key} 事实 {fact_id} 的 allowed 应为核准原文列表")
                else:
                    allowed.extend(phrases)
        # Extra guard only for common risks in visible copy. This is not semantic validation.
        for field in ("copy", "alt", "native"):
            wording = str(row.get(field, ""))
            for phrase in sorted(allowed, key=len, reverse=True):
                wording = wording.replace(phrase, " ")
            risk = SENSITIVE.search(wording)
            if risk:
                errors.append(f"{key} {field} 中的 {risk.group()} 缺本款 A 级核准原文")
        rev = row.get("review")
        if not isinstance(rev, dict):
            errors.append(f"{key} 未记录审核")
            continue
        if rev.get("digest") != hashes["rows"][key]:
            errors.append(f"{key} 审核版本不符，复查图、文案和事实")
        if rev.get("blockers") != []:
            errors.append(f"{key} 未排除硬伤")
        if rev.get("no_regression") is False:
            errors.append(f"{key} 修订出现退步")
        if not filled(rev.get("finding")):
            errors.append(f"{key} 缺审核依据")
        if qa:
            if rev.get("text_checked") is not True:
                errors.append(f"{key} 未检查 QA")
            continue
        views = rev.get("views")
        if not isinstance(views, list) or any(v not in views for v in ("single", "thumbnail")):
            errors.append(f"{key} 未核对单图及缩略图")
        scores = rev.get("scores")
        if (not isinstance(scores, list) or len(scores) != len(WEIGHTS)
                or any(type(n) is not int or not 0 <= n <= m for n, m in zip(scores, WEIGHTS))):
            errors.append(f"{key} 七项评分无效")
        elif sum(scores) < 90:
            errors.append(f"{key} {sum(scores)} 分，修订后复审")
        if (row.get("previous") or row.get("revision_of")) and (
                rev.get("no_regression") is not True or not filled(rev.get("comparison"))):
            errors.append(f"{key} 缺通过的前后对照")
    for key, ends in pairs.items():
        if set(ends) != {"D", "M"}:
            errors.append(f"{key} 双端图不齐")
        elif ends["D"].get("asin") != ends["M"].get("asin"):
            errors.append(f"{key} 双端款式不一致")
        elif (asset_path(base, ends["D"]["reference"]).read_bytes()
                == asset_path(base, ends["M"]["reference"]).read_bytes()):
            errors.append(f"{key} 桌面和手机是同一文件内容")
    for module, (counts, seen) in frames.items():
        size = max(counts or seen)
        if (len(counts) > 1 or module in singles or size < 2 or size > 100
                or seen != set(range(1, size + 1))):
            errors.append(f"{module} 单屏与轮播混用、帧数冲突或有缺帧")
    signoff = data.get("signoff")
    if not isinstance(signoff, dict) or signoff.get("digest") != hashes["set"]:
        errors.append("缺少当前整套版本的确认记录")
    else:
        if not filled(signoff.get("decision")):
            errors.append("未记录用户授权或已有定稿依据")
        if visual and not filled(signoff.get("overview")):
            errors.append("缺少对实际预览的检查记录")
        if pairs and not all(filled(signoff.get(k)) for k in ("desktop", "mobile")):
            errors.append("缺桌面、手机分端检查记录")
    return errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("brief", type=Path)
    p.add_argument("--digests", action="store_true", help="只列指纹，不写文件、不表示审核通过")
    args = p.parse_args()
    try:
        data = json.loads(args.brief.read_text(encoding="utf-8-sig"))
        base = args.brief.resolve().parent
        if args.digests:
            print(json.dumps(digests(data, base), ensure_ascii=False, indent=2))
            return
        errors = validate(data, base)
    except (OSError, ValueError, TypeError) as exc:
        p.error(str(exc))
    if errors:
        p.error("\n".join(errors))
    print("交付记录校验通过。脚本未判断图像内容和资料真伪。")


if __name__ == "__main__":
    main()
