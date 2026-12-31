"""V2: freeze testable calls, fetch their original dates and check only complete days.

Tracking lives on the original day row in the same locked, atomically replaced
JSONL as the daily reader. A new visit adds its own results, never rewrites the
day on which a prediction was made. All evaluation is local, with no API calls.
"""
import datetime as dt
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from statistics import median

if __package__:
    from . import operations
    from .workbench_data import number, parse_date
else:
    import operations
    from workbench_data import number, parse_date

VERSION = "2.0"
# name, aggregation, tolerance (percent except for amount, points and binary)
METRICS = {
    "price": ("普通单件价", "end", 0.01),
    "rank": ("小类排名", "median", 10),
    "org": ("自然流量分", "sum", 20),
    "ad": ("广告曝光分", "sum", 20),
    "boxGap": ("购物车报价空白", "any", None),
    "hasBuyBox": ("期末有主购物车", "state", None),
    "star": ("星级", "end", 0.1),
    "reviews": ("评分数", "end", 1),
    "stockQty": ("可比库存读数", "end", 1),
    "orRank": ("关键词自然位", "median", 10),
    "spRank": ("商品推广位", "median", 10),
    "spCount": ("商品推广出现次数", "sum", 20),
}
LABEL = dict(hit="判断正确", miss="判断错误", early="还没到复查日",
             missing="缺少记录", changed="条件已变")
OUTCOME = dict(up="上升", down="下降", flat="基本不变", better="前进", worse="后退",
               yes="有", no="无")
RANKS = {"rank", "orRank", "spRank"}
TERMS = {"orRank", "spRank", "spCount"}
SCORES = {"org", "ad"}
PRECISION = {"price", "reviews", "star", "stockQty"}
DATA_KEYS = ("rank", "org", "ad", "price", "buybox", "fba", "sellers", "boxGap",
             "hasBuyBox", "star", "reviews", "stockQty", "stockLimit", "isLimitCapped",
             "seller", "parentAsin", "categoryName", "termReadings", "sampleHours", "sourceKey")


def move(day, offset):
    return (dt.date.fromisoformat(day) + dt.timedelta(days=offset)).isoformat()


def span(end, n):
    return [move(end, x) for x in range(1-n, 1)]


def normalized(term):
    return " ".join((term or "").split()).casefold()


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, allow_nan=False,
                                    sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def identity(mode, market, asin, made_on, spec):
    # Scope is a question, not its chosen answer. A different answer cannot
    # overwrite the first one or increase the denominator.
    return digest([mode, market, asin, made_on if spec.get("kind","forecast")=="forecast"
                   else spec.get("eventOn"), spec.get("kind", "forecast"),
                   spec["metric"], spec["horizon"], normalized(spec.get("subject"))])[:24]


def score_change(metric, old, new, threshold, minimum=0):
    if METRICS[metric][1] in ("any","state"):
        return "yes" if new else "no"
    a,b,t = Decimal(str(old)),Decimal(str(new)),Decimal(str(threshold))
    gap = b-a
    size = t if metric in PRECISION else abs(a)*t/100
    if not gap or abs(gap)<max(size,Decimal(str(minimum))):
        return "flat"
    if metric in RANKS:
        return "better" if gap<0 else "worse"
    return "up" if gap>0 else "down"


def reading(day, metric, subject):
    if not day:
        return None
    if metric in TERMS:
        by_word = day.get("termReadings") or {}
        return next((v.get(metric) for k,v in by_word.items()
                     if normalized(k)==normalized(subject)),None)
    if metric == "boxGap":
        if isinstance(day.get("boxGap"),bool):
            return day["boxGap"]
        if number(day.get("buybox")):
            return False
        if ("buybox" in day and day["buybox"] is None and number(day.get("fba"))
                and (day.get("sellers") or 0)>0):
            return True
        return None
    if metric == "stockQty" and (day.get("isLimitCapped") or day.get("stockLimit") is None or day.get("stockLimit") == day.get("stockQty")):
        return None
    return day.get(metric)


def aggregate(metric, values):
    rule = METRICS[metric][1]
    if rule == "any" and True in values:
        return True
    if not values or any(x is None for x in values):
        return None
    if rule == "any":
        return False
    if rule in ("end","state"):
        return values[-1]
    if rule == "median":
        return median(values)
    return round(sum(values), 8)


def fmt(metric, n):
    if n is None:
        return "—"
    if isinstance(n,bool):
        return "有" if n else "无"
    if metric == "price":
        return f"{n:,.2f}"
    if metric in RANKS:
        return f"第{n:g}名"
    if metric in SCORES:
        return f"{n:g}分"
    return f"{n:g}"


def rule_text(metric,t):
    if metric=="boxGap":
        return "只要有一天仍有新货报价，购物车却没标价，就算出现过。不能据此判断断货。"
    if metric=="hasBuyBox":
        return "看最后一天是否有主购物车"
    if metric in PRECISION:
        unit={"star":"星","reviews":"条","stockQty":"件","price":""}[metric]
        return f"比较期末读数，差额达到 {t:g}{unit} 算有变化"
    basis="排名中位数" if metric in RANKS else "合计"
    return f"前后两段天数相同，{basis}相差至少 {t:g}% 算变化"


