#!/usr/bin/env python3
"""Build one offline report. Data preparation is shared with validation and history."""
import argparse
import html
import json
import os
from pathlib import Path
import re
import sys
import tempfile

if __package__:
    from .validate_snapshot import validated_snapshot
    from .review_history import process, compare_trials, collect, operations
    from .workbench_data import load_json
    from .workbench_images import resolve_images
else:
    from validate_snapshot import validated_snapshot
    from review_history import process, compare_trials, collect, operations
    from workbench_data import load_json
    from workbench_images import resolve_images

ASSETS = Path(__file__).resolve().parents[1] / 'assets'
DEFAULT_TITLE = '亚马逊竞品实战作战台'


def render_html(data, title=None, comparison=False):
    """Embed JSON as inert text, escaping tag boundaries and replacing slots once."""
    if not title:
        heading = data['datasets'][0]['name'] if len(data['datasets']) == 1 else DEFAULT_TITLE
        dates = {d['asOfDate'] for d in data['datasets']}
        title = heading + (' · ' + next(iter(dates)) if len(dates) == 1 else '')
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    raw = raw.replace('&', r'\u0026').replace('<', r'\u003c').replace('>', r'\u003e')
    slots = {'TITLE': html.escape(title), 'PAYLOAD': raw}
    for name, file in (('STYLE', 'workbench.css'), ('UI', 'workbench.js'), ('EXPORT', 'export.js')):
        slots[name] = (ASSETS / file).read_text(encoding='utf-8')
    template = (ASSETS / 'workbench.html').read_text(encoding='utf-8')
    if any(p.get('actionReviews') for ds in data['datasets'] for p in ds['products']):
        slots['STYLE'] += '\n' + (ASSETS / 'action_review.css').read_text(encoding='utf8')
        slots['EXPORT'] += '\n' + (ASSETS / 'action_review.js').read_text(encoding='utf8')
    if data.get('study'):
        template=template.replace('initWorkbench();','initActionStudy();')
    if comparison:
        slots['STYLE'] += '\n' + (ASSETS / 'comparison.css').read_text(encoding='utf8')
        for asset in ('comparison.js', 'export_comparison.js'):
            slots['EXPORT'] += '\n' + (ASSETS / asset).read_text(encoding='utf8')
        template = template.replace('initWorkbench();','initComparison();')
    pattern = r'@@([A-Z]+)@@'
    if sorted(re.findall(pattern, template)) != sorted(slots):
        raise ValueError('页面资源缺失或重复')
    return re.sub(pattern, lambda m: slots[m[1]], template)


def save_page(output, content):
    dest = Path(output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False, mode='w',
                                         encoding='utf-8', newline='\n') as f:
            temp = Path(f.name)
            f.write(content)
        os.replace(temp, dest)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description='Render a single offline Amazon competitor workbench')
    ap.add_argument('--input', required=True)
    ap.add_argument('--output', required=True)
    ap.add_argument('--pics-dir', help='Folder containing ASIN.jpg, .jpeg, .png, .gif or .webp')
    ap.add_argument('--ledger', help='Use the same history file as append_history.py')
    ap.add_argument('--action-baseline', help='Compare the same actions against earlier sealed predictions')
    ap.add_argument('--compare-ledger', help='Earlier blind-test version, using the same products, windows and results')
    ap.add_argument('--title', help='Override the browser title')
    args = ap.parse_args()
    try:
        src, dest = Path(args.input), Path(args.output)
        if src.resolve() == dest.resolve():
            raise ValueError('输出不能覆盖输入文件')
        data, errors, warnings = validated_snapshot(load_json(src))
        if errors:
            raise ValueError('\n'.join(errors))
        for warning in warnings:
            print('[WARN] ' + warning, file=sys.stderr)
        pics = args.pics_dir or src.parent / 'pics'
        if args.ledger:
            ledger = Path(args.ledger)
            if not ledger.is_file() or ledger.resolve() == dest.resolve():
                raise ValueError('请先写入本次使用的历史台账，输出不得覆盖台账')
            data = process(data, ledger, require_committed=True)
        elif any(p.get('forecasts') or p.get('reviewNotes') or p.get('operations') or p.get('actionNotes') for d in data['datasets'] for p in d['products']):
            raise ValueError('带持续验证的报告请传入 --ledger，使用第二步写入的同一份台账。')
        if args.action_baseline:
            baseline=Path(args.action_baseline)
            if (not args.ledger or args.compare_ledger or baseline.resolve() in (dest.resolve(),Path(args.ledger).resolve())):
                raise ValueError('请提供两个独立的动作盲测台账。')
            pairs={(ds['marketplace'],p['asin']) for ds in data['datasets'] for p in ds['products']}
            past=collect(baseline,'blind',pairs,max(d['asOfDate'] for d in data['datasets']))
            operations.compare(data,past)
        if args.compare_ledger:
            if not args.ledger or Path(args.compare_ledger).resolve() in (dest.resolve(), Path(args.ledger).resolve()):
                raise ValueError('请提供不同的两份盲测记录，输出文件单独保存。')
            compare_trials(data, Path(args.compare_ledger))
        embedded, total = resolve_images(data, pics, src.parent)
        save_page(dest, render_html(data, args.title, bool(args.compare_ledger)))
        print(f'Rendered workbench: {args.output} ({dest.stat().st_size} bytes, images embedded: {embedded}/{total})')
    except (OSError, ValueError, TypeError) as exc:
        ap.exit(1, f'Render failed: {exc}\n')


if __name__ == '__main__':
    main()
