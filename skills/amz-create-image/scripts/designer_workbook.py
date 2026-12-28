"""Write a new six-column brief from reviewed assets. Never mutate an input."""
import argparse
import json
import re
from collections import Counter
from copy import copy
from io import BytesIO
from math import ceil
from pathlib import Path
from unicodedata import east_asian_width
from urllib.parse import parse_qsl, urlsplit
from review_gate import asset_path, validate

from openpyxl import load_workbook
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.utils.units import pixels_to_EMU as emu

MASTER = Path(__file__).resolve().parents[1] / "templates/amz-create-image_workbook.xlsx"
COLUMNS = ("产品 ASIN / 图位", "原图", "参考效果图", "需求", "英文文案", "来源链接")
BAD = re.compile(r"DISPIMG\s*\(|#(?:REF!|VALUE!|NAME\?|N/A\b|DIV/0!|NULL!|NUM!)|"
                 r"见附件|嵌入参考图|待填写|待补充|\b(?:TBD|TODO|PLACEHOLDER)\b", re.I)
TABS = {"精修": "主图与副图", "A+": "A+ 图片与文案"}


def check(ok, problem):
    if not ok:
        raise ValueError(problem)


def field(obj, key, required=False):
    value = obj.get(key, "")
    check(isinstance(value, str), f"{key} 应为字符串")
    value = value.strip()
    check(value or not required, f"{obj.get('id', '项目')} 缺 {key}")
    check(not BAD.search(value), f"{key} 有占位词或公式错误")
    return value


def split_rows(data, base, draft):
    groups = {tab: [] for tab in TABS}
    ids = set()
    check(isinstance(data, dict), "项目应为 JSON 对象")
    check(isinstance(data.get("rows"), list) and data["rows"], "缺少交付行 rows")
    for row in data["rows"]:
        check(isinstance(row, dict), "交付行应为对象")
        key = field(row, "id", True)
        check(key == row["id"] and not any(x.isspace() for x in key), f"图号不能含空白 {key}")
        check(key not in ids, f"图号重复 {key}")
        ids.add(key)
        qa = row.get("kind") == "qa"
        tab = "A+" if qa or key.startswith("A") else "精修"
        for k in ("slot", "request", "copy"):
            field(row, k, True)
        field(row, "asin", not draft)
        if qa:
            check(not (row.get("reference") or row.get("original")), f"{key} 问答行只放文字")
        elif not draft:
            field(row, "reference", True)
            if not field(row, "original"):
                note = field(row, "original_note")
                check(note and not re.search(r"缺原图|待提供|待补|待确认|^无$|^暂无$|^[-—]+$", note),
                      f"{key} 缺原图或取材说明")
        groups[tab].append(row)
    if not draft:
        errors = validate(data, base)
        check(not errors, "\n".join(errors))
    return {k: rows for k, rows in groups.items() if rows}


def embed(ws, cell, path):
    check(path.is_file(), f"找不到图片 {path.name}")
    image = Image(BytesIO(path.read_bytes()))
    check(image.format in ("png", "jpeg", "gif"), f"请提供 PNG/JPEG/GIF 图片 {path.name}")
    width = ws.column_dimensions[cell.column_letter].width * 7
    height = ws.row_dimensions[cell.row].height * 4 / 3
    scale = min((width - 18) / image.width, (height - 18) / image.height, 1)
    check(scale > 0, "图片位置过小")
    w, h = image.width * scale, image.height * scale
    start = AnchorMarker(col=cell.column - 1, row=cell.row - 1,
                         colOff=emu((width - w) / 2), rowOff=emu((height - h) / 2))
    image.anchor = OneCellAnchor(_from=start, ext=XDRPositiveSize2D(emu(w), emu(h)))
    ws.add_image(image)


def write_text(cell, text):
    check(len(text) < 32768, f"{cell.coordinate} 内容过长")
    cell.value = text or None
    if text:
        cell.data_type = "s"  # Never interpret supplied copy as a worksheet formula.


def row_height(ws, values):
    lines = 1
    for col, val in zip("ABCDEF", values):
        limit = max(1, int(ws.column_dimensions[col].width * .82) - 2)
        lengths = [sum(2 if east_asian_width(ch) in "WFA" else 1 for ch in part) for part in val.split("\n")]
        lines = max(lines, sum(max(1, ceil(n / limit)) for n in lengths))
    check(lines <= 22, "单行文字过多，请精简需求或拆分问答")
    return 18 * lines + 10