def choose_days(spec, end):
    return span(end,1 if METRICS[spec['metric']][1] in ('end','state') else spec['horizon'])


def history_values(p,ds):
    """Keep just the fields used in checks. The product row is never a daily score."""
    result={}
    for d in p["daily"]:
        item={k:d[k] for k in DATA_KEYS if k in d}
        result[d["date"]]=item
    today=result.setdefault(ds["asOfDate"],{})
    for field,top in [('price','effectivePrice'),('rank','latestRank'),('buybox','buyboxNow'),
                      ('hasBuyBox','hasBuyBox'),('stockQty','stockQty'),('stockLimit','stockLimit'),
                      ('isLimitCapped','isLimitCapped'),('star','star'),('reviews','reviews'),
                      ('seller','seller'),('parentAsin','parentAsin')]:
        if top in p:
            today[field]=p[top]
    return result


def freeze(ds,p,spec,stamp):
    """Derive identity, baselines and immutable test without reading any later facts."""
    mode=ds.get('reviewMode','live')
    made_on=ds['asOfDate']
    metric=spec['metric']
    event=spec.get('kind','forecast')=='event'
    base=spec.get("eventOn") if event else made_on
    n=spec["horizon"]
    end=move(base,-1) if event else (p.get('scoreThrough') if metric in SCORES else base)
    if not end:
        raise ValueError(f"{p['asin']} {metric}: 缺少已发布的对照日期")
    if not event and ds.get('baselineThrough') and metric not in SCORES:
        end=ds['baselineThrough']
    dates=choose_days(spec,end)
    subject=spec.get("subject")
    fact=history_values(p,ds)
    if metric=='spCount' and any((fact.get(d) or {}).get('sampleHours')!=spec['sampleHours'] for d in dates):
        raise ValueError('请补齐同样采样时长的关键词广告记录。')
    for prop in ("sourceKey","categoryName","parentAsin"):
        expected=spec.get(prop) or p.get(prop) or ds.get(prop)
        if expected and any(fact.get(d,{}).get(prop) not in (None,expected) for d in dates):
            raise ValueError("前期有不同来源或不同商品组的记录，请选取可比较的日期。")
    if metric=='stockQty' and any((fact.get(d) or {}).get('seller')!=p.get('seller') for d in dates):
        raise ValueError('库存必须是同一卖家的记录。')
    readings=[reading(fact.get(d),metric,subject) for d in dates]
    pre=aggregate(metric,readings)
    if pre is None:
        raise ValueError(f"{p['asin']} {metric} {n}天：原判断缺少可比较的记录，请补齐 {dates[0]} 至 {dates[-1]} 或不预测这项。")
    rule=METRICS[metric][1]
    t=spec.get("threshold",METRICS[metric][2])
    expect=spec.get("expect")
    unit=" "+ds['currency'] if metric=='price' else ''
    minimum=spec.get("minChange",0)
    rule_desc=rule_text(metric,t)+(f"，且差额至少 {minimum:g}" if minimum else "")
    best=score_change(metric,pre,pre,t)
    frozen={
        'version':VERSION,'kind':'event' if event else 'forecast',
        'id':identity(mode,ds['marketplace'],p['asin'],made_on,spec),
        'asin':p['asin'],'marketplace':ds['marketplace'],'mode':mode,'madeOn':made_on,'madeAt':stamp,
        'dueOn':move(base,n),'startOn':move(base,1),'eventOn':spec.get('eventOn'),
        'horizon':n,'metric':metric,'subject':subject,'label':METRICS[metric][0]+unit,
        'criterion':rule_desc,'threshold':t,'minChange':minimum,'expect':expect,'expected':OUTCOME[expect],
        'reason':spec['reason'].strip(),'risk':spec['risk'].strip(),
        'pre':pre,'priorDays':dates,'priorValues':readings,'baseline':best,'baselineExpected':OUTCOME[best],
        'context':{k:v for k,v in {
            'categoryName':ds.get('categoryName') if metric=='rank' else None,
            'currency':ds['currency'] if metric=='price' else None,
            'seller':p.get('seller') if metric=='stockQty' else None,
            'parentAsin':p.get('parentAsin') if metric in RANKS|{'reviews','star'} else None,
            'sourceKey':spec.get('sourceKey') or p.get('sourceKey'),
            'sampleHours':spec.get('sampleHours') if metric=='spCount' else None
        }.items() if v is not None},
    }
    frozen['signature']=digest(frozen)
    return frozen


