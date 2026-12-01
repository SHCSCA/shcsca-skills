#!/usr/bin/env python3
"""Render a WeChat article from article-input.json and 08 asset-manifest.json."""
from __future__ import annotations
import argparse, html, json, shutil
from pathlib import Path
from urllib.parse import urlparse
from writer_gate import countable_body_assets, is_gif_resource, validate_writer_gate
from v231_runtime import enabled, render_footer, check_output

PRODUCTION={"body_font":"16px","body_line":"1.75","body_letter":"0.5px","chapter_font":"20px","caption_font":"13px","ink":"#1E5646","accent":"#B8864B"}
REFERENCE={"body_font":"15px","body_line":"1.75","body_letter":"1px","chapter_font":"19px","caption_font":"12px","ink":"#FF6827","accent":"#FF6827"}

def esc(value):
    return html.escape("" if value is None else str(value), quote=True)

def remote(value):
    return urlparse(value).scheme in ("http","https","data")

def local_path(root,value):
    root=root.resolve(); path=(root/value).resolve()
    if root!=path and root not in path.parents:
        raise ValueError(f"Asset path escapes manifest directory: {value}")
    return path

def copy_local_asset(asset,manifest_dir,output_dir):
    file_value=asset.get("file")
    if not file_value: return None
    source=local_path(manifest_dir,file_value)
    if not source.exists():
        if asset.get("is_placeholder"): return None
        raise FileNotFoundError(f"{asset.get('asset_id')}: asset file not found: {source}")
    if manifest_dir.resolve() == output_dir.resolve():
        return source.relative_to(output_dir.resolve()).as_posix()
    target_dir=output_dir/"assets"; target_dir.mkdir(parents=True,exist_ok=True)
    target=local_path(target_dir,f"{asset['asset_id']}_{source.name}")
    shutil.copy2(source,target)
    return f"assets/{target.name}"


def bundle_manifest(manifest, manifest_dir, output_dir):
    """Make local paths resolve from the copy of the manifest delivered with the HTML."""
    manifest_dir = manifest_dir.resolve()
    assets = []
    for original in manifest.get("assets", []):
        asset = dict(original)
        file_keys = ("file", "static_fallback", "playback_file") if enabled(manifest) else ("file",)
        for key in file_keys:
            file = asset.get(key)
            if file and not remote(file):
                source = local_path(manifest_dir, file)
                if source.is_file():
                    relative = source.relative_to(manifest_dir)
                    target = local_path(output_dir, Path("assets") / relative)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if source != target:
                        shutil.copy2(source, target)
                    asset[key] = target.relative_to(output_dir.resolve()).as_posix()
                elif not asset.get("is_placeholder"):
                    raise FileNotFoundError(f"{asset.get('asset_id')}: asset file not found: {source}")
        assets.append(asset)
    return {**manifest, "assets": assets, "_manifest_dir": str(output_dir.resolve())}


def render_asset(asset,manifest_dir,output_dir,preset):
    aid,kind=esc(asset["asset_id"]),esc(asset["kind"])
    anchor=esc(asset.get("placement",{}).get("anchor_block_id",""))
    style=REFERENCE if preset=="reference" else PRODUCTION
    caption,alt=esc(asset.get("caption","")),esc(asset.get("alt",""))
    placeholder=asset.get("is_placeholder") is True
    src=asset.get("url"); local_src=None
    if not placeholder and not src:
        local_src=copy_local_asset(asset,manifest_dir,output_dir); src=local_src
    if placeholder:
        note=esc(asset.get("placeholder_note","素材待补"))
        content=('<div style="margin:16px 8px;padding:24px 14px;border:1px dashed #C8CDD5;'
                 'background:#F5F6F8;color:#555;text-align:center;font-size:13px;line-height:1.7;">'
                 f'<strong style="display:block;color:#D65A2A;margin-bottom:6px;">{kind.upper()}素材占位</strong>{note}</div>')
    else:
        if not src: raise ValueError(f"{asset['asset_id']}: real asset requires url or file")
        width=int(asset.get("display_width_percent",100))
        if not 25<=width<=100: raise ValueError(f"{asset['asset_id']}: display_width_percent must be 25..100")
        content=f'<img src="{esc(src)}" alt="{alt}" style="display:block;width:{width}%;height:auto;max-width:100%;margin:0 auto;" />'
        media_url = asset.get("source", {}).get("media_url")
        if media_url:
            content = f'<a href="{esc(media_url)}" title="打开官方原声演示">{content}</a>'
    if caption:
        content+=f'<p style="margin:6px 8px 0;color:#888;font-size:{style["caption_font"]};line-height:1.6;text-align:center;">{caption}</p>'
    section=f'<section data-asset-id="{aid}" data-anchor-block-id="{anchor}" data-asset-kind="{kind}" style="margin:16px 0;text-align:center;">{content}</section>'
    info={"asset_id":asset["asset_id"],"kind":asset["kind"],"is_placeholder":placeholder,"source_url_present":bool(asset.get("url")),"local_file_present":bool(asset.get("file")),"local_preview_src":local_src}
    return section,info