def populate(ws, rows, data, base, draft):
    suffix = "需求草案（待核对）" if draft else "制作需求"
    write_text(ws["A1"], f"{field(data, 'product', True)}  /  {TABS[ws.title]}{suffix}")
    write_text(ws["A2"], "    /    ".join(filter(None, [
        field(data, "site"), field(data, "variant"), field(data, "version", True), f"共 {len(rows)} 行"])))
    ws.freeze_panes = "A5"
    ws.print_title_rows = "1:4"
    ws.print_area = f"A1:F{4+len(rows)}"
    styles = [[copy(c._style) for c in ws[n]] for n in (5, 6)]
    ws.delete_rows(5, ws.max_row - 4)
    expected = []
    for n, row in enumerate(rows, 5):
        key = row["id"]
        qa = row.get("kind") == "qa"
        a = "\n".join(filter(None, [field(row, "asin"), key, field(row, "slot")]))
        images = {} if qa else {2: field(row, "original"), 3: field(row, "reference")}
        b = "" if qa or images[2] else field(row, "original_note") or "草案，缺原图"
        c = "" if qa or images[3] else "草案，缺参考效果图"
        avoid, alt, native, url = (field(row, k) for k in ("avoid", "alt", "native", "source"))
        d = field(row, "request") + ("\n【注意】" + avoid if avoid else "")
        e = field(row, "copy") + ("\n【原生字段】\n" + native if native else "")
        e += "\n【后台 Alt】\n" + alt if alt else ""
        if url:
            u = urlsplit(url)
            check(u.scheme in ("http", "https") and u.hostname and not u.username and not u.password
                  and not any(ch.isspace() for ch in url), f"{key} 来源仅填可共享网页链接")
            check(not any(re.search(r"(?i)(?:^|[-_])(token|signature|sig|credential|key|auth)(?:$|[-_])", k)
                          for k, _ in parse_qsl(u.query)), f"{key} 来源含临时签名或凭据参数")
        values = [a, b, c, d, e, "查看来源" if url else ""]
        ws.row_dimensions[n].height = max(62 if qa else 150, row_height(ws, values))
        for j, val in enumerate(values, 1):
            cell = ws.cell(n, j)
            cell._style = copy(styles[(n - 5) % 2][j - 1])
            write_text(cell, val)
            if images.get(j):
                embed(ws, cell, asset_path(base, images[j]))
                expected.append((n, j))
            if j == 6 and url:
                cell.hyperlink = url
                font = copy(cell.font)
                font.color, font.underline = "155987", "single"
                cell.font = font
    return expected


def verify(payload, groups, anchors):
    saved = load_workbook(payload)
    check(saved.sheetnames == list(groups), "交付页不匹配")
    for ws in saved:
        rows = groups[ws.title]
        check(tuple(c.value for c in ws[4]) == COLUMNS, f"{ws.title} 六列错误")
        check(ws.max_row == len(rows) + 4 and ws.freeze_panes == "A5", f"{ws.title} 行数或冻结错误")
        actual = Counter((im.anchor._from.row + 1, im.anchor._from.col + 1) for im in ws._images)
        check(actual == Counter(anchors[ws.title]), f"{ws.title} 嵌图位置或数量错误")
        for n, row in enumerate(rows, 5):
            check(row["id"] in ws.cell(n, 1).value.splitlines(), f"{ws.title} 第 {n} 行图号错误")
            source = ws.cell(n, 6).hyperlink
            check((source.target if source else "") == field(row, "source"), f"{row['id']} 来源错误")
        for cells in ws:
            for c in cells:
                check(c.data_type not in ("f", "e") and not BAD.search(str(c.value)), f"{ws.title} {c.coordinate} 含公式或占位词")


def build(brief, output, draft=False):
    check(output.suffix.lower() == ".xlsx" and not output.exists(), "请指定新的 .xlsx 文件，避免覆盖")
    data = json.loads(brief.read_text(encoding="utf-8-sig"))
    base = brief.resolve().parent
    groups = split_rows(data, base, draft)
    book = load_workbook(MASTER)
    for tab in TABS:
        if tab not in groups:
            book.remove(book[tab])
    book.active = 0
    expected = {tab: populate(book[tab], rows, data, base, draft) for tab, rows in groups.items()}
    payload = BytesIO()
    book.save(payload)
    payload.seek(0)
    verify(payload, groups, expected)
    with output.open("xb") as dest:
        dest.write(payload.getbuffer())
    print(("草案" if draft else "交付稿"), {k: len(v) for k, v in groups.items()}, "嵌图", sum(map(len, expected.values())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--draft", action="store_true", help="仅在明确要求草案时使用")
    args = parser.parse_args()
    try:
        build(args.brief, args.output, args.draft)
    except (ValueError, OSError, TypeError, KeyError, ImportError) as exc:
        parser.error(str(exc))
