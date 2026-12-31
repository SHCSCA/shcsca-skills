"""Dated changes and subsequent outcomes. English keys are internal only."""
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from statistics import median

METRICS = ('rank','org','orders')
NAMES = dict(rank='竞品小类排名', org='竞品自然分', orders='本品订单')
PERIODS = (('three',3), ('seven',7))
COPY = ('action','context','reason','risk','response','stop')
VERSION = '3.0'


def move(day,n):
    return (date.fromisoformat(day)+timedelta(days=n)).isoformat()


def dates(day,n):
    return [move(day,i) for i in range(-n,n+1) if i]


def digest(obj):
    raw=json.dumps(obj,sort_keys=True,allow_nan=False,ensure_ascii=False,separators=(',',':'))
    return sha256(raw.encode('utf8')).hexdigest()


def classify(metric, before, after):
    """Inclusive percent thresholds. An order difference of one is never a signal."""
    a,b=Decimal(str(before)),Decimal(str(after))
    gap=b-a
    required=abs(a)*(10 if metric=='rank' else 20)/100
    if metric=='orders':
        required=max(Decimal(2),required)
    if gap==0 or abs(gap)<required:
        return '平'
    better=gap<0 if metric=='rank' else gap>0
    return '升' if better else '降'


def detected(p):
    """Find changes between adjacent actual readings. No attribution to a seller."""
    rows={r['date']:r for r in p.get('daily',[])}
    alerts=[]
    for day,b in sorted(rows.items()):
        a=rows.get(move(day,-1))
        if not a:
            continue
        changes=[]
        for key,label in [('price','普通价'),('prime','会员价'),('deal','活动价'),
                          ('coupon','优惠券'),('couponDiscount','券折扣'),('hasBuyBox','购物车'),
                          ('parentAsin','父体'),('variantCount','变体数'),('star','星级')]:
            x,y=a.get(key),b.get(key)
            if y==x or y is None:
                continue
            if x is None:
                if key in ('prime','deal','coupon','couponDiscount') and key in a:
                    changes.append(f'出现{label} {y}')
                continue
            if key=='hasBuyBox':
                changes.append('购物车恢复' if y else '购物车消失')
            elif key in ('price','prime','deal') and isinstance(x,(float,int)) and isinstance(y,(float,int)):
                changes.append(f"{label} {x:.2f} {'↑' if y>x else '↓'} {y:.2f}")
            else:
                changes.append(f'{label} {x} → {y}')
        if a.get('seller') and a.get('seller')==b.get('seller') and all(
                type(x.get('stockQty')) is int and type(x.get('stockLimit')) is int
                and 0<=x['stockQty']<x['stockLimit'] and not x.get('isLimitCapped')
                for x in (a,b)) and a['stockQty']!=b['stockQty']:
            changes.append(f"同卖家可见库存 {a['stockQty']} → {b['stockQty']}，不能据此确认到货数")
        if b.get('ad') is not None and a.get('ad') is not None and (
                (not b['ad'])!=(not a['ad']) or abs(b['ad']-a['ad'])>=max(1,a['ad']*.5)):
            changes.append(f"广告曝光分 {a['ad']} → {b['ad']}，不代表预算调整")
        if changes:
            alerts.append(dict(date=day,action='，'.join(changes)))
    return alerts


def validate(ds,p):
    if 'actionReviews' in p or 'study' in p:
        raise ValueError('复盘结果由程序计算，不能手填。')
    anchor=ds.get('anchorAsin')
    source=p.get('orderSource')
    for d in p['daily']:
        n=d.get('ownOrders')
        if n is not None:
            if p['asin']!=anchor or type(n)!=int or n<0 or not isinstance(source,str) or not source.strip():
                raise ValueError('真实单数只能填在已指明来源的本品，空缺不能填零。')
    if source is not None and (not isinstance(source,str) or not source.strip()):
        raise ValueError('订单来源需包含站点和统计方式。')
    tasks=p.get('operations',[])
    if not isinstance(tasks,list) or len(tasks)>1:
        raise ValueError('每个子款每天保存一条，合并当天同时发生的动作。')
    if tasks and (not anchor or p['asin']==anchor):
        raise ValueError('需要指定本品和不同的对比商品。')
    for task in tasks:
        if not isinstance(task,dict) or set(task)!=set(COPY)|{'date','three','seven'}:
            raise ValueError('请填完整动作、当时情况、判断依据、反例、建议、停止条件及两个周期的方向。')
        if task['date']!=ds['asOfDate']:
            raise ValueError('不能把事后回顾补作当时的预测。')
        if not all(isinstance(task[k],str) and task[k].strip() for k in COPY):
            raise ValueError('请写明依据和应对条件。')
        for key,_ in PERIODS:
            pred=task[key]
            if not isinstance(pred,dict) or set(pred)!=set(METRICS) or any(x not in ('升','平','降') for x in pred.values()):
                raise ValueError('请分别预测竞品排名、自然分和本品订单，选择升、平、降。')
    notes=p.get('actionNotes',{})
    if not isinstance(notes,dict):
        raise ValueError('复盘说明按动作日期登记。')
    for d,v in notes.items():
        if date.fromisoformat(d).isoformat()!=d or not isinstance(v,str) or not v.strip():
            raise ValueError('每次复盘写明动作日期和原因。')


