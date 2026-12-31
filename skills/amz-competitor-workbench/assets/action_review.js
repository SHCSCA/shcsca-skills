// Event reviews are supplied by the date-aware scorer. Never infer missing outcomes in the browser.
const arMetrics=[['rank','小类排名'],['org','自然分'],['orders','本品订单']];
const arRows=p=>[...(p.actionReviews||[])].sort((a,b)=>b.date.localeCompare(a.date));
const arPeriod=(row,n)=>row.results?.find(r=>r.days===n);
const arCount=(n,d)=>number(n)&&d>0?num(n)+' / '+num(d):'—';
const arRate=(n,d)=>number(n)&&d>0?num(Math.round(1000*n/d)/10)+'%':'—';
const arText=values=>values.filter(Boolean).join('\n');
const arBulletLines=items=>getAdviceBullets({actionBullets:items.filter(Boolean)});
const arList=items=>bulletList({actionBullets:items.filter(Boolean)});
const arSpan=(start,end)=>start&&end?(start.slice(0,4)===end.slice(0,4)?shortDate(start)+'–'+shortDate(end):esc(start)+' 至 '+esc(end)):'';
const arHit=(b,status)=>b===true?'说对':b===false?'看错':(status||'尚未比较');
function arProducts(data){
  const index=new Map();
  for(const ds of data.datasets)for(const p of ds.products){
    if(!p.actionReviews?.length)continue;
    const key=JSON.stringify([ds.marketplace,p.asin]);
    if(!index.has(key))index.set(key,{...p,marketplace:ds.marketplace,actionReviews:[]});
    const copy=index.get(key);
    if(!copy.actionReviews.length||arRows(p)[0].date>copy.actionReviews[0].date)
      Object.assign(copy,p,{actionReviews:copy.actionReviews});
    copy.actionReviews=arRows({actionReviews:copy.actionReviews.concat(p.actionReviews)});
  }
  return [...index.values()];
}
function arProduct(p,i=null){
  const href=safeLink(p);
  const id=href?`<a target="_blank" rel="noreferrer noopener" href="${href}">${esc(p.asin)} ↗</a>`:esc(p.asin);
  const open=i===null?'':`<button class="name" data-ar-item="${i}">查看 ${p.actionReviews.length} 次动作 →</button>`;
  return `<div class="identity">${img(p)}<div>${strong(esc(p.brand))}${small(val(p.size||p.selectedVariant||p.title))}<div>${id}</div>${open}</div></div>`;
}
function arPair(key,m){
  if(!m||!number(m.pre)||!number(m.post))return '';
  const rank=key==='rank';
  const value=x=>(rank?'#':'')+num(x);
  return value(m.pre)+' → '+value(m.post);
}
function arCompact(e,n,orders=false){
  const r=arPeriod(e,n);
  if(!r)return small('未登记');
  return arMetrics.filter(([key])=>(key==='orders')===orders).map(([key,label])=>{
    const m=r[key];
    if(!m)return '';
    const line=arPair(key,m);
    const span=line||m.status||'尚未比较';
    const title=orders?n+' 天':label;
    return `<div class="ar-brief"><span>${title}</span>${strong(esc(span))}</div>`;
  }).join('')||small('未登记');
}
function arOutcome(e,n){
  const r=arPeriod(e,n);
  if(!r)return small('没有登记本期判断');
  const start=calendarOffset(e.date,1), end=r.due||calendarOffset(e.date,n);
  const first=calendarOffset(e.date,-n),last=calendarOffset(e.date,-1);
  const old=arMetrics.some(([key])=>r[key]?.old);
  const caption=arSpan(first,last)+' 对 '+arSpan(start,end);
  const columns=`<div class="ar-outcome ar-keys"><span>指标</span>${old?'<span>旧版</span>':''}<span>${old?'新版':'预计'}</span><span>实际</span></div>`;
  const metric=([key,label])=>{
    const m=r[key];
    if(!m)return '';
    const hit=m.hit===true?'ok':m.hit===false?'bad':'neutral';
    const note=m.actual?tag(m.actual,hit):small(esc(m.status||'尚未比较'));
    const fact=arPair(key,m);
    return `<div class="ar-outcome" data-days="${n}" data-metric="${key}">
      <span>${label}${small(esc(fact))}</span>
      ${old?`<span>${val(m.old)}</span>`:''}
      <span>${val(m.expected)}</span>
      <span>${note}${typeof m.hit==='boolean'?small(arHit(m.hit)):''}</span></div>`;
  };
  return `<div class="ar-checks ${old?'ar-old':''}">${small(caption)}${columns}${arMetrics.map(metric).join('')}</div>`;
}
function arEvents(products,studyMode=false,onlyOne=false){
  const entries=products.flatMap((p,i)=>arRows(p).map(e=>({p,i,e}))).sort((a,b)=>b.e.date.localeCompare(a.e.date));
  if(!entries.length)return '<div class="empty">还没有记录这款商品的动作。</div>';
  const rows=entries.map(({p,e,i})=>{
    const link=studyMode?arProduct(p,i):identity(p)+moduleButton('actions','只看这款',p.asin);
    const who=onlyOne?'':link;
    const background=small(esc(e.context));
    const anchor=small(e.anchorAsin?'本品 '+esc(e.anchorAsin):'');
    const act=who+`<div class="ar-day">${esc(e.date)}</div>`+strong(esc(e.action))+anchor+background;
    const explain=(caption,text)=>text?`<p><b>${caption}</b>${esc(text)}</p>`:'';
    const simultaneous=(e.otherChanges||[]).slice(0,2).map(x=>x.date.slice(5).replace('-','/')+' '+x.label+' '+x.before.toFixed(2)+(x.after>x.before?' ↑ ':' ↓ ')+x.after.toFixed(2)).join('，');
    const review=explain('后来怎样',e.lesson)+explain('同期变价',simultaneous)+explain('当时依据',e.reason)+explain('还要考虑',e.risk);
    const advice=arList([e.response,e.stop])+explain('旧版应对',e.oldResponse)+explain('回看',e.decision);
    return `<tr data-ar-action="${esc(e.date)}">${td(act,'ar-action')}${td(arOutcome(e,3),'ar-three')}${td(arOutcome(e,7),'ar-seven')}${td(review,'ar-reason')}${td(advice,'ar-response')}</tr>`;
  });
  const title=onlyOne?'动作前后 · '+esc(products[0].asin):'全部动作';
  const caption='跳过动作当天，比较前后相同天数。排名看中位数，越小越好。自然分和本品订单看合计。'+(studyMode?'对错标记指新版判断。':'');
  return section(title,caption,table(['哪天做了什么','前后 3 天','前后 7 天','判断与复盘','运营建议'],rows,'ar-events'));
}
function actionReview(list){
  const selected=state.locked?list.filter(p=>p.asin===state.locked):list;
  return arEvents(selected,false,Boolean(state.locked));
}
function arOverview(products){
  const rows=products.map((p,i)=>{
    const e=arRows(p)[0];
    const action=strong(esc(e.action))+small(esc(e.date));
    const response=(ACTIONS[p.actionCode]?tag(ACTIONS[p.actionCode],p.actionCode):'')+bulletList(p);
    return `<tr data-ar-open="${i}" data-row="${esc(p.asin)}">${td(arProduct(p,i))}${td(action,'ar-action')}
      ${td(arCompact(e,3),'ar-three')}${td(arCompact(e,7),'ar-seven')}
      ${td(arCompact(e,3,true)+arCompact(e,7,true)+small(esc(e.anchorAsin)),'ar-orders')}
      ${td(esc(p.reviewTakeaway||e.lesson||''),'ar-reason')}${td(response,'ar-response')}</tr>`;
  });
  return section('逐款复盘','每款列出最近一次动作，点商品查看历次判断。箭头左侧是动作前，右侧是动作后。',
    table(['商品','最近动作','竞品前后 3 天','竞品前后 7 天','本品订单','这次学到什么','运营建议'],rows,'ar-products'));
}
function arScorePair(a,b,lower=false){
  const cls=a===b?'':(b>a)!==lower?'gain':'loss';
  return `<span class="ar-compare">${num(a)} <i>→</i> <b class="${cls}">${num(b)}</b></span>`;
}
function arStats(rows,conclusion){
  const s=rows?.[0];
  if(!s)return '';
  const card=(text,a,b,count,extra='',smaller=false)=>`<div><h3>${text}</h3>
    ${count>0?arScorePair(a,b,smaller):'<b>无可比项目</b>'}
    ${small(count>0?'共 '+num(count)+' 项　'+(smaller?'越少越好':arRate(a,count)+' → '+arRate(b,count)):'')}
    ${small(extra)}</div>`;
  return `<div class="ar-mobile-label">成绩从旧版指向新版</div><section class="ar-stats">${card('实际有变化，方向说对',s.oldChangeHit,s.newChangeHit,s.changed)}
    ${card('没有变化却误报',s.oldFalse,s.newFalse,s.stable,'',true)}
    ${card('全部说对',s.oldHit,s.newHit,s.total)}
    <div><h3>假设都不变，说对</h3><b class="ar-compare">${arCount(s.stable,s.total)}</b>${small(arRate(s.stable,s.total))}</div>
  </section>${conclusion?`<p class="ar-conclusion">${esc(conclusion)}</p>`:''}`;
}
function arScores(rows){
  const body=rows.map((s,i)=>{
    const pair=(a,b,total,less=false)=>total>0?arScorePair(a,b,less)+small('共 '+num(total)+' 项'):'—';
    return `<tr${i===0?' class="anchor-row"':''}>${td(esc(s.name))}${td(pair(s.oldChangeHit,s.newChangeHit,s.changed),'ar-changed')}
      ${td(pair(s.oldFalse,s.newFalse,s.stable,true),'ar-false')}${td(pair(s.oldHit,s.newHit,s.total),'ar-total')}
      ${td(arCount(s.stable,s.total),'ar-steady')}</tr>`;
  });
  return section('分项对照','旧版 → 新版。误报越少越好。3 天和 7 天有重叠，成绩按判断项统计。',
    table(['项目','实际有变化，方向说对','没有变化却误报','全部说对','假设都不变，说对'],body,'ar-scores'));
}
function initActionStudy(){
  const products=arProducts(RAW_DATA), study=RAW_DATA.study;
  const events=products.flatMap(arRows);
  const view=byId('view'),navHost=byId('moduleNav'),exportButton=byId('export');
  const scopes=[['products','逐款复盘'],['all','全部动作'],['scores','成绩对照']];
  let scope='products',active=null,origin=null;
  document.body.classList.add('ar-study');
  document.querySelector('h1').textContent=study.title||'竞品动作与效果';
  byId('datasets').hidden=true;
  byId('headline').textContent=study.subtitle||'历史盲测 · 先记判断，再看结果';
  exportButton.title='导出全部商品和历次动作，含每项判断的对照结果';
  exportButton.addEventListener('click',async()=>{
    exportButton.disabled=true;
    try{await exportActionStudy()}
    catch(error){showToast('导出失败，'+error.message)}
    finally{exportButton.disabled=false}
  });
  function render(){
    const single=active!==null,p=single?products[active]:null;
    const records=single?p.actionReviews:events;
    byId('freshnessStrip').innerHTML=`<span>${single?'只看本款':products.length+' 款'} · ${records.length} 次动作</span><span>动作日期 ${days(records.map(e=>e.date))}</span>${small(esc(study.sourceNote))}`;
    navHost.innerHTML='<div class="frame">'+(single?
      `<button data-ar-back>← 返回${scope==='all'?'全部动作':'逐款复盘'}</button><b>${esc(p.asin)}</b>`:
      scopes.map(([id,title])=>`<button data-ar-view="${id}" aria-pressed="${id===scope}" class="${id===scope?'active':''}">${title}</button>`).join('')+
      '<span class="ar-caption">成绩从旧版指向新版</span>')+'</div>';
    byId('tools').innerHTML=single?
      `<section class="focus ar-focus">${arProduct(p)}<div>${strong(esc(p.reviewTakeaway))}${bulletList(p)}</div></section>`:
      (scope==='all'?'':arStats(study.summary,study.conclusion));
    view.innerHTML=single?arEvents([p],true,true):scope==='products'?arOverview(products):scope==='all'?arEvents(products,true):arScores(study.summary);
    view.insertAdjacentHTML('beforeend','<p class="ar-note">排名前进记为升。排名相差至少 10%、自然分相差至少 20%、本品订单相差至少 20% 且至少 2 单才算变化。同期增减不能证明因果，建议未代为执行。</p>');
  }
  function back(){
    if(active===null)return;
    const i=active;active=null;render();
    const scroller=view.querySelector('.scroll');
    if(scroller&&origin){scroller.scrollTop=origin.top;scroller.scrollLeft=origin.left}
    const focus=view.querySelectorAll('[data-ar-item="'+i+'"]')[origin?.index||0];
    focus?.focus({preventScroll:true});
    if(origin)window.scrollTo({top:origin.window,behavior:'instant'});
    focus?.closest('tr')?.classList.add('flash');
    origin=null;
  }
  document.addEventListener('click',event=>{
    const el=event.target.closest('[data-ar-item],[data-ar-open],[data-ar-back],[data-ar-view]');
    if(!el||event.target.closest('a'))return;
    const d=el.dataset;
    if('arBack' in d){back();return}
    if('arView' in d){
      if(scope===d.arView)return;
      scope=d.arView;active=null;render();
      navHost.querySelector('.active')?.focus({preventScroll:true});
    }else{
      const i=Number(d.arItem??d.arOpen);
      if(!products[i])return;
      const scroller=view.querySelector('.scroll');
      const index=[...view.querySelectorAll('[data-ar-item="'+i+'"]')].indexOf(el);
      origin={top:scroller?.scrollTop||0,left:scroller?.scrollLeft||0,index:Math.max(index,0),window:window.scrollY};
      active=i;render();
      navHost.querySelector('button').focus({preventScroll:true});
    }
    window.scrollTo({top:0,behavior:'instant'});
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape')back()});
  render();
}
function actionStudyWorkbook(data){
  const products=arProducts(data),sheets=[],study=data.study;
  function sheet(name,columns,frozen=2){
    const entry={name,columns,frozen,rows:[],add(anchorRow,...values){
      if(values.length!==columns.length)throw Error('请检查「'+name+'」表头和内容。');
      this.rows.push({anchorRow,values});
    }};
    sheets.push(entry);
    return entry;
  }
  const summary=sheet('逐款复盘',[
    ['子 ASIN',18],['首图',13],['品牌',21],['规格',28],['动作次数',14],['最近日期',16],['最近动作',38],
    ['竞品前后 3 天',32],['竞品前后 7 天',32],['本品 ASIN',18],['本品订单',30],['这次学到什么',52],['运营建议',65]
  ]);
  const events=sheet('全部动作',[
    ['子 ASIN',18],['品牌',20],['动作日期',16],['做了什么',38],['本品 ASIN',18],['当时的情况',42],
    ['竞品前后 3 天',32],['竞品前后 7 天',32],['本品订单',30],['当时依据',45],['其他可能',47],['事后复盘',52],['应对条件',52],['旧版依据',50],['旧版应对',48],['运营建议',65]
  ]);
  const detail=sheet('历史判断',[
    ['子 ASIN',18],['品牌',20],['动作日期',16],['竞品动作',41],['本品 ASIN',18],['天数',10],['指标',16],
    ['动作前',28],['动作后',28],['旧版预计',16],['新版预计',16],['实际变化',16],['前期值',16],['后期值',16],
    ['旧版结果',25],['新版结果',25],['事后复盘',50],['应对条件',48],['运营建议',64]
  ]);
  const scores=sheet('成绩对照',[
    ['项目',26],['实际有变化',16],['旧版说对变化',19],['新版说对变化',19],['实际未变',16],
    ['旧版误报',14],['新版误报',14],['全部判断',16],['旧版说对',16],['新版说对',16],['假设不变说对',19]
  ],1);
  const sources=sheet('资料与说明',[['项目',23],['说明',68],['日期或依据',42]],1);
  const numbered=items=>arBulletLines(items).map((s,i)=>(i+1)+'. '+s).join('\n');
  function brief(e,n,orders=false){
    const r=arPeriod(e,n);
    if(!r)return null;
    return arText(arMetrics.filter(([key])=>(key==='orders')===orders).map(([key,label])=>{
      if(!r[key])return '';
      return (orders?n+' 天':label)+'　'+(arPair(key,r[key])||r[key].status||'尚未比较');
    }));
  }
  const orders=e=>arText([brief(e,3,true),brief(e,7,true)]);
  for(const p of products){
    const rows=arRows(p),latest=rows[0];
    summary.add(false,p.asin,null,p.brand,p.size||p.selectedVariant,rows.length,latest.date,latest.action,
      brief(latest,3),brief(latest,7),latest.anchorAsin,orders(latest),p.reviewTakeaway,numbered(p.actionBullets));
    for(const e of rows){
      const tips=numbered([e.response,e.stop]);
      events.add(false,p.asin,p.brand,e.date,e.action,e.anchorAsin,e.context,brief(e,3),brief(e,7),
        orders(e),e.reason,e.risk,e.lesson,e.decision,e.oldReason,e.oldResponse,tips);
      for(const r of e.results||[])for(const [key,label] of arMetrics){
        const m=r[key];
        if(!m)continue;
        const range=(a,b)=>calendarOffset(e.date,a)+' 至 '+calendarOffset(e.date,b);
        detail.add(false,p.asin,p.brand,e.date,e.action,e.anchorAsin,r.days,label,range(-r.days,-1),range(1,r.days),
          m.old,m.expected,m.actual,m.pre,m.post,m.old?arHit(m.oldHit,m.status):null,arHit(m.hit,m.status),e.lesson,e.decision,tips);
      }
    }
  }
  for(const [i,r] of study.summary.entries()){
    scores.add(i===0,r.name,r.changed,r.oldChangeHit,r.newChangeHit,r.stable,r.oldFalse,r.newFalse,r.total,r.oldHit,r.newHit,r.stable);
  }
  sources.add(true,'历史盲测',study.title,study.subtitle);
  sources.add(false,'结论',study.conclusion,study.sourceNote);
  sources.add(false,'比较时间','跳过动作当天，对比前后相同天数。3 天和 7 天的日期有重叠。','排名取中位数，自然分与本品订单取合计。');
  sources.add(false,'怎样算变化','小类排名取中位数，相差至少 10%。自然分相差至少 20%。本品订单相差至少 20% 且至少 2 单。','升代表排名前进或数量增加。');
  sources.add(false,'怎样看成绩','误报指实际没变却判断会变。若每一项都猜持平，正确次数等于实际未变项数。','订单同期变化不能单独证明因果。');
  for(const ds of data.datasets)for(const source of ds.freshness||[])sources.add(false,source.label,source.source,source.time);
  return {products,sheets,summary,sources,sheet,title:study.title||'竞品动作与效果'};
}
async function exportActionStudy(){
  const report=actionStudyWorkbook(RAW_DATA);
  const pictures=await xlsxPictures(report);
  const {blob,continued}=xlsxPackage(report,pictures);
  const url=URL.createObjectURL(blob),link=document.createElement('a');
  link.href=url;
  link.download='竞品动作与效果_'+days(report.products.flatMap(p=>p.actionReviews.map(e=>e.date)))+'.xlsx';
  document.body.appendChild(link);
  try{
    link.click();
    showToast('已导出全部 '+report.products.length+' 款商品的动作、判断与复盘。'+(continued?'较长内容见「长文续读」。':''));
  }finally{link.remove();setTimeout(()=>URL.revokeObjectURL(url),10000)}
}