def validate_forecasts(ds,p,path,generated,errors):
    mode=ds.get('reviewMode','live')
    if mode not in ('live','blind'):
        errors.append(f'{path}: reviewMode must be live or blind')
        return
    if 'sourceKey' in p and (not isinstance(p['sourceKey'],str) or not p['sourceKey'].strip()):
        errors.append(f'{path}: 请写明统计来源和时段。')
    if 'reviewTakeaway' in p and (not isinstance(p['reviewTakeaway'],str) or not p['reviewTakeaway'].strip()):
        errors.append(f'{path}: 复盘小结需用一句话说明本品应如何调整。')
    if p.get('followups') is not None:
        errors.append(f'{path}: followups 由复查脚本计算，不能手填结果。')
    day=parse_date(ds.get('asOfDate'))
    if not day or not generated:
        return
    for key in ('closedThrough','baselineThrough'):
        if key in ds:
            when=parse_date(ds[key])
            if not when or when.isoformat()!=ds[key] or when>day or (mode=='live' and key=='closedThrough' and when>=generated.date()):
                errors.append(f"{path}: invalid {key}")
    forecasts=p.get('forecasts',[])
    if not isinstance(forecasts,list):
        errors.append(f'{path}: forecasts must be a list')
        return
    for d in p['daily']:
        if not isinstance(d,dict):
            continue
        if 'boxGap' in d and d['boxGap'] is not None and type(d['boxGap']) is not bool:
            errors.append(f"{path}: boxGap must be true, false or null")
        if 'fba' in d and d['fba'] is not None and (not number(d['fba']) or d['fba']<=0):
            errors.append(f"{path}: invalid FBA offer")
        if d.get("boxGap") is True and (d.get("buybox") is not None or d.get("hasBuyBox") is True):
            errors.append(f"{path}: 有购物车报价和购物车价空白不能同时成立。")
        if d.get("boxGap") is False and d.get("buybox") is None:
            errors.append(f"{path}: 请填购物车价，未采到时不要写正常。")
        if d.get("boxGap") is True and not (number(d.get('fba')) and number(d.get('sellers')) and d['sellers']>0):
            errors.append(f"{path}: 购物车报价空白需要同日新货报价和卖家记录。")
        terms=d.get("termReadings",{})
        if not isinstance(terms,dict):
            errors.append(f"{path}: invalid termReadings")
            continue
        if terms and not any(x.get('level')=='hourly' for x in ds.get('freshness',[]) if isinstance(x,dict)):
            errors.append(f"{path}: 关键词记录需要提供分时来源。")
        if len({normalized(t) for t in terms})!=len(terms):
            errors.append(f"{path}: 同一天的关键词有重复。")
        for t,v in terms.items():
            if not t.strip() or not isinstance(v,dict) or any(
                    n is not None and (not number(n) or n<(0 if key=='spCount' else 1))
                    for key,n in v.items() if key in TERMS):
                errors.append(f"{path}: invalid keyword readings")
            elif v.get('spCount') is not None:
                hours=d.get("sampleHours")
                if (type(hours)!=int or not 1<=hours<=24 or type(v['spCount'])!=int or not 0<=v['spCount']<=hours):
                    errors.append(f"{path}: SP 出现次数须在当天已采样小时范围内。")
    for key,issue in p.get('reviewNotes',{}).items() if isinstance(p.get('reviewNotes',{}),dict) else [('','')]:
        if (len(key)!=24 or not isinstance(issue,dict) or not issue or
                any(k not in ('why','next') or not isinstance(v,str) or not v.strip()
                    for k,v in issue.items())):
            errors.append(f"{path}: 复盘说明只能填写原因和下一步。")
    seen=set()
    for j,s in enumerate(forecasts):
        where=f'{path}.forecasts[{j}]'
        if not isinstance(s,dict) or not isinstance(s.get("metric"),str) or s["metric"] not in METRICS:
            errors.append(where+': unknown metric')
            continue
        key=s['metric']; n=s.get('horizon')
        choices=('yes','no') if METRICS[key][1] in ('any','state') else (
            ('better','worse','flat') if key in RANKS else ('up','down','flat'))
        if (type(n)!=int or n not in (3,7) or s.get('expect') not in choices or
                not all(isinstance(s.get(f),str) and s[f].strip() for f in ('reason','risk'))
                or s.get('kind','forecast') not in ('forecast','event')):
            errors.append(where+': 需写明3或7天、方向、理由与可能推翻判断的情况。')
            continue
        unknown=set(s)-{'kind','eventOn','expect','reason','risk','horizon','threshold','metric','subject','sourceKey','sampleHours','minChange'}
        if unknown:
            errors.append(where+': unknown forecast fields '+str(sorted(unknown)))
        t=s.get('threshold',METRICS[key][2])
        if (METRICS[key][2] is not None and (not number(t) or t<=0)) or (METRICS[key][2] is None and t is not None):
            errors.append(where+': invalid threshold')
            continue
        if 'minChange' in s and (key not in RANKS|SCORES|{'spCount'} or not number(s['minChange']) or s['minChange']<0):
            errors.append(where+': invalid minChange')
            continue
        if key not in TERMS and s.get('subject') is not None:
            errors.append(where+': 只为指定搜索词填写 subject。')
            continue
        if key in TERMS and (not isinstance(s.get('subject'),str) or not s['subject'].strip()):
            errors.append(where+': 需固定关键词。')
            continue
        if s.get("subject") is not None and not isinstance(s['subject'],str):
            errors.append(where+': invalid subject')
            continue
        if key in TERMS and 'hourly' not in {x['level'] for x in ds['freshness']}:
            errors.append(where+': 需要关键词来自西柚的采集时间。')
            continue
        if key!='spCount' and 'sampleHours' in s:
            errors.append(where+': 只有按小时统计商品推广次数时才填写 sampleHours。')
            continue
        if key=='spCount' and (type(s.get('sampleHours'))!=int or not 1<=s['sampleHours']<=24):
            errors.append(where+': 需指定每天比较的小时数。')
            continue
        if key=='stockQty' and (not p.get('seller') or p.get('isLimitCapped')):
            errors.append(where+': 库存预测需明确卖家，且不受限购遮挡。')
            continue
        if s.get('sourceKey') and p.get('sourceKey') and s.get('sourceKey')!=p.get('sourceKey'):
            errors.append(where+': 判断与实际资料的来源标记不一致。')
            continue
        if s.get('kind')=='event':
            evt=parse_date(s.get('eventOn'))
            if not evt or evt.isoformat()!=s['eventOn'] or evt>day:
                errors.append(where+': invalid eventOn')
                continue
        elif 'eventOn' in s or (mode=='live' and generated.date()!=day):
            errors.append(where+': 正式预测必须当天登记，过去的动作单独记入动作复盘。')
            continue
        if s.get('sourceKey') is not None and (not isinstance(s['sourceKey'],str) or not s['sourceKey'].strip()):
            errors.append(where+': 需指明同一统计来源和采集时段。')
            continue
        if not errors:
            try:
                f=freeze(ds,p,s,generated.isoformat())
                if f['id'] in seen:
                    errors.append(where+': 同一判断重复。')
                seen.add(f['id'])
            except (TypeError,KeyError,OverflowError,ValueError) as exc:
                errors.append(f'{where}: {exc}')


