"""Make an offline HTML proof from brief.json. Embed the original raster bytes unchanged."""
import argparse
import base64
import json
import re
from html import escape
from io import BytesIO
from pathlib import Path, PureWindowsPath
from PIL import Image

PAIR = re.compile(r"(A\d+)(?:-F([1-9]\d*))?-(D|M)")
MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}
CSS = """
*{box-sizing:border-box}body{margin:0;background:#f1f4f7;color:#132838;font:15px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
main{margin:auto;max-width:2040px;padding:clamp(12px,3vw,48px)}h1,h2,h3,p{margin:0 0 .65em}h1{letter-spacing:-.03em}
h2{margin-top:2em;border-bottom:1px solid #bbc9d3;padding-bottom:.5em}p,figcaption{color:#516777}
section,article{margin-bottom:22px}article,details{padding:16px;background:white;border-radius:10px}
strong{color:#205884}pre{white-space:pre-wrap;font:inherit;margin:0}summary{cursor:pointer;font-weight:600}
.grid,.pair,.inspect,.both{display:grid;gap:14px;align-items:start;grid-template-columns:repeat(3,minmax(0,1fr))}
.pair{grid-template-columns:repeat(2,minmax(0,1fr))}.inspect{grid-template-columns:minmax(0,1fr) minmax(220px,26%)}
.both{grid-template-columns:minmax(0,2.44fr) minmax(0,1fr)}.phone{width:min(100%,360px)}
figure{margin:0}img{display:block;width:100%;height:auto}figcaption{margin:.45em 0}
.stack{overflow:hidden;line-height:0}.stack>div{margin:0;padding:0}
.bad{display:block;background:#ffede2;color:#8a3517;padding:.8rem;line-height:1.5}
aside{padding:.75em;background:#e7eff6}label{display:inline-block;margin:0 1em 1em 0}select{font:inherit}
nav a{display:inline-block;color:#205884;margin-right:1em;text-decoration-thickness:1px;text-underline-offset:4px}
.full{margin-top:14px}.full img{width:auto;max-width:100%;margin:auto}
[hidden]{display:none!important}
@media(max-width:760px){.inspect,.both{grid-template-columns:1fr}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}article{padding:10px}.both .phone{width:100%}}
"""
JS = """
for (const el of document.querySelectorAll('img[data-use]')) {
  el.src = document.getElementById(el.dataset.use).src;
}
for (const picker of document.querySelectorAll('select[data-group]')) {
  const panes = document.querySelectorAll('[data-pane="' + picker.dataset.group + '"]');
  const switchFrame = () => {for (const p of panes) p.hidden = p.dataset.frame !== picker.value;};
  picker.addEventListener('change',switchFrame);
  switchFrame();
}
"""


def text(value):
    return escape(str(value or ""), quote=True)


def badge(message):
    return '<div class="bad">' + text(message) + '</div>'


def label(row):
    return " · ".join(text(row.get(k)) for k in ("id", "slot") if row.get(k))