def history(records, asof):
    moves,measurements,checks,notes={},{},{},{}
    for r in records:
        if r['date']>asof or 'actionJournal' not in r:
            continue
        batch=r['actionJournal']
        if batch.get('seal')!=digest({k:v for k,v in batch.items() if k!='seal'}):
            raise ValueError('已保存的动作或结果被改写，请检查原档。')
        if batch.get('version')!=VERSION or batch.get('asin')!=r['asin'] or batch.get('date')!=r['date'] or batch.get('marketplace')!=r['marketplace']:
            raise ValueError('历史日期、商品、站点或版本有变化。')
        if batch.get('move'):
            moves[r['date']]=batch['move']
        for k,values in batch.get('facts',{}).items():
            measurements.setdefault(k,{}).update(values)
        checks.update(batch.get('outcomes',{}))
        notes.update(batch.get('notes',{}))
    return moves,measurements,checks,notes


def queue(records,asof):
    moves,_,checked,notes=history(records,asof)
    tasks=[]
    for t,op in sorted(moves.items(),reverse=True):
        for period,n in PERIODS:
            missing=[key for key in METRICS if f'{t}/{n}/{key}' not in checked]
            row=dict(date=t,anchorAsin=op['anchorAsin'],action=op['action'],days=n,due=move(t,n),
                     response=op['response'],stop=op['stop'],expected=op[period],lesson=notes.get(t),
                     needed=dates(t,n) if missing else [],missing=missing,
                     actual={k:checked[f'{t}/{n}/{k}']['actual'] for k in METRICS if k not in missing})
            tasks.append(row)
    return tasks


def capture(ds,p,anchor):
    through=ds.get('closedThrough') or move(ds['asOfDate'],-1)
    scores=min(through,p.get('scoreThrough') or '')
    res={}
    for d in p['daily']:
        if d['date']>through:
            continue
        day={k:d[k] for k in ('price','prime','rank','ad','org','parentAsin','categoryName','buybox') if d.get(k) is not None}
        if d['date']>scores:
            day.pop('org',None)
            day.pop('ad',None)
        if day:
            res[d['date']]=day
    if anchor:
        for d in anchor['daily']:
            if d['date']>through:
                continue
            row=res.setdefault(d['date'],{})
            for k in ('price','prime','ownOrders'):
                if d.get(k) is not None:
                    row[anchor['asin']+'/'+k]=d[k]
    return res


def outcome(task, n, metric, facts, through, today, product, ds):
    when=task['date']
    due=move(when,n)
    result=dict(pre=None,post=None,actual=None,hit=None,status=f'{due} 结束后复查')
    if through<due:
        return result
    key=task['anchorAsin']+'/ownOrders' if metric=='orders' else metric
    values=[facts.get(d,{}).get(key) for d in dates(when,n)]
    if metric=='rank':
        for field in ('categoryName','parentAsin'):
            initial=task.get(field)
            current=product.get(field) or ds.get(field)
            if initial and ((current and initial!=current) or any(facts.get(d,{}).get(field) not in (None,initial) for d in dates(when,n))):
                return dict(result,status='类目或父体已变，名次不可比')
    if None in values:
        absent=[d for d,v in zip(dates(when,n),values) if v is None]
        return dict(result,status=f'{absent[0]} 起有 {len(absent)} 天未取得'+NAMES[metric])
    fn=median if metric=='rank' else sum
    a,b=fn(values[:n]),fn(values[n:])
    actual=classify(metric,a,b)
    return dict(pre=a,post=b,actual=actual,status='已复查',verifiedOn=today,
                evidence=digest(values),hit=actual==task['three' if n==3 else 'seven'][metric])