def report_mode(data):
    modes={ds.get("reviewMode","live") for ds in data["datasets"]}
    if len(modes)!=1:
        raise ValueError("盲测和日常分析须分别保存。")
    return modes.pop()


def verify_path(path, mode):
    if mode=="blind" and not Path(path).name.lower().startswith('blind_'):
        raise ValueError("历史回放请使用单独的 blind_ 开头的临时台账。")
    if mode=="live" and Path(path).name.lower().startswith('blind_'):
        raise ValueError("正式判断不能写入盲测台账。")


def latest_complete(ds,p,metric):
    # Never treat an intraday listing reading as a settled period.
    end=ds.get('closedThrough') or move(ds['asOfDate'],-1)
    if metric in SCORES:
        if not p.get("scoreThrough"):
            return None
        return min(end,p["scoreThrough"])
    return end


def compare_context(f,p,ds,days):
    for field,prior in f['context'].items():
        if field=='sampleHours':
            continue
        current=ds.get(field) if field in ('currency','categoryName') else p.get(field)
        if current is not None and current!=prior and not all(d.get(field)==prior for d in days):
            return "本次比较的类目、父体、卖家或数据来源有变化，不能据此判断。"
        if any(d.get(field) is not None and d[field]!=prior for d in days):
            return "这段时间比较的对象变了，不并入成绩。"
    return None


def early_change(f, ds, p, known):
    """Show a dated warning without assigning credit or revising a saved call."""
    if f['metric'] not in ('price', 'boxGap', 'hasBuyBox') or f['kind']!='forecast':
        return None
    day=ds['asOfDate']
    end=min(day, f['dueOn'])
    if f['startOn']>end:
        return None
    points={d:known[d] for d in span(f['dueOn'],f['horizon']) if d<=end and d in known}
    if day<=end:
        points[day]=history_values(p,ds).get(day,{})
    previous=f['pre']
    events=[]
    for on,row in sorted(points.items()):
        when=on[5:].replace('-','/')+(' 当时' if on==day else '')
        if f['metric']=='price':
            value=row.get('price')
            if not number(value):
                continue
            if score_change('price',previous,value,f['threshold'])!='flat':
                arrow='↑' if value>previous else '↓'
                state='（其他报价）' if row.get('hasBuyBox') is False else ''
                events.append(f"{when} {previous:.2f} {arrow} {value:.2f} {f['context']['currency']}{state}")
                previous=value
        elif f['metric']=='boxGap' and reading(row,'boxGap',None) is True:
            events.append(f"{when} 有在售新货，购物车没有报价")
        elif f['metric']=='hasBuyBox' and type(row.get('hasBuyBox')) is bool and row['hasBuyBox']!=previous:
            previous=row['hasBuyBox']
            events.append(when+(' 购物车恢复' if previous else ' 主购物车消失'))
    if not events:
        return None
    return '，'.join(events)+'。未到期，仍按原定日期复查。'