class Proof:
    def __init__(self, root):
        self.root = root
        self.assets = {}
        self.notes = []
        self.serial = 0

    def image(self, row, field="reference"):
        name = row.get(field)
        title = row["id"] + (" 旧版" if field == "previous" else " 本版")
        try:
            if not isinstance(name, str) or not name.strip():
                raise FileNotFoundError
            if (Path(name).is_absolute() or PureWindowsPath(name).drive or
                    re.match(r"^[a-zA-Z][\w+.-]*:", name) or name.startswith("\\")):
                raise ValueError("仅允许本地相对路径")
            path = (self.root / name).resolve()
            if not path.is_relative_to(self.root):
                raise ValueError("路径超出项目目录")
            if not path.is_file():
                raise FileNotFoundError
            if path not in self.assets:
                raw = path.read_bytes()
                with Image.open(BytesIO(raw), formats=list(MIME)) as image:
                    mime = MIME[image.format]
                    size = image.size
                    image.verify()
                token = "asset" + str(len(self.assets))
                self.assets[path] = token, mime, base64.b64encode(raw).decode("ascii"), size
            token, _, _, size = self.assets[path]
            return f'<img data-use="{token}" alt="{text(title)}" width="{size[0]}" height="{size[1]}">'
        except (OSError, RuntimeError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
            reason = "缺图" if isinstance(exc, FileNotFoundError) else "文件无效或路径不允许"
            message = title + " · " + reason
            if message not in self.notes:
                self.notes.append(message)
            return badge(message)

    def stacks(self, rows):
        modules = {}
        for row in rows:
            match = PAIR.fullmatch(row["id"])
            if not match:
                self.notes.append(row["id"] + " 未标明标准端别，仅显示单图")
                continue
            key, frame, side = match.groups()
            module = modules.setdefault(key, {"carousel": bool(frame), "count": 1, "cells": {}})
            if module["carousel"] != bool(frame):
                raise ValueError(key + " 不可混用单屏和轮播编号")
            number = int(frame or 1)
            count = row.get("frame_count", 1) if frame else 1
            if type(count) is not int or not 1 <= count <= 100 or number > 100:
                raise ValueError(key + " 帧号或计划帧数无效")
            module["count"] = max(module["count"], number, count)
            module["cells"][number, side] = row
        if not modules:
            return ""
        controls, stacks = [], {"D": [], "M": []}
        for key, module in modules.items():
            self.serial += 1
            count = module["count"]
            if module["carousel"] and count == 1:
                self.notes.append(key + " 轮播仅有一帧，无法验证切换")
            if count > 1:
                options = "".join(f'<option value="{i}">第 {i} 帧</option>' for i in range(1, count + 1))
                controls.append(f'<label>{key} <select data-group="{self.serial}">{options}</select></label>')
            for number in range(1, count + 1):
                stem = key + (f"-F{number}" if module["carousel"] else "")
                for side in stacks:
                    row = module["cells"].get((number, side))
                    if row:
                        panel = self.image(row)
                    else:
                        note = f"{stem}-{side} 缺帧或缺端"
                        self.notes.append(note)
                        panel = badge(note)
                    hidden = " hidden" if number > 1 else ""
                    stacks[side].append(f'<div data-pane="{self.serial}" data-frame="{number}"{hidden}>{panel}</div>')
        return ('<section><h3>A+ 连屏</h3><p>按清单顺序拼接。切换帧号同时检查两端。'
                '此处模拟零间距，实际模块留距和遮挡请在后台复核。</p>' + "".join(controls)
                + '<div class="both"><div><strong>桌面端</strong><div class="stack">' + "".join(stacks["D"])
                + '</div></div><div><strong>手机端</strong><div class="stack phone">' + "".join(stacks["M"])
                + '</div></div></div></section>')

    def detail(self, row):
        title = f'<h3>{label(row)}</h3>'
        copy = f'<pre>{text(row.get("copy"))}</pre>'
        if row.get("kind") == "qa":
            return '<article>' + title + copy + '</article>'
        current = self.image(row)
        pair = current
        if row.get("previous"):
            pair = ('<div class="pair"><figure><figcaption>旧版</figcaption>' + self.image(row, "previous")
                    + '</figure><figure><figcaption>本版</figcaption>' + current + '</figure></div>')
        return ('<article>' + title + '<div class="inspect"><div>' + pair
                + '</div><aside><p>手机缩略预览</p><div class="phone">' + current
                + '</div><p>排版文案</p>' + copy + '</aside></div>'
                + '<details class="full"><summary>展开本版大图</summary>' + current + '</details></article>')

    def render(self, data):
        groups, seen = {}, set()
        for row in data["rows"]:
            key = row["id"]
            if not isinstance(key, str) or not key.strip() or key in seen:
                raise ValueError("图号须为非空且唯一的字符串")
            seen.add(key)
            groups.setdefault(row.get("asin") or "未标款式", []).append(row)
        if not groups:
            raise ValueError("rows 不能为空")
        title = text(data["product"]) + " · " + text(data["version"])
        parts = [f'<h1>{title}</h1><p>视觉审稿 · 预览不代表验收通过。请逐张核对产品、版式和文案。</p>']
        for n, (asin, rows) in enumerate(groups.items()):
            self.notes = []
            listing = [r for r in rows if r.get("kind") != "qa" and not r["id"].startswith("A")]
            aplus = [r for r in rows if r.get("kind") != "qa" and r["id"].startswith("A")]
            overview = "".join(f'<figure>{self.image(r)}<figcaption>{label(r)}</figcaption></figure>' for r in listing)
            stacks = self.stacks(aplus)
            panels = "".join(self.detail(r) for r in rows)
            parts.append(f'<h2>{text(asin)}</h2>')
            if self.notes:
                parts.append(badge(" / ".join(self.notes)))
            parts.append(f'<nav><a href="#detail{n}">逐图核对</a></nav>')
            if overview:
                parts.append('<section><h3>主副图总览</h3><div class="grid">' + overview + '</div></section>')
            parts.extend([stacks, f'<section id="detail{n}"><h3>逐图核对</h3>', panels, '</section>'])
        assets = "".join(f'<img id="{key}" src="data:{mime};base64,{encoded}" alt="">' for key, mime, encoded, _ in self.assets.values())
        return (f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; """
                """style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">"""
                f'<title>{title}</title><style>{CSS}</style></head><body>'
                '<noscript>请启用本地 JavaScript 以显示嵌入图片和切换帧。</noscript>'
                f'<div hidden>{assets}</div><main>{"".join(parts)}</main><script>{JS}</script></body></html>')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".html":
            raise ValueError("输出应为新 .html 文件")
        proof = Proof(args.brief.resolve().parent)
        page = proof.render(json.loads(args.brief.read_text(encoding="utf-8-sig")))
        with args.output.open("x", encoding="utf-8") as dest:
            dest.write(page)
        print(f"已生成离线审稿页，内嵌 {len(proof.assets)} 个独立图像文件")
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
        parser.error(str(error))