def decision(results):
    last=next((x for x in reversed(results) if all(x[k]['actual'] is not None for k in METRICS)),None)
    if not last:
        return '还不能同时核对对手表现与本品订单。'
    lead=f"{last['days']} 天内"
    better=any(last[k]['actual']=='升' for k in ('org','rank'))
    if last['orders']['actual']=='降':
        if better:
            return lead+'对手有改善，本品订单走低。先查同词转化和本品供货。'
        return lead+'本品订单走低，先排查自身报价和供货。'
    if better:
        return lead+'对手有改善，本品订单未明显下滑。无需仅凭此跟价。'
    return lead+'暂未同时出现竞品走强、本品掉单。'


def input_fingerprint(ds,product,anchor):
    # Keep evidence, not text supplied separately by each independent forecaster.
    skip={'operations','actionNotes','actionReviews','reviewNotes','reviewTakeaway',
          'actionBullets','actionReason','nextStep','actionCode','actionLabel',
          'counterEvidence','effectSummary','shortAction','defaultMemo','forecasts',
          'followups','image'}
    def facts(item):
        return {key:value for key,value in item.items() if key not in skip}
    return digest([ds.get(k) for k in ('marketplace','currency','categoryName','asOfDate',
                  'closedThrough','freshness','hourlyCompareWindow')]+[facts(product),facts(anchor)])


def join(ds,p,stamp,records,writing=False,committed=False):
    day,asin=ds['asOfDate'],p['asin']
    actions,facts,seen,notes=history(records,day)
    request=p.get('operations') or []
    if not (actions or request or p.get('actionNotes')):
        return None
    anchor=next((q for q in ds['products'] if q['asin']==ds.get('anchorAsin')),None)
    if not anchor:
        raise ValueError('请带上动作当时指定的本品。')
    prev=next((r.get('actionJournal',{}) for r in records if r['date']==day),{})
    mode=ds.get('reviewMode','live')
    if any(r.get('actionJournal',{}).get('mode',mode)!=mode for r in records):
        raise ValueError('历史盲测与日常复盘须分开。')
    sources={r.get('actionJournal',{}).get('orderSource') for r in records if r['date']<=day}
    sources.discard(None)
    if anchor.get('orderSource'):
        sources.add(anchor['orderSource'])
    if len(sources)>1:
        raise ValueError('本品订单来源有变化，请先按原来的下单日期与口径核对。')
    later=any(r['date']>day for r in records)
    if request:
        if writing and later and not prev.get('move'):
            raise ValueError('不能在已知后续结果后补作早期预测。')
        new=dict(request[0],anchorAsin=anchor['asin'],categoryName=ds.get('categoryName'),
                 parentAsin=p.get('parentAsin'))
        fingerprint=input_fingerprint(ds,p,anchor)
        new['inputs']=actions[day]['inputs'] if day in actions else fingerprint
        if day in actions and mode=='blind' and new['inputs']!=fingerprint:
            raise ValueError('盲测的已知资料已封存，不得更换。')
        if day in actions and new!=actions[day]:
            raise ValueError('已保存的动作、判断和建议不可改写。')
        actions[day]=new
    if any(op['anchorAsin']!=anchor['asin'] for op in actions.values()):
        raise ValueError('请按原本品复查，不能把其他商品订单替换进来。')
    if set(p.get('actionNotes',{}))-set(actions):
        raise ValueError('复盘小结没有对应的原始动作。')
    for t,text in p.get('actionNotes',{}).items():
        if t in prev.get('notes',{}) and text!=prev['notes'][t]:
            raise ValueError('当日复盘说明已保存，新证据请在下次复查补充。')
        if move(t,3)>(ds.get('closedThrough') or move(day,-1)):
            raise ValueError('动作发生后至少等满三天再记复盘。')
        notes[t]=text
    evidence=dict(prev.get('facts',{}))
    for d,values in capture(ds,p,anchor).items():
        if not any(move(t,-7)<=d<=move(t,7) for t in actions):
            continue
        values={k:v for k,v in values.items() if k not in facts.get(d,{})}
        if values:
            evidence[d]={**evidence.get(d,{}),**values}
        facts.setdefault(d,{}).update(values)
    checks=dict(prev.get('outcomes',{}))
    reviews=[]
    through=ds.get('closedThrough') or move(day,-1)
    for t,op in sorted(actions.items(),reverse=True):
        report={k:op[k] for k in (*COPY,'date','anchorAsin')}
        report.update(results=[],lesson=notes.get(t),inputs=op['inputs'])
        for key,n in PERIODS:
            part=dict(days=n,due=move(t,n))
            for metric in METRICS:
                code=f'{t}/{n}/{metric}'
                saved=seen.get(code)
                item=saved or outcome(op,n,metric,facts,through,day,p,ds)
                if not saved and item['actual'] is not None:
                    if committed:
                        raise ValueError('生成前请先保存验证结果。')
                    checks[code]=item
                part[metric]=dict(item,expected=op[key][metric],old=None,oldHit=None)
            report['results'].append(part)
        report['decision']=decision(report['results'])
        # Later offers and simultaneous anchor actions are possible confounders.
        events=[]
        for field,label in ((anchor['asin']+'/price','本品普通价'),(anchor['asin']+'/prime','本品会员价'),
                            ('price','对手普通价'),('prime','对手会员价')):
            first=t if '/' in field else move(t,1)
            for step in range(8):
                on=move(t,step)
                if on<first or on>through:
                    continue
                x=facts.get(move(on,-1),{}).get(field)
                y=facts.get(on,{}).get(field)
                if x is not None and y is not None and x!=y:
                    events.append(dict(date=on,label=label,before=x,after=y))
        report['otherChanges']=sorted(events,key=lambda c:c['date'])
        reviews.append(report)
    def clean(q):
        return {k:v for k,v in q.items() if k not in ('followups','actionReviews','image')}
    signature=digest([stamp,ds['marketplace'],day,through,clean(p),clean(anchor),ds.get('categoryName')])
    if committed or (writing and later and prev):
        if signature!=prev.get('signature'):
            raise ValueError('输入和当日保存的动作记录不一致。')
    entry=dict(version=VERSION,mode=mode,orderSource=next(iter(sources),None),asin=asin,date=day,marketplace=ds['marketplace'],signature=signature,
               move=actions.get(day),facts=evidence,outcomes=checks,notes={**prev.get('notes',{}),**p.get('actionNotes',{})})
    entry['seal']=digest(entry)
    p['actionReviews']=reviews
    return entry