def assess(f,ds,p,known):
    if f['version']!=VERSION:
        raise ValueError("旧版判断需按原规则复查。")
    if f['signature']!=digest({k:v for k,v in f.items() if k!='signature'}):
        raise ValueError("原判断或比较标准已被改写，停止评分。")
    key=f["metric"]; n=f["horizon"]; end=f["dueOn"]
    decision=ds['asOfDate'];available=latest_complete(ds,p,key)
    event=f["kind"]=="event"
    result={'status':'early','actual':None,'actualCode':None,'post':None,'baselineHit':None,
            'reviewedOn':None,'why':None,'next':None}
    def finish(status,message):
        result.update(status=status,evidence=message,statusLabel=LABEL[status])
        if status!='early':
            result['reviewedOn']=decision
        if event and status in ('hit','miss'):
            result['statusLabel']='符合预期' if status=='hit' else '未达预期'
        return result
    if decision < end or (end==decision and (ds.get('closedThrough') or '') < end):
        result['alert']=early_change(f,ds,p,known)
        return finish('early',result['alert'] or f"{end[5:].replace('-','/')} 结束后再比较。")
    if not available or available<end:
        tail=available or '尚未发布'
        return finish('missing',f'需看到 {end} 的完整记录，目前只到 {tail}。')
    window=choose_days(f,end)
    rows=[known.get(d,{}) for d in window]
    # A change today must not invalidate an otherwise complete earlier interval.
    route=f["context"].get("sourceKey")
    if route and not p.get("sourceKey") and not all(d.get("sourceKey") for d in rows):
        return finish("missing","需要相同来源和采集时段的记录。")
    context=compare_context(f,p,ds,rows)
    if context:
        return finish("changed",context)
    values=[reading(d,key,f["subject"]) for d in rows]
    if key=='stockQty' and any(not d.get('seller') for d in rows):
        return finish('missing','缺同一卖家的库存记录，不能比较。')
    if key=='spCount' and any((d.get('sampleHours') or 0)!=f['context']['sampleHours'] for d in rows):
        return finish('missing','广告采样时段没有对齐。')
    after=aggregate(key,values)
    result.update(actualDays=window,values=values)
    if after is None:
        absent=[d[5:].replace('-','/') for d,v in zip(window,values) if v is None]
        lead='库存受限或没有数量' if key=='stockQty' else '缺少可比记录'
        return finish("missing",f"{'、'.join(absent)} {lead}。")
    code=score_change(key,f['pre'],after,f['threshold'],f.get('minChange',0))
    hit=code==f['expect']
    result.update(actual=OUTCOME[code],actualCode=code,post=after,baselineHit=None if event else code==f['baseline'])
    evidence=f"{fmt(key,f['pre'])} → {fmt(key,after)}"
    if key=='price':
        evidence=f"{f['pre']:.2f} → {after:.2f} "+f['context']['currency']
        mids=[known.get(day,{}).get('price') for day in span(end,n)]
        if all(number(v) for v in mids) and max(mids)!=min(mids):
            changes=[f"{d[5:].replace('-','/')} 报 {v:.2f}" for d,v,before
                     in zip(span(end,n),mids,[f['pre']]+mids[:-1]) if v!=before]
            evidence+="（"+'，'.join(changes)+"）"
    if key=='boxGap':
        absent=[d[5:].replace('-','/') for d,x in zip(window,values) if x is True]
        evidence=('、'.join(absent)+' 有新货报价，但没有购物车价。' if absent else f'{n} 天每天有报价。')
    if key in SCORES and f['pre']==0 and after>0:
        evidence+='，不能据此判断卖家加大了投放。' if key=='ad' else '，前期为 0，直接比较分数。'
    if key in SCORES and after>1 and max(values)/after>=0.65:
        evidence+=f" {window[values.index(max(values))][5:].replace('-','/')} 占 {max(values)/after:.0%}。"
    return finish('hit' if hit else 'miss', evidence)


def collect(ledger, mode, identities, end):
    """Read prior decisions only for the requested site, product and historical date."""
    history={}
    path=Path(ledger)
    verify_path(path,mode)
    if not path.exists():
        return history
    with path.open(encoding="utf-8-sig") as src:
        for line_no,line in enumerate(src,1):
            if not line.strip():continue
            try:
                rec=json.loads(line)
                k=(rec.get("marketplace","US").upper(),rec["asin"].upper())
                dt.date.fromisoformat(rec["date"])
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                raise ValueError(f"ledger line {line_no}: {exc}") from exc
            if k not in identities or rec["date"]>end:
                continue
            tracking=rec.get('verification')
            if (tracking and tracking.get("mode")!=mode) or rec.get("actionJournal",{}).get("mode",mode)!=mode:
                raise ValueError("历史模拟与正式记录不能混合。")
            history.setdefault(k,[]).append(rec)
    return {k:sorted(v,key=lambda z:z["date"]) for k,v in history.items()}


