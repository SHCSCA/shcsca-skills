#!/usr/bin/env python3
"""组合本目录三份 09 成稿，生成单文件阅稿页和可选的列表尺寸截图。

由 pipeline.py 在完成离线校验后调用。只渲染，不上传。
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROLES = ('lead', 'support_1', 'support_2')
HOME = BASE / '今日三篇.html'
SHEET = BASE / '列表验收.png'
MEDIA = re.compile(
    r'(<section\b[^>]*\bdata-asset-id="([^"]+)"[^>]*>\s*<img\b[^>]*?\bsrc=")([^"]+)(")',
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Story:
    key: str
    issue: str
    uid: str
    title: str
    author: str
    text: str
    wide: str
    square: str


def image_url(folder, file):
    path = (folder / file).resolve()
    if folder not in path.parents:
        raise ValueError(f'图片超出稿件目录 {file}')
    content = path.read_bytes()
    mime = next((s for sig, s in [
        (b'GIF87a', 'gif'), (b'GIF89a', 'gif'), (b'\x89PNG\r\n\x1a\n', 'png'),
        (b'\xff\xd8\xff', 'jpeg'), (b'RIFF', 'webp')
    ] if content.startswith(sig)), None)
    if not mime or (mime == 'webp' and content[8:12] != b'WEBP'):
        raise ValueError(f'请检查图片格式 {file}')
    return f'data:image/{mime};base64,' + base64.b64encode(content).decode('ascii')


def load_story(key):
    folder = (BASE / key).resolve()
    def read(filename):
        return json.loads((folder / filename).read_text('utf-8-sig'))
    a = read('article-input.json')
    m = read('asset-manifest.json')
    if (a['batch_role'] != key or m['article_title'] != a['title']
            or any(a[k] != m[k] for k in ('batch_role', 'issue_id', 'article_id'))):
        raise ValueError(f'{key} 标题或批次不一致')
    cover, = [item for item in m['assets'] if item['kind'] == 'cover']
    assets = {i['asset_id']: i for i in m['assets']
              if i['kind'] != 'cover' and i.get('embed_in_body') is not False}
    # 只替换 09 的 src 值，不解析重排、改写或再次拼接原有文末。
    body = (folder / 'article.wechat.html').read_bytes().decode('utf-8-sig')
    if re.search(r'<(?:script|link|iframe|object|embed|base|style|video|audio|form)\b|'
                 r'<[^>]+\s(?:on\w+|srcset)\s*=|url\s*\(', body, re.I):
        raise ValueError(f'{key} 发现额外的活动内容或资源引用')
    seen = []
    def inline(match):
        asset_id = html.unescape(match[2])
        asset = assets[asset_id]
        if asset.get('is_placeholder') or asset_id in seen:
            raise ValueError(f'{key} 素材重复或为占位图 {asset_id}')
        seen.append(asset_id)
        return match[1] + image_url(folder, asset['file']) + match[4]
    text = MEDIA.sub(inline, body)
    if set(seen) != set(assets) or len(seen) != len(re.findall(r'<img\b', body, re.I)):
        raise ValueError(f'{key} 清单与正文图片不一致，拒绝生成漏图页')
    print(f'{key}  正文图 {len(seen)}  GIF {text.count("data:image/gif;base64,")}', file=sys.stderr)
    return Story(key, a['issue_id'], a['article_id'], html.escape(a['title']),
                 html.escape(a.get('author') or '赛博墨拓'), text,
                 image_url(folder, cover['file']), image_url(folder, cover['square_file']))


CSS = """
:root{color-scheme:light;--ink:#182c27;--gold:#dbac72;--jade:#145744;--line:#e9ecea}
*{box-sizing:border-box}
body{margin:0;color:#181c1b;background:#eef0ee;font:16px/1.55 -apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;-webkit-text-size-adjust:100%}
a{color:inherit;text-decoration:none;-webkit-tap-highlight-color:transparent}
a:focus-visible{outline:3px solid #cf903c;outline-offset:-3px}
.home{min-height:100vh;min-height:100svh;display:flex;align-items:center;justify-content:center;padding:24px 12px;
 background:radial-gradient(90% 70% at 48% 0%,#fdfcf8,transparent),#e9eeeb}
.card{width:min(100%,374px);background:white;border-radius:13px;overflow:hidden;box-shadow:0 18px 46px -25px #16382f44,0 1px 2px #1c3c3110}
.imprint{display:flex;align-items:center;gap:9px;padding:13px 15px}
.imprint svg{width:29px;height:29px}
.imprint strong{color:var(--ink);font-size:16px;font-weight:600;letter-spacing:.04em}
.imprint time{margin-left:auto;font-size:13px;color:#77817e;font-variant-numeric:tabular-nums}
.hero{display:block;position:relative;background:#152720;color:white}
.hero img{display:block;width:100%;aspect-ratio:2.35;object-fit:cover}
.hero .wash{position:absolute;inset:25% 0 0;display:flex;align-items:flex-end;padding:0 14px 11px;
 background:linear-gradient(transparent,rgba(0,0,0,.2) 30%,rgba(0,0,0,.82))}
.hero b,.row b{font-size:16px;line-height:1.43;font-weight:500;overflow-wrap:anywhere}
.hero b{font-weight:600;text-shadow:0 1px 5px #101514}
.row{display:flex;align-items:center;gap:16px;padding:13px 15px}
.row+.row{position:relative}
.row+.row:before{content:"";position:absolute;top:0;left:15px;right:15px;border-top:1px solid var(--line)}
.row b{flex:1;min-width:0}
.row img{flex:none;display:block;width:72px;height:72px;object-fit:cover;border-radius:4px}
.row:hover,.row:active{background:#f6f8f7}
.hero:hover .wash{background-color:#20372620}
.story{display:none;max-width:677px;background:white;margin:auto;box-shadow:0 0 30px #1b38290c;min-height:100vh}
.story:target{display:block}
.story:target~.home{display:none}
.story nav{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:5px;
 padding:7px 13px;padding-top:calc(7px + env(safe-area-inset-top,0px));background:#fff;border-bottom:1px solid var(--line)}
.story nav a{display:flex;align-items:center;justify-content:center;border-radius:30px;color:#63756f;
 font-weight:500;line-height:1.4;min-width:36px;height:36px;font-size:14px}
.story nav .back{gap:6px;margin-right:auto;padding:0 7px;color:var(--jade)}
.story nav a[aria-current]{background:#e6f1eb;color:var(--jade);font-weight:700}
.story nav a:hover{background:#eff4f0}
.story header{padding:23px 16px 20px}
.story h1{margin:0 0 12px;font-size:23px;line-height:1.43;overflow-wrap:anywhere}
.story header small{display:flex;gap:13px;align-items:center;color:#517362;font-size:14px}
.story header time{color:#858e89;font-size:13px}
.copy{padding:0 8px 12px;overflow-wrap:anywhere;font-family:-apple-system-font,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',Arial,sans-serif;color:#222}
.story footer{display:flex;justify-content:space-between;padding:13px 16px 34px;font-size:14px;color:var(--jade)}
.story footer a{padding:10px 0}
@media(max-width:360px){.hero b,.row b{font-size:15px}.row{gap:11px}.row img{width:65px;height:65px}.hero .wash{padding:0 10px 8px}}
"""

MARK = """<svg aria-hidden="true" viewBox="0 0 40 40" fill="none">
<circle cx="20" cy="20" r="20" fill="#113d32"/><path d="M8 25 16 11l5 8 6-9h5L20.8 29 16 21l-3 4Z" fill="#fff4da"/>
<path d="m25 28 6-10v10Z" fill="#e3b474"/></svg>"""
BACK = """<svg aria-hidden="true" viewBox="0 0 12 18" width="10" height="15">
<path d="M9 2 2 9l7 7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>"""


def build(stories):
    if (tuple(s.key for s in stories) != ROLES or len({s.issue for s in stories}) != 1
            or any(len({getattr(s, field) for s in stories}) != 3 for field in ('uid', 'title'))):
        raise ValueError('请提供同一期三个独立稿件，依次为 lead、support_1、support_2')
    stamp = date.fromisoformat(stories[0].issue[:10]) if re.match(r'^\d{4}-\d{2}-\d{2}', stories[0].issue) else None
    when = f'<time datetime="{stamp}">{stamp.month}月{stamp.day}日 · 星期{"一二三四五六日"[stamp.weekday()]}</time>' if stamp else '<time>本地阅稿</time>'
    first = stories[0]
    card = f"""<main class="home" id="home"><div class="card">
    <header class="imprint">{MARK}<strong>赛博墨拓</strong>{when}</header>
    <a class="hero" href="#{first.key}"><img alt="" src="{first.wide}">
    <span class="wash"><b>{first.title}</b></span></a>"""
    for s in stories[1:]:
        card += f'<a class="row" href="#{s.key}"><b>{s.title}</b><img alt="" src="{s.square}"></a>'
    card += '</div></main>'
    pages = []
    for i, s in enumerate(stories):
        switches = ''
        for j, item in enumerate(stories):
            active = ' aria-current="page"' if j == i else ''
            switches += f'<a href="#{item.key}" aria-label="{item.title}" title="{item.title}"{active}>0{j+1}</a>'
        next_link = f'<a href="#{stories[i+1].key}">下一篇　→</a>' if i < 2 else f'<a href="#{s.key}">回到顶部　↑</a>'
        pages.append(f"""<article class="story" id="{s.key}" tabindex="-1">
        <nav aria-label="本期文章"><a class="back" href="#home">{BACK}今日三篇</a>{switches}</nav>
        <header><h1>{s.title}</h1><small>{s.author}{when}</small></header>
        <div class="copy">{s.text}</div>
        <footer><a href="#home">←　文章列表</a>{next_link}</footer></article>""")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>赛博墨拓 · 今日三篇 · {stamp or '本地阅稿'}</title><style>{CSS}</style></head>
<body>{''.join(pages)}{card}</body></html>"""


# 用生成页的原始样式进行导航与尺寸检查，截图不写入正文。
CHECK = r"""
const {chromium} = require('playwright');
const {html, sheet, executablePath} = JSON.parse(require('fs').readFileSync(0,'utf8'));
const assert = require('node:assert/strict');
(async () => {
 const browser = await chromium.launch({headless:true, executablePath});
 try {
  const p = await browser.newPage({offline:true,viewport:{width:390,height:790},deviceScaleFactor:1});
  await p.setContent(html, {waitUntil:'load'});
  await p.evaluate(() => Promise.all(Array.from(document.images,img => img.decode())));
  const visible = async selector => {
   await p.locator(selector).waitFor({state:'visible',timeout:4000});
   const state=await p.evaluate(() => ({
    width:document.documentElement.scrollWidth, screen:innerWidth,
    visible:[...document.querySelectorAll('.story,.home')].filter(x=>x.offsetWidth).length
   }));
   assert.equal(state.visible,1);
   assert.ok(state.width<=state.screen,'横向超出视口 '+selector);
  };
  for(const width of [320,390,1120]){
   await p.setViewportSize({width,height:790});
   await visible('#home');
   const overlap=await p.evaluate(()=>{
    const title=document.querySelector('.hero b').getBoundingClientRect();
    const item=document.querySelector('.hero').getBoundingClientRect();
    return Math.round((item.bottom-title.top)/item.height*100);
   });
   console.error(width+'px 头条原生标题占底部 '+overlap+'%');
   const links = p.locator('.card a');
   for (let i=0;i<3;i++){
    await links.nth(i).click({timeout:4000});
    const id=['lead','support_1','support_2'][i];
    await visible('#'+id);
    await p.locator('#'+id+' nav .back').click({timeout:4000});
    await visible('#home');
   }
  }
  await p.locator('.hero').click();
  await p.locator('#lead nav a[href="#support_1"]').click();
  await visible('#support_1');
  await p.locator('#support_1 footer a').last().click();
  await visible('#support_2');
  await p.locator('#support_2 footer a').first().click();
  await visible('#home');
  await p.setViewportSize({width:1048,height:560});
  await p.evaluate((sheet)=>{
   let gallery=document.createElement('section');
   gallery.style.cssText='display:grid;grid-template-columns:374px 72px 72px;align-items:center;gap:16px 20px;color:#3d574e;font-size:13px;line-height:20px';
   const frame=document.createElement('div');
   frame.style.cssText='display:flex;gap:32px;align-items:center;padding:26px;width:1016px;background:#e9eeeb';
   frame.append(document.querySelector('.card'),gallery);
   document.body.replaceChildren(frame);
   for(const label of ['横封  ·  374 × 159','独立方封','居中裁切']){
    const el=document.createElement('span'); el.textContent=label; gallery.append(el);
   }
   for (const [wide,square] of sheet) {
    for (const [k,src] of [wide,square,wide].entries()) {
      const img=document.createElement('img'); img.src=src;
      img.style.cssText='display:block;object-fit:cover;width:'+(k?72:374)+'px;height:'+(k?72:159)+'px';
      gallery.append(img);
    }
   }
   return Promise.all(Array.from(document.images,img => img.decode()));
  },sheet);
  const shot=await p.locator('body > div').screenshot({type:'png',animations:'disabled'});
  process.stdout.write(shot);
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
"""


def preview(page, stories):
    runtime = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    bundled = runtime / 'bin' / 'node.exe'
    node = str(bundled) if bundled.is_file() else shutil.which('node')
    if not node:
        raise FileNotFoundError('截图需要 Node 和 Playwright，HTML 可独立使用')
    env = os.environ.copy()
    if (runtime / 'node_modules').is_dir():
        env['NODE_PATH'] = str(runtime / 'node_modules')
    data = dict(html=page, sheet=[[s.wide, s.square] for s in stories])
    for candidate in ('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
                      'C:/Program Files/Google/Chrome/Application/chrome.exe'):
        if Path(candidate).is_file():
            data['executablePath'] = candidate
            break
    result = subprocess.run([node, '-e', CHECK], env=env, stdout=subprocess.PIPE,
                            input=json.dumps(data, ensure_ascii=False).encode(), check=True, timeout=120)
    if not result.stdout.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('列表截图未生成')
    return result.stdout