def render_block(block,preset,allow_headings=False):
    style=REFERENCE if preset=="reference" else PRODUCTION
    bid,kind,text=esc(block["block_id"]),block.get("kind","paragraph"),esc(block.get("text",""))
    if kind=="chapter":
        if not allow_headings: raise ValueError(f"{block['block_id']}: structural headings disabled by default")
        text = text.replace("\n", "<br />")
        return f'<p data-block-id="{bid}" style="margin:32px 8px 20px;font-size:20px;line-height:1.6;font-weight:700;color:#1E5646;text-align:center;">{text}</p>'
    if kind=="short_line": return f'<p data-block-id="{bid}" style="margin:2px 8px 16px;font-size:{style["body_font"]};line-height:{style["body_line"]};">{text}</p>'
    if kind=="numbered_item": return f'<p data-block-id="{bid}" style="margin:0 8px 14px;font-size:{style["body_font"]};line-height:{style["body_line"]};">{text}</p>'
    if kind=="lead": return f'<p data-block-id="{bid}" style="margin:0 8px 16px;font-size:17px;line-height:1.8;">{text}</p>'
    if kind=="highlight": return f'<p data-block-id="{bid}" style="margin:0 8px 14px;color:{style["ink"]};font-size:{style["body_font"]};line-height:{style["body_line"]};font-weight:700;">{text}</p>'
    if kind=="quote": return f'<p data-block-id="{bid}" style="margin:16px 12px;padding-left:12px;border-left:3px solid {style["accent"]};color:#555;font-size:{style["body_font"]};line-height:{style["body_line"]};">{text}</p>'
    return f'<p data-block-id="{bid}" style="margin:0 8px 12px;font-size:{style["body_font"]};line-height:{style["body_line"]};">{text}</p>'