def merge_day(known, extra):
    day={**known,**extra}
    if 'termReadings' in extra and known.get("sampleHours")==extra.get("sampleHours"):
        day["termReadings"]={**known.get("termReadings",{}),**extra["termReadings"]}
    if any(k in extra for k in ("stockQty","stockLimit","isLimitCapped")):
        # A count without a limit cannot inherit an older, unrelated limit.
        day.update({k:extra.get(k) for k in ("stockQty","stockLimit","isLimitCapped","seller")})
    return day


def records_for(prior,day):
    locked,results,known={},{},{}
    for r in prior:
        if r['date']>day:continue
        v=r.get('verification',{})
        if v and v.get('seal')!=digest({k:t for k,t in v.items() if k!='seal'}):
            raise ValueError("复查记录已被改写，请先检查原始保存文件。")
        for f in v.get('calls',[]):
            if f['id'] in locked and locked[f['id']]!=f:
                raise ValueError('发现冲突的原始判断。')
            if f['signature']!=digest({k:x for k,x in f.items() if k!='signature'}):
                raise ValueError("封存记录已改变，不能继续评分。")
            locked[f['id']]=f
        results.update(v.get('checks',{}))
        for dt0,d in v.get('observations',{}).items():
            if dt0<=day:
                known[dt0]=merge_day(known.get(dt0,{}),d)
    return locked,results,known


def merge_visit(ds,p,stamp,prior):
    """Build one dated journal entry. Repeated visits may add but not revise calls."""
    when=ds['asOfDate']
    old,seen,facts=records_for(prior,when)
    current=next((r.get('verification',{}) for r in prior if r['date']==when),{})
    calls={f['id']:f for f in current.get('calls',[])}
    checks=dict(current.get('checks',{}))
    new_data=history_values(p,ds)
    stashed=dict(current.get('observations',{}))
    for day,values in new_data.items():
        if day>when:raise ValueError("不得使用未来日期的实际值。")
        # Each report can republish a missing score. Null never wipes a settled day.
        row={k:v for k,v in values.items() if v is not None or k=='buybox'}
        for field in ("categoryName","currency"):
            if ds.get(field):
                row.setdefault(field,ds[field])
        if p.get("sourceKey"):row.setdefault("sourceKey",p["sourceKey"])
        if day<=latest_complete(ds,p,'price'):
            # Never combine an empty Buy Box with another export's seller or price.
            if 'buybox' in values:
                row.update({k:values.get(k) for k in ('boxGap','fba','sellers')})
            # Repeated rolling exports need not copy unchanged historical days.
            updated=merge_day(facts.get(day,{}),row)
            if day in stashed or updated!=facts.get(day,{}):
                stashed[day]=merge_day(stashed.get(day,{}),row)
            facts[day]=updated
    for spec in p.get('forecasts',[]):
        token=identity(ds.get('reviewMode','live'),ds['marketplace'],p['asin'],when,spec)
        if token in old:
            previous=old[token]
            for key in ('reason','risk','expect','threshold','subject'):
                value=spec.get(key,METRICS[spec['metric']][2] if key=='threshold' else None)
                if key in ('reason','risk'):value=value.strip()
                if value!=previous[key]:
                    raise ValueError(f"{p['asin']} {previous['label']} 原判断已保存，不可事后修改。请把新解释写入 reviewNotes。")
            if (spec.get("minChange",0)!=previous.get("minChange",0) or
                    spec.get("sampleHours")!=previous["context"].get("sampleHours") or
                    (spec.get('sourceKey') or p.get('sourceKey'))!=previous['context'].get('sourceKey')):
                raise ValueError("不能修改已保存的判断标准。")
            continue
        f=freeze(ds,p,spec,stamp)
        calls[f['id']]=f
        old[f['id']]=f
    notes=p.get('reviewNotes',{})
    if set(notes)-set(old):
        raise ValueError(f"{p['asin']} 复盘说明没有对应的原判断。")
    reports=[]
    for k,f in old.items():
        final=seen.get(k,{}).get('status') in ('hit','miss','changed')
        result=dict(seen[k]) if final else assess(f,ds,p,facts)
        if k in notes:
            if result['status']=='early':
                raise ValueError("不能先写尚未到期的验证原因。")
            if final and any(result.get(key) and result.get(key)!=value for key,value in notes[k].items()):
                raise ValueError("已归档的原因不得改写，请把新的判断记在新日期。")
            result.update(notes[k])
        if result['status']!='early' and result!=seen.get(k):
            checks[k]=result
        reports.append({**f,**result})
    # The signature binds a render to the same verified inputs used by the writer.
    content=digest([ds['marketplace'],ds['asOfDate'],ds.get('closedThrough'),ds.get('baselineThrough'),
                    ds.get('currency'),ds.get('categoryName'),ds.get('freshness'),stamp,{k:v for k,v in p.items() if k!='actionReviews'}])
    entry={'content':content,'mode':ds.get('reviewMode','live'),'version':VERSION,'calls':list(calls.values()),
           'observations':stashed,'checks':checks}
    entry["seal"]=digest(entry)
    return entry,sorted(reports,key=lambda f:f['madeOn'],reverse=True)


