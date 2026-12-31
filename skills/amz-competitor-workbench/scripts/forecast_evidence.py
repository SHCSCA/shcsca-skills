"""Compare past, fully resolved forecasts before making a new 3/7-day call.

This helper sees only the supplied product's previous observations, never a ledger.
Do not substitute a zero for a missing day, a page number for a BSR, or a later
traffic report for information that was visible at the historical cutoff.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median
from collections import Counter

if __package__:
    from .review_history import METRICS, aggregate, move, reading, score_change, span
else:
    from review_history import METRICS, aggregate, move, reading, score_change, span


def series(rows, key, end, count):
    return [reading(rows.get(day), key, None) for day in span(end, count)]


def previous(rows, key, end, count):
    data = series(rows, key, end, count)
    return aggregate(key, data[-1:] if key == 'price' else data)


def estimate(rows, key, end, n, lag):
    """Simple alternatives. Views are deliberately not presented as probabilities."""
    baseline = previous(rows, key, end, n)
    if baseline is None:
        return {}
    views = {'维持原样': baseline}
    data = series(rows, key, end, 14)
    if key == 'boxGap':
        if all(x is not None for x in data):
            views['过去两周出现过'] = any(data)
            views['近三天出现过'] = any(data[-3:])
        return views
    total = key in ('ad', 'org')
    for size in (1, 3, 7, 14):
        values = data[-size:]
        if None in values:
            continue
        views[f'近{size}天中间水平'] = median(values) * (n if total else 1)
        if total and size > 1:
            values = sorted(values)
            views[f'近{size}天去最高日'] = n * sum(values[:-1]) / (len(values)-1)
    weekdays = []
    for offset in range(lag+1, lag+n+1):
        base = move(end, (offset-1) % 7 - 6)
        values = [reading(rows.get(move(base, -7 * j)), key, None) for j in range(3)]
        present = [v for v in values if v is not None]
        weekdays.append(median(present) if len(present) >= 2 else None)
    alternative = aggregate(key, weekdays)
    if alternative is not None:
        views['以往同星期'] = alternative
    return views


def diagnostics(rows, key, asof, through, horizon, threshold=None, minimum=0):
    end = through if key in ('ad', 'org') else asof
    if not end:
        return {'提示': '没有已发布的日期'}
    lag = len([d for d in span(asof, 60) if d > end])
    if lag >= 60:
        return {'提示': '请补充最近的流量分'}
    rule = METRICS[key][2] if threshold is None else threshold
    def direction(before, after):
        return score_change(key, before, after, rule, minimum)
    n = horizon
    now = estimate(rows, key, end, n, lag)
    if not now:
        return {'提示': '没有完整的前期记录'}
    base = now['维持原样']
    steady = direction(base, base)
    counts, attempts = Counter(), {k: Counter() for k in now}
    # Walk back the publication lag as well as the forecast horizon.
    # Each trial ends before or on the visible cutoff. Trials can overlap.
    for back in range(lag+n, 43):
        cutoff = move(end, -back)
        then = estimate(rows, key, cutoff, n, lag)
        truth = previous(rows, key, move(cutoff, n+lag), n)
        if not then or truth is None:
            continue
        old = then['维持原样']
        actual = direction(old, truth)
        counts[actual] += 1
        moved = actual != direction(old, old)
        for method in now.keys() & then.keys():
            stats = attempts[method]
            forecast = direction(old, then[method])
            stats['total'] += 1
            stats['hit'] += actual == forecast
            stats['moved'] += moved
            stats['caught'] += moved and actual == forecast
            stats['false'] += not moved and actual != forecast
    out = {'截至': end, '原水平': base, '若不变': steady, '过往实际方向次数': dict(counts)}
    if key in ('ad', 'org'):
        last = series(rows, key, end, n)
        out.update({'最高日占比': round(max(last)/base, 2) if base else None,
                    '有分天数': sum(v>0 for v in last), '近期单日': series(rows, key, end, 7)})
    comparisons = {}
    for method, level in now.items():
        a = attempts[method]
        comparisons[method] = [round(level, 2) if not isinstance(level, bool) else level,
                               direction(base,level), a['hit'], a['total'], a['caught'],
                               a['moved'], a['false']]
    out['比较'] = comparisons
    return out


def evidence(product, asof):
    rows = {r['date']: r for r in product['daily']}
    through = product.get('scoreThrough')
    if any(d > asof for d in rows) or (through and through > asof):
        raise ValueError('删除截止日后的资料再预测。')
    if any((not through or d > through) and any(r.get(k) is not None for k in ('org','ad','sp','sb'))
           for d, r in rows.items()):
        raise ValueError('日分尚未公布，不能用于当时的判断。')
    recent = [r for d,r in sorted(rows.items()) if d >= move(asof,-29)]
    changes, gaps = [], []
    for i,r in enumerate(recent):
        if reading(r, 'boxGap', None):
            gaps.append(r['date'])
        if i and r['date'] == move(recent[i-1]['date'],1):
            a,b = recent[i-1].get('price'),r.get('price')
            if a is not None and b is not None and a!=b:
                changes.append([r['date'],a,b])
    result = {'判断日': asof, '已知普通价变动': changes, '有新货且购物车无价': gaps,
              '比较列': ['估计值','对应方向','过去判对','可比次数','真变化判对','真变化次数','误报'],
              '提醒': '小样本演练日期可能重叠，不是独立胜率。比较只用于找反例。'}
    specs = {(s['metric'],s['horizon']):s for s in product.get('forecasts',[]) if s.get('kind')!='event'}
    for metric in ('rank','org','ad','price','boxGap'):
        result[metric] = {}
        for n in (3,7):
            s = specs.get((metric,n),{})
            result[metric][str(n)] = diagnostics(rows, metric, asof, through, n, s.get('threshold'), s.get('minChange',0))
    return result


def main():
    ap = argparse.ArgumentParser(description='用判断前已知的日表核对近期趋势、周期及过去漏判。')
    ap.add_argument('--input', required=True, type=Path)
    ap.add_argument('--output', required=True, type=Path)
    args = ap.parse_args()
    if args.input.resolve() == args.output.resolve() or args.output.suffix.lower()!='.json':
        ap.error('另存为单独的 JSON，不能覆盖原始资料。')
    try:
        data = json.loads(args.input.read_text('utf-8-sig'))
        if 'datasets' in data:
            if __package__:
                from .validate_snapshot import validated_snapshot
            else:
                from validate_snapshot import validated_snapshot
            data, errors, _ = validated_snapshot(data)
            if errors:
                raise ValueError(' '.join(errors))
            output = [dict(asin=p['asin'],marketplace=d['marketplace'],signals=evidence(p,d['asOfDate']))
                      for d in data['datasets'] for p in d['products']]
        else:
            output = evidence(data, data['asOfDate'])
        args.output.write_text(json.dumps(output,ensure_ascii=False,allow_nan=False,indent=1),encoding='utf-8')
    except (KeyError,TypeError,ValueError,OSError) as exc:
        ap.error(str(exc))


if __name__=='__main__':
    main()