def summarize(entries):
    def stats(name,subset):
        stable=[v for v in subset if v['actual']=='平']
        changed=[v for v in subset if v['actual']!='平']
        result=dict(name=name,total=len(subset),stable=len(stable),changed=len(changed))
        for prefix,field in [('old','oldHit'),('new','hit')]:
            result[prefix+'Hit']=sum(row[field] for row in subset)
            result[prefix+'ChangeHit']=sum(row[field] for row in changed)
            result[prefix+'False']=sum(not row[field] for row in stable)
        return result
    summary=[stats('全部',[v for _,_,v in entries])]
    for metric in METRICS:
        for n in (3,7):
            summary.append(stats(f'{NAMES[metric]} · {n}天',[v for k,d,v in entries if d==n and k==metric]))
    return summary


def compare(data,prior):
    seen=set()
    entries=[]
    for ds in data['datasets']:
        if ds.get('reviewMode')!='blind':
            raise ValueError('动作盲测必须使用单独历史。')
        for p in ds['products']:
            reports=p.get('actionReviews',[])
            if not reports:
                continue
            key=(ds['marketplace'],p['asin'])
            calls,_,results,_=history(prior.get(key,[]),ds['asOfDate'])
            if set(calls)!={x['date'] for x in reports}:
                raise ValueError('两版纳入的动作不一致。')
            for row in reports:
                t=row['date']
                old=calls[t]
                if any(old[k]!=row[k] for k in ('action','anchorAsin','context','inputs')):
                    raise ValueError('原来的动作或本品不同。')
                anchor=(key[0],row['anchorAsin'],t)
                if anchor in seen:
                    raise ValueError('同一本品同日只算一次，请合并同日组合动作。')
                seen.add(anchor)
                row['oldResponse']=old['response']
                row['oldReason']=old['reason']
                for part in row['results']:
                    n=part['days']
                    for metric in METRICS:
                        saved=results.get(f'{t}/{n}/{metric}')
                        current=part[metric]
                        if not saved or not current['actual'] or any(current[k]!=saved[k] for k in ('pre','post','actual','evidence')):
                            raise ValueError(f'{t} {metric} 前后期实际资料不完整或两版不一致。')
                        current.update(old=old['three' if n==3 else 'seven'][metric],oldHit=saved['hit'])
                        entries.append((metric,n,current))
    if not entries:
        raise ValueError('没有已完成的动作预测。')
    data['study']=dict(title=data.get('studyTitle','竞品动作与效果'),
        subtitle=data.get('studySubtitle','按动作发生日复查前后 3 天和 7 天'),
        sourceNote=data.get('studySource','排名越靠前越好，订单变化只代表同期走势。'),
        conclusion=data.get('studyConclusion','先看实际有变化时判对几次，再看误报。'),
        summary=summarize(entries))
    return data