def process(snapshot,ledger,writing=False,pending=None,require_committed=False):
    """Join by product identity. No trust in caller-supplied results or totals."""
    mode=report_mode(snapshot)
    pairs={(d['marketplace'],p['asin']) for d in snapshot['datasets'] for p in d['products']}
    limit="9999-12-31" if writing else max(d['asOfDate'] for d in snapshot['datasets'])
    prior=collect(ledger,mode,pairs,limit)
    for ds in sorted(snapshot['datasets'],key=lambda d:d['asOfDate']):
        today=ds["asOfDate"]
        ds.update(reviewMode=mode,reviewAsOf=today)
        for p in ds['products']:
            key=(ds["marketplace"],p["asin"])
            past=prior.get(key,[])
            existing = next((r for r in past if r['date']==today),None)
            if require_committed and not existing:
                raise ValueError(f"{p['asin']} 本次商品还没有写入指定台账，请先执行第二步。")
            event_record=operations.join(ds,p,snapshot['generatedAt'],past,writing,require_committed)
            if pending is not None and event_record:
                pending[today,*key]['actionJournal']=event_record
                if not any(row.get('verification') for row in past if row['date']<=today) and not p.get('forecasts') and not p.get('reviewNotes'):
                    prior.setdefault(key,[]).append(pending[today,*key])
            if not any(row.get('verification') for row in past if row['date']<=today) and not p.get('forecasts') and not p.get('reviewNotes'):
                continue
            if writing and any(row['date']>today for row in past) and p.get('forecasts'):
                # Exact retries are safe. Do not let backdated calls see newer results.
                saved={q["id"] for q in (existing or {}).get('verification',{}).get("calls",[])}
                if any(identity(mode,*key,today,s) not in saved for s in p["forecasts"]):
                    raise ValueError("不能用后来数据补登记过去的预测。")
            entry,reports=merge_visit(ds,p,snapshot['generatedAt'],past)
            if writing and existing and existing.get("verification") and any(row['date']>today for row in past):
                if entry['content']!=existing['verification'].get('content'):
                    raise ValueError("已经有后续复查，请在本次报告中补齐原来缺少的日期。")
            if require_committed:
                committed=existing.get("verification",{})
                if committed.get("content")!=entry["content"]:
                    raise ValueError(f"{p['asin']} 报告与历史记录不一致，请核对第二步的台账和输入。")
                for report in reports:
                    if report['status'] not in ('hit','miss','changed'):
                        continue
                    if not any(report['id'] in r.get('verification',{}).get('checks',{}) for r in past):
                        raise ValueError("复盘结果必须先写入台账。")
            if pending is not None:
                pending[today,*key]['verification']=entry
                prior.setdefault(key,[]).append(pending[today,*key])
            p['followups']=reports
    return snapshot


def past_lessons(counted):
    """Keep 3/7-day results separate. Surface misses even if the last visit had none."""
    groups={}
    for r in sorted(counted,key=lambda x:(x['madeOn'],x['dueOn']),reverse=True):
        if r['kind']!='forecast' or r['status'] not in ('hit','miss'):
            continue
        group=(r['metric'],normalized(r.get('subject')),r['horizon'],r['criterion'],digest(r['context']))
        q=groups.setdefault(group,dict(metric=r['metric'],label=r['label'],subject=r.get('subject'),
            horizon=r['horizon'],criterion=r['criterion'],context=r['context'],
            total=0,hits=0,unchangedHits=0,moved=0,movedHits=0,lastMiss=None))
        q['total']+=1
        q['hits']+=r['status']=='hit'
        q['unchangedHits']+=r.get('baselineHit') is True
        if r.get('baselineHit') is False:
            q['moved']+=1
            q['movedHits']+=r['status']=='hit'
        if r['status']=='miss' and not q['lastMiss']:
            q['lastMiss']={k:r.get(k) for k in ('madeOn','expected','actual','evidence','why','next')}
    return list(groups.values())


