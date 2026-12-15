#!/usr/bin/env python3
"""Validate WeChat HTML against an 08 asset manifest and article input."""
from __future__ import annotations
import argparse,json,re
from writer_gate import is_gif_resource, validate_writer_gate
import v231_runtime
import media_checks
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

class AuditParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.assets=[]; self.blocks=[]; self.images=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if attrs.get("data-asset-id"): self.assets.append(attrs)
        if attrs.get("data-block-id"): self.blocks.append(attrs["data-block-id"])
        if tag.lower()=="img": self.images.append(attrs)

def remote(value): return urlparse(value).scheme in ("http","https","data")
def local_path(root,value):
    root=root.resolve(); path=(root/value).resolve()
    if root!=path and root not in path.parents: raise ValueError(f"Path escapes asset root: {value}")
    return path

def validate(html_path,manifest_path,article_path=None):
    errors=[]; warnings=[]; html_text=html_path.read_text(encoding="utf-8")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    article=json.loads(article_path.read_text(encoding="utf-8")) if article_path else None
    if v231_runtime.enabled(manifest) and not article:
        errors.append("V2.3.1 validation requires --article metadata.")
    if article:
        gate_errors,gate_warnings,gate_metrics=validate_writer_gate(article,manifest)
        errors.extend(gate_errors); warnings.extend(gate_warnings)
        if article.get("production_status")=="demo_fixture": warnings.append("Demo fixture is not production-ready.")
        if v231_runtime.enabled(article):
            out_chk = v231_runtime.check_output(html_text, article)
            errors.extend(out_chk["errors"]); warnings.extend(out_chk["warnings"])
    if manifest.get("pipeline_version") in media_checks.CURRENT:
        errors.extend(media_checks.inspect_files(manifest, manifest_path.parent))
    if re.search(r"\{\{[A-Za-z][A-Za-z0-9_-]*\}\}", html_text): errors.append("HTML contains unresolved template tokens.")
    parser=AuditParser(); parser.feed(html_text)
    blocks=manifest.get("blocks",[]); bids=[b.get("block_id","") for b in blocks]
    if article and article.get("pipeline_version") in media_checks.CURRENT:
        ordered_ids = [b.get("block_id") for b in article.get("body", [])]
        if parser.blocks != ordered_ids or not all(ordered_ids):
            errors.append("HTML block order differs from the reviewed article.")
        if any(not b.get("anchor_text") for b in blocks):
            errors.append("Missing anchor_text in manifest blocks.")
    dup=[k for k,v in Counter(bids).items() if k and v>1]
    if dup: errors.append("Duplicate manifest block_id(s): "+", ".join(dup))
    for bid in bids:
        if bid and bid not in set(parser.blocks): errors.append(f"Manifest block_id missing from HTML: {bid}")
    if article:
        body=article.get("body",[]); ids=[b.get("block_id","") for b in body]
        if len(ids)!=len(set(ids)): errors.append("Duplicate block_id(s) in article input.")
        if set(ids)!=set(bids): errors.append("Article body block_id set does not match manifest blocks.")
        byid={b.get("block_id"):b.get("text","") for b in body}
        for b in blocks:
            if b.get("block_id") in byid and b.get("anchor_text") and b["anchor_text"] not in byid[b["block_id"]]:
                errors.append(f"anchor_text not found in article block {b['block_id']}")
    assets=manifest.get("assets",[]); aids=[a.get("asset_id","") for a in assets]
    dup=[k for k,v in Counter(aids).items() if k and v>1]
    if dup: errors.append("Duplicate manifest asset_id(s): "+", ".join(dup))
    refs=[a.get("data-asset-id") for a in parser.assets]
    dup=[k for k,v in Counter(refs).items() if k and v>1]
    if dup: errors.append("Duplicate HTML asset reference(s): "+", ".join(dup))
    for ref in refs:
        if ref not in set(aids): errors.append(f"HTML references unknown asset_id: {ref}")
    file_owners={}
    for a in assets:
        aid=a.get("asset_id","<missing-id>")
        if not a.get("asset_id"): errors.append("Asset missing asset_id."); continue
        kind=a.get("kind")
        if kind not in ("cover","image","gif","chart","text_card","photo","screenshot","data_chart"): errors.append(f"{aid}: unsupported kind {kind!r}.")
        embedded=a.get("embed_in_body",kind!="cover"); placeholder=a.get("is_placeholder") is True
        count=refs.count(aid)
        if embedded and count!=1: errors.append(f"{aid}: expected one HTML reference, found {count}.")
        if not embedded and count: errors.append(f"{aid}: embed_in_body=false but asset appears in body HTML.")
        place=a.get("placement",{}); anchor=place.get("anchor_block_id")
        if embedded:
            if not anchor or anchor not in set(bids): errors.append(f"{aid}: unresolved placement anchor {anchor!r}.")
            else:
                match=next((x for x in parser.assets if x.get("data-asset-id")==aid),None)
                if match and match.get("data-anchor-block-id")!=anchor: errors.append(f"{aid}: HTML anchor differs from manifest anchor.")
        source=a.get("source",{})
        if not source.get("type"): errors.append(f"{aid}: source.type missing.")
        for field in ("reader_question","representation","license_status","use_conditions","acquired_at","status"):
            if not a.get(field): errors.append(f"{aid}: {field} missing.")
        if not isinstance(a.get("preview_result"),dict): errors.append(f"{aid}: preview_result must be an object.")
        if placeholder and not a.get("placeholder_note"): errors.append(f"{aid}: placeholder_note required.")
        f=a.get("file")
        if f and not remote(f):
            try: local=local_path(manifest_path.parent,f)
            except ValueError as exc: errors.append(f"{aid}: {exc}"); local=None
            if local and not local.exists() and not placeholder: errors.append(f"{aid}: local file missing: {f}")
            if local and local.exists():
                key=str(local)
                if key in file_owners and (a.get("reuse_of_asset_id")!=file_owners[key] or a.get("reuse_mode") not in ("exact_reuse","derivative")):
                    errors.append(f"{aid}: duplicate file use must declare reuse_of_asset_id and reuse_mode.")
                else: file_owners[key]=aid
        if not placeholder and not a.get("url") and not f: errors.append(f"{aid}: real asset requires file or url.")
        dims=a.get("dimensions",{}); w,h=dims.get("width"),dims.get("height")
        if w is not None or h is not None:
            if not isinstance(w,int) or not isinstance(h,int) or w<=0 or h<=0: errors.append(f"{aid}: invalid dimensions.")
            elif w/h<0.25 or w/h>4.5: warnings.append(f"{aid}: unusual aspect ratio {w/h:.2f}; confirm crop.")
        if embedded and not a.get("alt"): errors.append(f"{aid}: alt text required.")
        if kind=="gif" and not placeholder:
            if not is_gif_resource(a):
                errors.append(f"{aid}: GIF requires image/gif MIME and .gif or wx_fmt=gif resource.")
            if f and not remote(f):
                try: gp=local_path(manifest_path.parent,f)
                except ValueError: gp=None
                if gp and gp.exists() and gp.read_bytes()[:6] not in (b"GIF87a",b"GIF89a"): errors.append(f"{aid}: file lacks GIF87a/GIF89a signature.")
    for img in parser.images:
        src=img.get("src","")
        if not src: errors.append("img element has empty src.")
        if not img.get("alt"): warnings.append("img element has no alt text.")
        if src and not remote(src):
            try: p=local_path(html_path.parent,src)
            except ValueError as exc: errors.append(str(exc)); p=None
            if p and not p.exists(): errors.append(f"HTML image src missing relative to HTML: {src}")
    return errors,warnings

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--html",required=True,type=Path); ap.add_argument("--manifest",required=True,type=Path); ap.add_argument("--article",type=Path)
    args=ap.parse_args()
    errors,warnings=validate(args.html.resolve(),args.manifest.resolve(),args.article.resolve() if args.article else None)
    for w in warnings: print("WARN:",w)
    for e in errors: print("ERROR:",e)
    if errors: print(f"FAIL: {len(errors)} error(s), {len(warnings)} warning(s)"); return 1
    print(f"PASS: 0 errors, {len(warnings)} warning(s)"); return 0
if __name__=="__main__": raise SystemExit(main())