def render_article(article,manifest,output_dir,preset):
    manifest_dir=Path(manifest["_manifest_dir"])
    gate_errors,gate_warnings,gate_metrics=validate_writer_gate(article,manifest)
    if article.get("production_status")!="demo_fixture" and gate_errors: raise ValueError("Writer Gate blocked rendering: "+"; ".join(gate_errors))
    blocks=article.get("body",[]); mblocks=manifest.get("blocks",[])
    article_ids=[b.get("block_id") for b in blocks]; manifest_ids=[b.get("block_id") for b in mblocks]
    if len(article_ids)!=len(set(article_ids)): raise ValueError("Duplicate article block_id")
    if set(article_ids)!=set(manifest_ids): raise ValueError(f"Article/manifest block mismatch: article={article_ids}, manifest={manifest_ids}")
    for mb in mblocks:
        block=next(b for b in blocks if b["block_id"]==mb["block_id"])
        if mb.get("anchor_text") and mb["anchor_text"] not in block.get("text",""):
            raise ValueError(f"anchor_text not found in block {mb['block_id']}")
    by_anchor={}; covers=[]
    for asset in manifest.get("assets",[]):
        if asset.get("kind")=="cover":
            covers.append(asset)
            if asset.get("embed_in_body") is True: raise ValueError(f"{asset['asset_id']}: cover cannot be embedded in body")
            continue
        if asset.get("embed_in_body") is False:
            continue
        place=asset.get("placement",{}); anchor=place.get("anchor_block_id"); position=place.get("position","after")
        if anchor not in article_ids: raise ValueError(f"{asset['asset_id']}: unresolved anchor {anchor!r}")
        if position not in ("before","after"): raise ValueError(f"{asset['asset_id']}: unsupported placement {position!r}")
        by_anchor.setdefault(anchor,{"before":[],"after":[]})[position].append(asset)
    parts=[]; rendered=[]
    # No automatic title, brand label, editor byline or footer is injected into the approved body.
    for block in blocks:
        group=by_anchor.get(block["block_id"],{"before":[],"after":[]})
        for asset in sorted(group["before"],key=lambda a:a.get("placement",{}).get("order",0)):
            s,info=render_asset(asset,manifest_dir,output_dir,preset); parts.append(s); rendered.append(info)
        parts.append(render_block(block,preset,allow_headings=article.get('format_policy',{}).get('allow_structural_headings') is True))
        for asset in sorted(group["after"],key=lambda a:a.get("placement",{}).get("order",0)):
            s,info=render_asset(asset,manifest_dir,output_dir,preset); parts.append(s); rendered.append(info)
    if enabled(article):
        parts.append(render_footer(article))
    body="\n".join(parts)
    if enabled(article):
        stability = check_output(body, article)
        if stability["errors"]:
            raise ValueError("V2.3.1 footer check failed: " + "; ".join(stability["errors"]))
    assets=manifest.get("assets",[])
    placeholders=[a["asset_id"] for a in assets if a.get("is_placeholder")]
    missing_urls=[a["asset_id"] for a in assets if a.get("embed_in_body",a.get("kind")!="cover") and not a.get("is_placeholder") and not a.get("url")]
    gifs = [
        asset for asset in countable_body_assets(manifest)
        if asset["kind"] == "gif" and is_gif_resource(asset)
    ]
    gif_ok = any(
        isinstance(asset.get("preview_result"), dict)
        and asset["preview_result"].get("gif_mobile_playback_confirmed") is True
        for asset in gifs
    )
    gif_waived = gate_metrics.get("gif_exception_applied") is True
    real_covers=[a for a in covers if not a.get("is_placeholder")]
    writer_gate_passed=article.get("production_status")!="demo_fixture" and not gate_errors
    ready=writer_gate_passed and not placeholders and not missing_urls and bool(real_covers) and all(a.get("url") for a in real_covers) and (gif_ok or gif_waived)
    title=esc(article.get("title","")); meta=" · ".join(filter(None,[esc(article.get("column","")),esc(article.get("author","")),esc(article.get("date",""))]))
    preview=f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>*{{box-sizing:border-box}}body{{margin:0;background:#eef0f3;color:#222;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",Arial,sans-serif}}.preview-note{{max-width:677px;margin:0 auto;padding:10px 14px;background:#fff4e8;color:#8a4b16;font-size:12px;line-height:1.6}}.preview-shell{{max-width:677px;min-height:100vh;margin:0 auto;background:#fff;box-shadow:0 0 24px rgba(0,0,0,.06)}}.preview-head{{padding:18px 8px 14px}}.preview-title{{margin:0 0 8px;font-size:22px;line-height:1.45;font-weight:700}}.preview-meta{{margin:0;color:#888;font-size:12px;line-height:1.7}}@media(max-width:480px){{.preview-shell{{width:100%;box-shadow:none}}}}</style></head><body><div class="preview-note">本地移动端排版预览。是否可进入微信草稿箱，以layout-report.json和微信端实测为准。</div><main class="preview-shell"><header class="preview-head"><p class="preview-title">{title}</p><p class="preview-meta">{meta}</p></header><article id="wechat-article" style="padding:0 0 28px;background:#fff;color:#222;font-family:-apple-system-font,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',Arial,sans-serif;">{body}</article></main></body></html>'''
    report={"article_id":article.get("article_id"),"article_title":article.get("title"),"style_preset":preset,"writer_gate_passed":writer_gate_passed,"writer_gate_errors":gate_errors,"writer_gate_warnings":gate_warnings,"writer_gate_metrics":gate_metrics,"local_preview_ready":True,"wechat_ready":bool(ready),"wechat_editor_verified":False,"body_block_count":len(blocks),"embedded_asset_count":len(rendered),"cover_asset_ids":[a.get("asset_id") for a in covers],"placeholder_asset_ids":placeholders,"assets_missing_wechat_url":missing_urls,"gif_asset_ids":[a.get("asset_id") for a in gifs],"gif_mobile_playback_confirmed":gif_ok,"rendered_assets":rendered,"warnings":[]}
    if article.get("production_status")=="demo_fixture": report["warnings"].append("demo_fixture仅用于渲染测试，Writer Gate未通过，不得发布。")
    if placeholders: report["warnings"].append("占位素材尚未替换，不能进入正式草稿。")
    if missing_urls: report["warnings"].append("部分素材只有本地路径，需上传微信或替换为可访问URL。")
    report["gif_exception_applied"] = gif_waived
    if gif_waived:
        report["gif_exception_reason"] = gate_metrics["gif_exception_reason"]
    elif not gif_ok:
        report["warnings"].append("未发现至少一张GIF的手机完整播放确认记录。")
    if not real_covers: report["warnings"].append("缺少已制作的封面素材。")
    return body,preview,report

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--article",required=True,type=Path); ap.add_argument("--manifest",required=True,type=Path)
    ap.add_argument("--out-dir",required=True,type=Path); ap.add_argument("--preset",choices=("production","reference"),default="production")
    args=ap.parse_args()
    article=json.loads(args.article.read_text(encoding="utf-8")); manifest=json.loads(args.manifest.read_text(encoding="utf-8"))
    args.out_dir.mkdir(parents=True,exist_ok=True)
    manifest = bundle_manifest(manifest, args.manifest.parent, args.out_dir)
    body,preview,report=render_article(article,manifest,args.out_dir,args.preset)
    (args.out_dir/"article.wechat.html").write_text(body,encoding="utf-8")
    (args.out_dir/"preview.mobile.html").write_text(preview,encoding="utf-8")
    (args.out_dir/"layout-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    manifest.pop("_manifest_dir",None)
    (args.out_dir/"asset-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2)); return 0

if __name__=="__main__": raise SystemExit(main())