def compare_trials(snapshot, other_path):
    """Pair blind forecasts after scoring. Reject a different question or different evidence."""
    if report_mode(snapshot) != 'blind':
        raise ValueError('只在独立历史盲测中使用版本比较。')
    items = [(ds,p) for ds in snapshot['datasets'] for p in ds['products']]
    keys = {(ds['marketplace'],p['asin']) for ds,p in items}
    if len(keys)!=len(items):
        raise ValueError('每一批盲测每个站点子款只出现一次。')
    past = collect(other_path, 'blind', keys, max(ds['asOfDate'] for ds,p in items))
    for ds,p in items:
        old, checks, _ = records_for(past.get((ds['marketplace'],p['asin']),[]),ds['asOfDate'])
        rows = p.get('followups',[])
        if (not rows or set(old)!={r['id'] for r in rows} or
                any(r['kind']!='forecast' for r in rows)):
            raise ValueError(f"{p['asin']} 两版题目不完整或包含事后回顾。")
        for r in rows:
            q = old[r['id']]
            prev = checks.get(r['id'],{})
            if (r['status'] not in ('hit','miss') or prev.get('status') not in ('hit','miss') or
                    any(r[k]!=q.get(k) for k in ('priorDays','priorValues','threshold','minChange',
                         'context','pre','dueOn','startOn','metric','subject','baseline','horizon')) or
                    any(r[k]!=prev.get(k) for k in ('post','actualDays','values','baselineHit','actualCode'))):
                raise ValueError(f"{p['asin']} 两版的标准、日期或实际数值不一致，不能比较。")
            r['earlier'] = {k:q[k] for k in ('expect','expected','reason','risk')}
            r['earlier'].update(status=prev['status'], statusLabel=prev['statusLabel'])
    return snapshot


def cli():
    import argparse
    if __package__:
        from .validate_snapshot import validated_snapshot
        from .workbench_data import load_json
    else:
        from validate_snapshot import validated_snapshot
        from workbench_data import load_json
    ap=argparse.ArgumentParser(description="只读查询以前的判断和本次需要补查的日期。")
    ap.add_argument('--ledger',required=True,type=Path)
    ap.add_argument('--input',type=Path,help="用本次已采集的资料预演复查结果")
    ap.add_argument('--as-of',help="业务日期 YYYY-MM-DD")
    ap.add_argument('--asin',nargs='+',help="仅查询指定商品")
    ap.add_argument('--marketplace',default='US')
    ap.add_argument('--mode',choices=['live','blind'],default='live')
    ap.add_argument('--output',type=Path)
    a=ap.parse_args()
    try:
        if a.input:
            snapshot,errors,_=validated_snapshot(load_json(a.input))
            if errors:
                raise ValueError('\n'.join(errors))
            data=process(snapshot,a.ledger)
            items=[dict(asin=p['asin'],marketplace=d['marketplace'],asOfDate=d['asOfDate'],
                        actionReviews=p.get('actionReviews',[]),changes=operations.detected(p),followups=p.get('followups',[])) for d in data["datasets"] for p in d["products"]]
        else:
            if not a.as_of or not a.asin or not parse_date(a.as_of) or parse_date(a.as_of).isoformat()!=a.as_of:
                raise ValueError("查询时请提供 --asin 和 --as-of，或 --input。")
            ids={(a.marketplace.upper(),k.upper()) for k in a.asin}
            lookup=collect(a.ledger,a.mode,ids,a.as_of)
            items=[]
            for k in sorted(ids):
                past=lookup.get(k,[])
                calls,checks,_=records_for(past,a.as_of)
                todo=[]
                for key,f in calls.items():
                    r=checks.get(key,{})
                    status=r.get('status','early' if f['dueOn']>a.as_of else 'due')
                    if status in ('hit','miss','changed'):
                        continue
                    todo.append(dict(id=key,madeOn=f['madeOn'],label=f['label'],expected=f['expected'],
                        reason=f['reason'],risk=f['risk'],subject=f['subject'],startOn=f['startOn'],
                        dueOn=f['dueOn'],horizon=f['horizon'],metric=f['metric'],kind=f['kind'],
                        needs=choose_days(f,f['dueOn']),priceDays=span(f['dueOn'],f['horizon']) if f["metric"]=='price' else None,
                        criterion=f['criterion'],context=f['context'],status=status))
                counted=[{**f,**checks[key]} for key,f in calls.items() if checks.get(key,{}).get('status') in ('hit','miss','changed')]
                last=max((x['madeOn'] for x in counted),default=None)
                items.append(dict(asin=k[1],marketplace=k[0],asOfDate=a.as_of,
                    actionQueue=operations.queue(past,a.as_of),previousVisit=past[-1]['date'] if past else None,
                    tasks=sorted(todo,key=lambda q:q['dueOn']),lessons=past_lessons(counted),
                    lastReview=[{i:q[i] for i in ('id','madeOn','metric','subject','kind','horizon','dueOn','label','expected','actual','evidence','statusLabel','why','next')} for q in counted if q['madeOn']==last]))
        result=json.dumps(items,ensure_ascii=False,indent=2,allow_nan=False)
        if a.output:
            if a.output.resolve() in [a.ledger.resolve(),a.input.resolve() if a.input else None]:
                raise ValueError("输出路径不能覆盖输入或台账。")
            a.output.write_text(result+'\n',encoding='utf-8')
            print(f"已读取 {len(items)} 款历史，结果保存在 {a.output}")
        else:
            print(result)
    except (KeyError,ValueError,OSError,TypeError) as exc:
        ap.exit(1,f"无法复查：{exc}\n")


if __name__=='__main__':
    cli()
