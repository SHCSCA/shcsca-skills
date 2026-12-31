// Comparison uses matched, sealed outcomes. Every product keeps its own dates.
function initComparison(){
  const products=RAW_DATA.datasets.flatMap(ds=>ds.products.map(p=>({
    ds,p,rows:(p.followups||[]).filter(r=>r.kind==='forecast'&&r.earlier)
  })));
  const valid=r=>typeof r.baselineHit==='boolean'&&[r.status,r.earlier.status].every(s=>s==='hit'||s==='miss');
  const moved=r=>valid(r)&&!r.baselineHit;
  const correct=r=>r.status==='hit';
  const oldCorrect=r=>r.earlier.status==='hit';
  const misses=r=>valid(r)&&r.baselineHit&&(!correct(r)||!oldCorrect(r));
  const view=byId('view'),toolsHost=byId('tools'),navHost=byId('moduleNav');
  const exportButton=byId('export');
  const all=products.flatMap(o=>o.rows);
  const range=rows=>days(rows.map(r=>r.madeOn));
  let active=null,filter='all',lastTop=0,lastLeft=0;
  document.body.classList.add('compare-page');
  document.querySelector('h1').textContent=RAW_DATA.comparisonNote?'历史判断 · '+RAW_DATA.comparisonNote:'历史判断 · 新旧方法对比';
  byId('headline').textContent=products.length+' 款 · 每款两版使用同一份资料';
  byId('datasets').hidden=true;
  exportButton.title='导出全部 '+products.length+' 款的判断和复盘';
  exportButton.addEventListener('click',async()=>{
    exportButton.disabled=true;
    try{await exportComparison()}
    catch(error){showToast('导出失败，'+error.message)}
    finally{exportButton.disabled=false}
  });
  function pair(rows,key){
    const sample=rows.filter(key==='moved'?moved:key==='false'?r=>valid(r)&&r.baselineHit:valid);
    const count=f=>sample.filter(f).length;
    const isFalse=key==='false';
    const a=isFalse?sample.length-count(oldCorrect):count(oldCorrect);
    const b=isFalse?sample.length-count(correct):count(correct);
    const size=sample.length;
    const gain=(b-a)*(isFalse?-1:1);
    const cls=gain>0?'gain':gain<0?'loss':'';
    const note=!size?(key==='moved'?'无变化':isFalse?'没有持平项':'未计分'):'';
    const ratio=n=>isFalse?n+' 项':n+' / '+size;
    return {a,b,size,cls,html:note?small(note):
      `<span class="cmp-score">${ratio(a)} <i>→</i> <b class="${cls}">${ratio(b)}</b></span>`};
  }
  function stats(rows){
    const metrics=[['moved','实际有变化时说对'],['false','没有变化却误报'],['total','全部判断说对']];
    const periods=[3,7].filter(n=>rows.some(r=>r.horizon===n));
    const cases=rows.filter(valid), excluded=rows.length-cases.length;
    const changed=cases.filter(moved);
    const fixed=changed.filter(r=>correct(r)&&!oldCorrect(r)).length;
    const lost=changed.filter(r=>!correct(r)&&oldCorrect(r)).length;
    const percentage=(n,d)=>Number((100*n/d).toFixed(1))+'%';
    return `<div class="cmp-intro"><b>旧版 → 新版</b>
      <span>${changed.length?'实际变化 '+changed.length+' 项，新版改对 '+fixed+' 项，原本说对却改错 '+lost+' 项。':'本组没有可比较的变化。'}${excluded?'另有 '+excluded+' 项不能比较。':''}</span></div>
      <div class="cmp-stats">${metrics.map(([key,title])=>{
        const s=pair(rows,key);
        const suffix=!s.size?'':key==='false'?'共 '+s.size+' 项没有变化，误报越少越好':percentage(s.a,s.size)+' → '+percentage(s.b,s.size);
        return `<section><h2>${title}</h2><div class="cmp-total">${s.html}</div>${small(suffix)}
          ${periods.map(n=>`<div class="cmp-period"><span>${n} 天</span>${pair(rows.filter(r=>r.horizon===n),key).html}</div>`).join('')}</section>`;
      }).join('')}</div>`;
  }
  function item(p,i,open){
    const href=safeLink(p);
    const id=href?`<a href="${href}" target="_blank" rel="noreferrer noopener">${esc(p.asin)} ↗</a>`:esc(p.asin);
    const name=strong(esc(p.brand))+small(esc(p.size||p.selectedVariant||p.title));
    return `<div class="identity">${img(p)}<div>${name}<div>${id}</div>
      ${open?`<button class="name" data-compare-item="${i}">看这款的判断 →</button>`:''}</div></div>`;
  }
  function line(r){
    const diff=correct(r)!==oldCorrect(r);
    const verdict=!valid(r)?tag('未计分'):diff?(correct(r)?tag('新版改对','ok'):tag('新版改错','bad')):
      correct(r)?tag('都说对了'):tag(r.baselineHit?'都误报了':'都没说对','warn');
    const opinion=o=>tag(o.expected||'—',o.status==='hit'?'ok':o.status==='miss'?'bad':'neutral')+small(esc(o.reason));
    const amount=r.metric==='price'?movementBadge({value:priceDifference(r.pre,r.post)},true):'';
    const dateSpan=dates=>dates?.length?[...new Set([dates[0],dates.at(-1)])].map(shortDate).join('–'):'';
    const span=[dateSpan(r.priorDays),dateSpan(r.actualDays)].filter(Boolean).join(' 对 ');
    return `<tr>${td(strong(esc(r.label))+' · '+esc(r.horizon)+' 天'+small(esc(r.subject))+small(span)+verdict)}
      ${td(opinion(r.earlier),'cmp-old')}${td(opinion(r),'cmp-new')}
      ${td(strong(esc(r.actual||r.statusLabel))+' '+amount+small(esc(r.evidence)),'cmp-fact')}
      ${td(esc(r.why||r.criterion||'')+(r.next?small('下次　'+esc(r.next)):'') ,'cmp-lesson')}</tr>`;
  }
  function details(){
    const {rows}=products[active];
    const match=filter==='move'?moved:filter==='false'?misses:()=>true;
    const filters=[['all','全部',rows.length],['move','实际有变化',rows.filter(moved).length],['false','有误报',rows.filter(misses).length]];
    const shown=rows.filter(match).sort((a,b)=>Number(moved(b))-Number(moved(a))||a.horizon-b.horizon);
    const buttons=filters.filter(v=>v[2]).map(([k,name,n])=>`<button data-compare-filter="${k}" class="${filter===k?'selected':''}" aria-pressed="${filter===k}">${name} ${n}</button>`).join('');
    view.innerHTML=section('逐项复盘', '前后日期以每一项为准。价格比期末，排名用中位数，流量分看合计。',
      '<div class="filters cmp-filters">'+buttons+'</div>'+table(['指标与日期','旧版怎么想','新版怎么想','实际发生了什么','下次怎么做'],shown.map(line),'cmp-detail'));
  }
  function render(){
    const single=active!==null;
    const rows=single?products[active].rows:all;
    const sites=[...new Set((single?[products[active]]:products).map(o=>o.ds.marketplace))].join(' · ');
    byId('freshnessStrip').innerHTML=`<span>${esc(sites)} · 判断日 ${range(rows)}</span><span>3 天和 7 天均从次日算起，分开计分。两个时段有重叠。</span><span>${esc(RAW_DATA.dataNote||'')}</span>`;
    navHost.hidden=!single;
    navHost.innerHTML=single?`<div class="frame"><button data-compare-back>← 返回全部商品</button><b>${esc(products[active].p.asin)}</b></div>`:'';
    toolsHost.innerHTML=stats(rows);
    if(single){
      const {p}=products[active];
      toolsHost.innerHTML+=`<div class="focus cmp-focus">${item(p,active,false)}<div><b>${esc(p.reviewTakeaway)}</b>${bulletList(p)}</div></div>`;
      details();
    }else{
      const head=['商品 · 点击看详情','判断日','3 天说对'+small('仅看实际变化'),'7 天说对'+small('仅看实际变化'),'误报次数','这次学到什么','运营建议'];
      const body=products.map(({p,rows},i)=>{
        const counts=[3,7].map(n=>pair(rows.filter(r=>r.horizon===n),'moved').html);
        return `<tr data-compare-row="${i}" data-row="${esc(p.asin)}">${td(item(p,i,true))}${td(range(rows),'cmp-date')}
          ${td(counts[0],'cmp-three')}${td(counts[1],'cmp-seven')}${td(pair(rows,'false').html,'cmp-alarms')}
          ${td(esc(p.reviewTakeaway||p.actionReason),'cmp-finding')}${td(bulletList(p),'cmp-advice')}</tr>`;
      });
      view.innerHTML=section('逐款对比','旧版 → 新版　·　分母为真正发生变化的项数。误报指实际没变却预测会变。',table(head,body,'cmp-products'))+
        '<p class="cmp-foot">卖家精灵提供历史单件价、购物车和小类排名，西柚提供自然分与广告分。每款用同一天、同样的判断标准。历史盲测只能说明这批商品的表现。</p>';
    }
  }
  document.addEventListener('click',event=>{
    const el=event.target.closest('[data-compare-back],[data-compare-filter],[data-compare-row]');
    if(!el||event.target.closest('a'))return;
    const d=el.dataset;
    if('compareFilter' in d){
      filter=d.compareFilter; details();
      view.querySelector('[data-compare-filter="'+filter+'"]')?.focus({preventScroll:true});
      return;
    }
    if('compareBack' in d){
      const prev=active;active=null;render();
      const scroller=view.querySelector('.scroll');
      scroller.scrollTop=lastTop;scroller.scrollLeft=lastLeft;
      const button=view.querySelector('[data-compare-item="'+prev+'"]');
      button?.focus({preventScroll:true});
      button?.scrollIntoView({block:'nearest',inline:'nearest'});
      button?.closest('tr')?.classList.add('flash');
    }else{
      const scroller=view.querySelector('.scroll');
      lastTop=scroller.scrollTop;lastLeft=scroller.scrollLeft;
      active=Number(d.compareRow);filter='all';render();
      navHost.querySelector('button').focus({preventScroll:true});
      window.scrollTo({top:0,behavior:'instant'});
    }
  });
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&active!==null)navHost.querySelector('button')?.click();
  });
  render();
}
