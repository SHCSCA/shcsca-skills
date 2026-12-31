
const RAW_DATA = JSON.parse(document.getElementById('payload').textContent);
const MODULES = [
  ['overview','竞品总览'],['followup','历史判断'],['price','价格与购物车'],['ads','广告与曝光'],['rank','排名与自然流量'],
  ['keywords','核心关键词'],['inventory','变体与库存'],['reviews','口碑与改进'],['daily','逐日明细']
];
const ACTIONS = {anchor:'本品锚点',attack:'趁虚进攻',watch:'重点盯防',internal:'同店防内耗',learn:'拆解借鉴',hold:'暂不动'};
const state = {ds:0, module:'overview', locked:null, action:'', query:'', sort:'', size:'', drawer:null};
const byId = id => document.getElementById(id);
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const number = x => typeof x==='number' && Number.isFinite(x);
const num = x => number(x) ? x.toLocaleString('en-US',{maximumFractionDigits:2}) : '—';
const hash = x => number(x) ? '#'+num(x) : '—';
const val = x => x===null || x===undefined || x==='' ? '—' : esc(x);
const small = x => x ? '<small>'+x+'</small>' : '';
const strong = x => '<strong>'+x+'</strong>';
const tag = (text, kind='neutral') => `<span class="tag ${kind}">${esc(text)}</span>`;
const getDataset = () => RAW_DATA.datasets[state.ds];
const getProducts = () => getDataset().products;
const getAdviceBullets = p => p.actionBullets.map(t=>t.trim().replace(/^\s*\d+(?:\.(?!\d)|[、)）])\s*/,'')).filter(Boolean);
const bulletList = p => `<ol class="judgement-list">${getAdviceBullets(p).map(t=>'<li>'+esc(t)+'</li>').join('')}</ol>`;
const keyOf = p => JSON.stringify([getDataset().reviewMode==='blind'?'amz_workbench_memos_blind':'amz_workbench_memos_v2',getDataset().marketplace,getDataset().id,p.asin]);
const drafts = new Map();
function getMemo(p) {
  const k=keyOf(p);
  if(drafts.has(k)) return drafts.get(k);
  try { return localStorage.getItem(k) ?? p.defaultMemo ?? ''; } catch {return p.defaultMemo || '';}
}
function getFilteredProducts() {
  const a=getProducts();
  if(state.locked) return a.filter(p=>p.asin===state.locked);
  if(state.module!=='overview') return a;
  const q=state.query.trim().toLowerCase();
  const out=a.filter(p=>(!state.action||state.action===p.actionCode) && (!state.size||state.size===p.size) &&
    (!q || [p.asin,p.brand,p.title,p.selectedVariant,getMemo(p),...(p.keywords||[]).map(k=>k.keyword)].join(' ').toLowerCase().includes(q)));
  const sortKeys={price:p=>p.effectivePrice,rank:p=>p.latestRank,ads:p=>p.ad7d?.[2],stars:p=>p.reviews,
    priority:p=>Object.keys(ACTIONS).indexOf(p.actionCode)};
  return out.sort((p,q)=>{
    if(!!p.isAnchor!==!!q.isAnchor)return p.isAnchor?-1:1;
    const key=sortKeys[state.sort]; if(!key)return 0;
    const x=key(p),y=key(q);
    if(!number(x)||!number(y))return +number(y)-(+number(x));
    return (x-y)*(['ads','stars'].includes(state.sort)?-1:1);
  });
}
const shortDate = d => d ? esc(String(d).replace(/^\d{4}-/,'').replace('-','/')) : '—';
function shift(iso,n){
  return calendarOffset(iso,n);
}
function days(dates) {
  const values=[...new Set(dates.filter(Boolean))].sort();
  return !values.length ? '未提供日期' : values.length===1 ? esc(values[0]) : esc(values[0])+' 至 '+esc(values.at(-1));
}
const scoreDay=p=>p.scoreThrough || null;
const reportDay=()=>getDataset().asOfDate;
const price = x => {
  if(x==null||x===''||x==='—')return '—';
  if(!Number.isFinite(+x))return val(x);
  const currency=getDataset().currency || 'USD';
  try{return new Intl.NumberFormat('en-US',{style:'currency',currency}).format(+x);}
  catch{return esc(currency)+' '+num(+x);}
};
function movementBadge({value,note},flat=false){
  if(!number(value))return '';
  const direction=value>0?'up':value<0?'down':'same';
  const arrow=value>0?'↑':value<0?'↓':'→';
  const amount=value?price(Math.abs(value)):'持平';
  const badge=(value||flat)?`<span class="price-move ${direction}">${arrow} ${amount}</span>`:'';
  return badge+(note?`<span class="price-note">${esc(note)}</span>`:'');
}
function priceWithMovement(now,before,note=''){
  const value=priceDifference(before,now);
  return price(now)+movementBadge({value,note:value?note:''});
}
function currentAmount(p){
  const amount=price(p.effectivePrice);
  const diff=latestPriceChange(p,reportDay());
  return strong(amount)+' '+movementBadge(diff,true);
}
function termPosition(term,prefix){
  const rank=term[prefix+'Rank'],pos=searchPosition(term,prefix);
  const total=number(rank)?'第 '+num(rank)+' 名':'';
  if(!pos)return total||'—';
  return `<span class="search-position">${pos}</span>`+(total?' '+total:'');
}
function termChange(term,kind){
  const oldPrefix='prev7'+kind,newPrefix='curr7'+kind;
  const prev=term[oldPrefix+'Rank'],curr=term[newPrefix+'Rank'];
  const page=[oldPrefix,newPrefix].map(prefix=>searchPosition(term,prefix));
  const dir=number(prev)&&number(curr)&&prev!==curr?(prev>curr?' ↑':' ↓'):'';
  const before=number(prev)?num(prev):'—',after=number(curr)?num(curr):'—';
  const numbers=(!number(prev)&&!number(curr))?'—':before+' → '+after+dir;
  const path=`<span class="${dir?(prev>curr?'gain':'loss'):''}">${numbers}</span>`;
  return page.some(Boolean)?`<span class="search-position">${page[0]||'—'} → ${page[1]||'—'}</span>`+small('总名次 '+path):path;
}
function priceState(p){
  if(p.hasBuyBox===true)return tag(p.highPrice===true?'有购物车 · High price':'有购物车',p.highPrice===true?'warn':'ok');
  if(p.hasBuyBox===false)return tag(p.highPrice===true?'无购物车 · High price':'无主购物车','bad');
  return tag(p.highPrice===true?'购买框未确认 · High price':'页面未确认');
}
function stockState(p){
  if(p.stockQty==null)return tag('数量未显示');
  if(p.isLimitCapped)return tag('受限购遮挡，真实余量 ≥ '+num(p.stockQty),'warn');
  return tag('插件读数 '+num(p.stockQty)+' 件');
}
function change(v){
  const [before,after,pct]=v||[];
  if(!number(before)||!number(after))return '—';
  if(before===0)return after===0?'持平':`<span class="gain">0 → ${num(after)}</span>`;
  if(!number(pct))return '—';
  return `<span class="${pct>0?'gain':pct<0?'loss':''}">${pct>0?'+':''}${num(pct)}%</span>`;
}
const pair=v=>!v?'—':num(v[0])+' → '+num(v[1]);
function delta(v){
  const [x,y]=v||[];
  if(!number(x)||!number(y))return number(x)||number(y)?pair(v):'—';
  return `<span class="${x>y?'gain':x<y?'loss':''}">${pair(v)}${x===y?'':x>y?' ↑':' ↓'}</span>`;
}
const rangeLabel=(day,n)=>day ? shortDate(shift(day,-2*n+1))+'–'+shortDate(shift(day,-n))+' 对 '+shortDate(shift(day,1-n))+'–'+shortDate(day) : '未提供完整日期';
const basis=day=>day?'3 天 '+rangeLabel(day,3)+'　·　7 天 '+rangeLabel(day,7):'没有可比较的日序列';
function advice(p) {
  const memo=getMemo(p);
  return tag(ACTIONS[p.actionCode],p.actionCode)+bulletList(p)+(memo?small('备注　'+esc(memo)):'');
}
function safeLink(p){
  try{const u=new URL(p.link);if(['https:','http:'].includes(u.protocol))return esc(u.href);}catch{}
  return '';
}
function img(p) {
  return `<img class="thumb" src="${p.image}" alt="${esc(p.asin)}" />`;
}
function identity(p,full=false){
  const href=safeLink(p),asin=href?`<a href="${href}" target="_blank" rel="noreferrer noopener">${esc(p.asin)} ↗</a>`:esc(p.asin);
  return `<div class="identity">${img(p)}<div>
    <button data-edit="${esc(p.asin)}" class="name">${esc(p.brand)}</button>${p.isAnchor?tag('本品','anchor'):''}
    <div>${asin}</div>${small(val(p.size||p.selectedVariant))}
    ${full?'<div class="mini-actions">'+moduleButton('reviews','★ '+num(p.star)+' ('+num(p.reviews)+')',p.asin)+moduleButton('inventory','FBA '+price(p.fbaFee),p.asin)+moduleButton('daily','逐日',p.asin)+'</div>':''}
    </div></div>`;
}
function section(title,caption,inside){
  return `<section class="panel"><div class="heading"><h2>${title}</h2>${small(caption)}</div>${inside}</section>`;
}
const td=(s,cls='')=>`<td class="${cls}">${s}</td>`;
const table=(head,rows,cls='')=>`<div class="scroll"><table class="${cls}"><thead><tr>${head.map(h=>'<th scope="col">'+h+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
function moduleButton(id,name,asin){
  return `<button data-module="${id}" ${asin?'data-asin="'+esc(asin)+'"':''} class="${state.module===id?'active':''}">${esc(name)}</button>`;
}
function nav(){
  const ds=getDataset();
  byId('export').title='导出「'+ds.name+'」全部 '+ds.products.length+' 款，包含本机备注';
  byId('headline').textContent=[ds.marketplace,ds.categoryName,ds.asOfDate,ds.subtitle].filter(Boolean).join('  ·  ');
  byId('datasets').innerHTML=RAW_DATA.datasets.map((d,i)=>`<button class="${i===state.ds?'selected':''}" data-dataset="${i}">${esc(d.name)} <b>${d.products.length}</b></button>`).join('');
  byId('freshnessStrip').innerHTML=ds.freshness.map(f=>`<span><b>${esc(f.label)}</b>　${esc(f.time)} · ${esc(f.source)}</span>`).join('');
  byId('moduleNav').innerHTML='<div class="frame">'+MODULES.map(([id,n])=>moduleButton(id,n)+(id==='overview'&&getProducts().some(p=>p.actionReviews?.length)?moduleButton('actions','竞品动作与效果'):'')).join('')+'</div>';
  const p=getProducts().find(p=>p.asin===state.locked);
  byId('lockBarHost').innerHTML=p?`<section class="focus">
    ${identity(p)}<div><b>仅显示这一款</b>　${currentAmount(p)}　${priceState(p)}${small('切换模块仍只看本款。')}</div>
    <div class="actions"><button data-edit="${esc(p.asin)}">建议和备注</button><button data-all>显示全部</button>
    <button class="primary" data-module="overview">← 返回总览原行</button></div></section>`:'';
}
function tools(){
  const el=byId('tools');
  if(state.module!=='overview'){
    const p=getProducts().find(p=>state.locked?p.asin===state.locked:p.isAnchor);
    if(state.module!=='followup'&&p?.followups?.length)el.innerHTML=followupStrip(p);
    else el.replaceChildren();
    return;
  }
  const all=getProducts(),a=all.find(v=>v.isAnchor);
  const review=reviewCard(all);
  const groups=Object.keys(ACTIONS).map(k=>[k,all.filter(p=>p.actionCode===k)]).filter(([,products])=>products.length);
  const focus=groups.filter(([k])=>k!=='anchor').slice(0,2);
  const facts=a?`<b>${esc(a.brand)}　${hash(a.latestRank)}</b>${small((getDataset().reviewMode==='blind'?'当日报价 ':'当前报价 ')+currentAmount(a)+' · '+(a.hasBuyBox===true?'有购物车':a.hasBuyBox===false?'无主购物车':'购买状态未确认'))}`:'<b>未指定本品</b><small>可补充本品 ASIN 开启本品锚点对比</small>';
  const sizes=[...new Set(all.map(p=>p.size).filter(Boolean))];
  const option=([id,t],sel)=>`<option value="${esc(id)}" ${String(sel)===String(id)?'selected':''}>${esc(t)}</option>`;
  el.innerHTML=`<div class="summary">
    <div><span>本品锚点</span>${facts}</div>
    ${focus.map(([k,list])=>`<button data-action="${k}"><span>${ACTIONS[k]} · ${list.length} 款</span><b>${esc(list[0].brand)}</b>${small(esc(list[0].shortAction||list[0].actionReason))}</button>`).join('')}
    ${review || `<div><span>库存与购买限制</span><b>${all.filter(p=>p.isLimitCapped).length} 款达到可选上限</b>${small('数量未显示 '+all.filter(p=>p.stockQty==null).length+' 款。不能仅凭读数判断断货。')}</div>`}
  </div>
  <div class="filters">
    <input type="search" id="search" aria-label="搜索商品" placeholder="ASIN、品牌、搜索词或备注" value="${esc(state.query)}">
    ${[['','全部',all.length],...groups.map(([k,a])=>[k,ACTIONS[k],a.length])].map(([k,s,n])=>`<button data-action="${k}" aria-pressed="${state.action===k}" class="${state.action===k?'selected':''}">${s} ${n}</button>`).join('')}
    ${sizes.length>1?`<select id="sizes" aria-label="规格">${[['','全部规格'],...sizes.map(s=>[s,s])].map(o=>option(o,state.size)).join('')}</select>`:''}
    <select id="sort" aria-label="排序">${[['','本品置顶'],['priority','按行动顺序'],['rank','小类排名'],['price','报价从低到高'],['ads','周广告分增幅'],['stars','评分数']].map(o=>option(o,state.sort)).join('')}</select>
    <button data-reset>复原</button>
  </div>`;
}
function overview(list){
  const hasMoves=getProducts().some(p=>p.actionReviews?.length);
  const showHistory=getProducts().some(p=>p.followups?.length);
  const historyTitle='历史判断'+small((getDataset().reviewMode==='blind'?'历史模拟':'最近到期')+' · 说对 / 已验证');
  const cutoffs=[...new Set(list.map(scoreDay))];
  const last=cutoffs.length===1&&cutoffs[0]?'至 '+shortDate(cutoffs[0]):'见各款日期';
  const rows=list.map(p=>{
    const id=esc(p.asin),top=p.keywords?.[0],h=p.hourlyAdCompare;
    const jump=(m,s,cls='')=>`<td class="drill-cell ${cls}" data-module="${m}" data-asin="${id}" role="button" tabindex="0">${s}</td>`;
    const current=currentAmount(p)+' '+priceState(p)+small(p.primeNow!=null?'会员 '+price(p.primeNow):'')+small(esc(p.shortAction||p.dealNote||p.promotionCondition||''))+
      small(p.conditionalPrice!=null?'符合条件 '+price(p.conditionalPrice):'');
    const stock=stockState(p)+small(num(p.variantCount)+' 个变体 · '+val(p.seller))+small(p.delivery?'预计 '+esc(p.delivery)+' 送达':'');
    const rankings=`<div class="rank">${strong(hash(p.latestRank))}${spark(trendDays(p),true)}</div><div class="nowrap">3 天中位　${delta(p.rank3d)}<br>7 天中位　${delta(p.rank7d)}</div>${small('近 30 天销量档 '+val(p.salesTier))}`;
    const traffic=`<div class="nowrap">广告　${change(p.ad3d)} / ${change(p.ad7d)}<br>自然　${change(p.org3d)} / ${change(p.org7d)}</div>`+
      (h?small(shortDate(h.currentDate)+' SP　'+num(h.previousCount)+' → '+num(h.currentCount)+' 次'):'')+(cutoffs.length>1?small('日分至 '+shortDate(scoreDay(p))):'');
    const term=top?strong(esc(top.keyword))+small('自然 7 天 '+termChange(top,'Or'))+small('自然 '+termPosition(top,'latestOr')+'　'+val(top.orUpdated))+small('SP '+termPosition(top,'latestSp')+'　'+val(top.spUpdated)):'未采到关键词';
    return `<tr id="row-${id}" data-row="${id}" class="${p.isAnchor?'anchor-row':''}">
      <td>${identity(p,true)}</td>${jump('price',current,'price-cell')}${jump('inventory',stock)}
      ${jump('rank',rankings)}${jump('ads',traffic)}${jump('keywords',term,'term')}
      ${hasMoves?(p.actionReviews?.length?jump('actions',strong(esc(p.actionReviews[0].action))+small(esc(p.actionReviews[0].date)+' · 看前后效果')):td(p.isAnchor?'对照本品':'近期无新增动作')):''}
      ${showHistory?jump('followup',followupCell(p),'followup-cell'):''}
      <td tabindex="0" role="button" data-edit="${id}" class="drill-cell judgement-box">${advice(p)}</td></tr>`;
  });
  return table(['商品 · 首图和规格','报价与购物车'+small(shortDate(reportDay())+' 较前日'),'库存与变体'+small(shortDate(reportDay())),'小类排名'+small('最新单次 · 前期 → 近期'),'流量分 · 3 天 / 7 天'+small(last),'主要流量词'+small('点入看全部词'),...(hasMoves?['竞品动作与效果']:[]),...(showHistory?[historyTitle]:[]),'运营建议'],rows,showHistory?'overview with-followup':'overview');
}


// followupSummary in export.js keeps the dates and denominators identical in both views.
function reviewCard(products){
  const rows=products.flatMap(p=>p.followups||[]);
  const {periods,nextDue}=followupSummary(rows);
  const checked=periods.filter(s=>s.scored);
  if(!checked.length&&!nextDue)return '';
  const line=checked.map(s=>s.horizon+' 天 '+s.hits+'/'+s.scored).join(' · ');
  const note=checked.length?[...new Set(checked.map(s=>shortDate(s.madeOn)))].join('、')+' 判断 · 看漏了什么 →':'到期后再看结果';
  return `<button data-module="followup"><span>${getDataset().reviewMode==='blind'?'历史盲测':'历史判断'} · 说对几项</span><b>${esc(line||shortDate(nextDue)+' 复查')}</b>${small(note)}</button>`;
}
function followupGaps(s){
  return [s.missing?'缺记录 '+s.missing+' 项':'',s.changed?'不可比 '+s.changed+' 项':''].filter(Boolean).join(' · ');
}
function followupStrip(p){
  const {periods,nextDue,events}=followupSummary(p.followups);
  const scores=periods.map(s=>`<span>${esc(s.horizon)} 天 · ${shortDate(s.madeOn)} 判断　${s.scored?'说对 '+s.hits+' / '+s.scored+' 项':followupGaps(s)}</span>`).join('');
  return `<button data-module="followup" data-asin="${esc(p.asin)}" class="followup-strip">
    <b>${p.isAnchor?'本品':'本款'}复查 · ${esc(p.asin)}</b>${getDataset().reviewMode==='blind'?tag('历史模拟','warn'):''}
    ${scores}${nextDue?tag(shortDate(nextDue)+' 复查','learn'):''}
    <span class="followup-link">${!scores&&events?'看动作前后':'看详情'} →</span></button>`;
}
function followupCell(p){
  const {periods,nextDue,events}=followupSummary(p.followups);
  if(!periods.length&&!nextDue&&!events)return '暂无判断记录';
  const sameDay=new Set(periods.map(s=>s.madeOn)).size===1;
  const scores=periods.map(s=>
    `<div>${esc(s.horizon)} 天　${strong(s.scored?s.hits+' / '+s.scored:'未计分')}${sameDay?'':small(shortDate(s.madeOn)+' 判断')}${small(followupGaps(s))}</div>`).join('');
  const when=sameDay?small(shortDate(periods[0].madeOn)+' 判断'):'';
  const plan=nextDue?(!scores?'尚未到期':'')+small(shortDate(nextDue)+' 复查'):'';
  const warning=p.followups?.some(r=>r.alert)?tag('已出现变化','warn'):'';
  return warning+scores+when+plan+`<span class="followup-link">${!scores&&events?'看动作前后':'看详情'} →</span>`;
}

function followupTotals(rows){
  const {periods,nextDue}=followupSummary(rows);
  const scores=periods.map(s=>{
    const hits=s.scored?`说对 ${s.hits} / ${s.scored} 项`:'';
    const control=s.compared?`假设不变，说对 ${s.baselineHits} / ${s.compared} 项`:'';
    return `<div><b>${esc(s.horizon)} 天　${hits}</b>${small([control,followupGaps(s)].filter(Boolean).join(' · '))}</div>`;
  }).join('');
  return scores+(nextDue?tag(nextDue+' 复查','learn'):'');
}
function followupTiming(r){
  const span=dates=>{
    const first=dates[0],last=dates.at(-1);
    return first===last?esc(first):esc(first)+' 至 '+(first.slice(0,4)===last.slice(0,4)?shortDate(last):esc(last));
  };
  const sample=r.priorDays?.length&&r.actualDays?.length?
    span(r.priorDays)+' 对 '+span(r.actualDays):r.dueOn?esc(r.dueOn)+(r.status==='early'?' 复查':' 到期'):'';
  return small([sample,r.reviewedOn?'复盘于 '+esc(r.reviewedOn):''].filter(Boolean).join(' · '));
}
function followupResult(r,ownCriterion){
  const forecast=r.kind==='forecast';
  const status=tag(r.statusLabel,forecast&&r.status==='hit'?'ok':forecast&&r.status==='miss'?'bad':r.status==='missing'?'warn':'neutral');
  const expected=r.expected?(forecast?'预计':'预期')+esc(r.expected):'';
  const actual=r.actual?'实际'+esc(r.actual):'';
  const checked=r.status==='hit'||r.status==='miss';
  const control=forecast&&checked&&typeof r.baselineHit==='boolean'?
    small('假设不变　'+[esc(r.baselineExpected),r.baselineHit?'能说对':'会说错'].filter(Boolean).join(' · ')):'';
  const note=(label,text,cls='')=>text?`<p${cls?' class="'+cls+'"':''}><b>${label}</b>${esc(text)}</p>`:'';
  return `<div class="followup-result">
    <div class="followup-outcome"><b>${esc(r.horizon)} 天</b>${status}${strong([expected,actual].filter(Boolean).join(' → '))}</div>
    ${followupTiming(r)}${note(checked?'实际记录':'说明',r.evidence)}${checked&&r.metric==='price'?movementBadge({value:priceDifference(r.pre,r.post)},true):''}${control}
    ${ownCriterion?note('判断标准',r.criterion):''}
    ${note(r.status==='miss'?'错在哪':'怎么看',r.why)}${note('下一步',r.next,'followup-next')}
    ${note('当时依据',r.reason)}${note('什么会推翻判断',r.risk)}
  </div>`;
}
function followupGroup(rows){
  const set=new Map();
  for(const r of rows){
    const key=JSON.stringify([r.metric,r.subject||'']);
    if(!set.has(key))set.set(key,[]);
    set.get(key).push(r);
  }
  return [...set.values()].sort((a,b)=>+b.some(r=>r.status==='miss')-+a.some(r=>r.status==='miss')).map(values=>{
    const first=values[0];
    const common=values.every(r=>r.criterion===first.criterion);
    const columns=[3,7].map(n=>values.filter(r=>r.horizon===n)).filter(a=>a.length);
    return `<article class="followup-grid">
      <div><h3>${esc(first.label||first.metric)}</h3>${first.subject?strong(esc(first.subject)):''}${common?small(esc(first.criterion)):''}</div>
      ${columns.map(batch=>`<div>${batch.map(r=>followupResult(r,!common)).join('')}</div>`).join('')}
    </article>`;
  }).join('');
}
function followupHistory(p){
  const batches=new Map();
  for(const r of p.followups||[]){
    const date=r.kind==='event'?(r.eventOn||r.madeOn):r.madeOn;
    const key=JSON.stringify([date,r.kind]);
    if(!batches.has(key))batches.set(key,{date,kind:r.kind,rows:[],pending:true});
    const batch=batches.get(key);
    batch.rows.push(r);
    if(r.status!=='early')batch.pending=false;
  }
  if(!batches.size)return '<p class="followup-info">还没有这款的历史判断。记录预测后，可在这里查看 3 天和 7 天的结果。</p>';
  return [...batches.values()].sort((a,b)=>a.pending-b.pending||b.date.localeCompare(a.date)).map(({date,kind,rows,pending})=>{
    const event=kind==='event';
    return `<div class="followup-date"><h2>${esc(date)}　${event?'动作前后对比':pending?'尚未到期':'当时的判断'}</h2>
      ${event?small('只看变化，不计入预测成绩。'):followupTotals(rows)}</div>${followupGroup(rows)}`;
  }).join('');
}
function followupComparison(records){
  const {periods}=followupSummary(records);
  return periods.map(s=>{
    const changes=records.filter(r=>r.horizon===s.horizon&&r.madeOn===s.madeOn&&
      (r.status==='hit'||r.status==='miss')&&r.baselineHit===false);
    const count=(label,n,total)=>total?`<span>${label}　${strong(n+' / '+total+' 项')}</span>`:'';
    return `<div class="followup-comparison">
      <b>${esc(s.horizon)} 天 · ${esc(s.madeOn)} 判断</b>
      ${count('上次说对',s.hits,s.scored)}${count('假设不变，说对',s.baselineHits,s.compared)}
      ${count('实际有变化时说对',changes.filter(r=>r.status==='hit').length,changes.length)}
      ${small(followupGaps(s))}
    </div>`;
  }).join('');
}
function missedCalls(p,horizon){
  const calls=p.followups||[], latest=followupSummary(calls).periods.find(t=>t.horizon===horizon);
  if(!latest?.scored)return latest?followupGaps(latest):'还没到复查日';
  const misses=calls.filter(r=>r.kind==='forecast'&&r.madeOn===latest.madeOn&&r.horizon===horizon&&r.status==='miss');
  const brief={price:'价格',rank:'小类排名',org:'自然分',ad:'广告分',boxGap:'购物车报价'};
  const text=misses.map(r=>[r.subject,brief[r.metric]||r.label].filter(Boolean).join(' ')).join('、');
  return (text?esc(text):'已复查的都说对了')+small(shortDate(latest.madeOn)+' 判断 · 说对 '+latest.hits+' / '+latest.scored);
}
function reviewIndex(list){
  const withChecks=list.filter(p=>p.followups?.some(r=>r.kind==='forecast'&&r.status!=='early'));
  if(!withChecks.length)return '';
  if(state.locked)return withChecks[0].reviewTakeaway?'<div class="followup-info"><b>这次学到什么　</b>'+esc(withChecks[0].reviewTakeaway)+'</div>':'';
  const learn=withChecks.some(p=>p.reviewTakeaway);
  return table(['商品','3 天看错了什么','7 天看错了什么',...(learn?['下次怎么做']:[]),''],withChecks.map(p=>
    '<tr>'+td(identity(p))+td(missedCalls(p,3))+td(missedCalls(p,7))+(learn?td(val(p.reviewTakeaway)):'')+td(moduleButton('followup','看这款',p.asin))+'</tr>'
  ),'followup-index');
}
function reviewDates(rows){
  const {periods}=followupSummary(rows), week=periods.find(p=>p.horizon===7)||periods[0];
  if(!week)return '';
  const batch=rows.filter(r=>r.horizon===week.horizon&&r.madeOn===week.madeOn);
  const dates=new Set(batch.filter(r=>['org','ad'].includes(r.metric)).map(r=>r.priorDays?.at(-1)).filter(Boolean));
  if(dates.size!==1)return '';
  const date=[...dates][0];
  return date<week.madeOn?small(shortDate(week.madeOn)+' 做判断时，流量分只用到 '+shortDate(date)+'。复盘与总览的对比日期不同。'):'';
}
function followupModule(list){
  const ds=getDataset();
  const blind=ds.reviewMode==='blind'?tag('历史模拟','warn')+' 先用当时能看到的资料做判断，再核对后来发生的事。':'';
  const caption=[esc(state.locked),ds.reviewAsOf?'复盘截至 '+esc(ds.reviewAsOf):''].filter(Boolean).join(' · ');
  const forecasts=list.flatMap(p=>(p.followups||[]).filter(r=>r.kind==='forecast'));
  const note=forecasts.length?'3 天和 7 天各看最近到期的一轮，只计能核对的项目。「假设不变」指各指标维持原水平，购物车沿用前期状态。':'';
  const lead=ds.reviewMode==='blind'&&forecasts.length?reviewDates(forecasts):'';
  const lost=forecasts.filter(r=>r.status==='miss'&&r.baselineHit===false);
  const focus=lost.length&&ds.reviewMode==='blind'?section('实际有变化，哪些没料到',lost.length+' 项 · 按商品和时间逐条复盘',
    table(['商品','项目','预计 → 实际','实际记录','为什么看错','下次怎么做'],lost.map(r=>{
      const p=list.find(p=>p.asin===r.asin);
      return '<tr>'+td(esc(p?.brand)+small(esc(p?.size))+small(esc(r.asin)))+td(esc(r.label)+small(r.horizon+' 天 · '+shortDate(r.startOn)+'–'+shortDate(r.dueOn)))+
      td(esc(r.expected)+' → '+strong(esc(r.actual)))+td(esc(r.evidence))+td(esc(r.why||r.reason),'detail')+td(esc(r.next||r.risk),'detail')+'</tr>';
    }),'changes-missed')):'';
  const intro=`<section class="panel"><div class="heading"><h2>历史判断</h2>${small(caption)}</div>
    ${blind||note?`<div class="followup-info">${blind}${lead}${followupComparison(forecasts)}${small(note)}</div>`:''}${reviewIndex(list)}</section>`;
  return intro+focus+list.map(p=>`<section class="panel followup-product">
      ${state.locked?'':`<div class="heading">${identity(p)}${moduleButton('followup','只看这款',p.asin)}</div>`}
      ${followupHistory(p)}</section>`).join('');
}

function plot(items, value, invert, label, format, color, mini=false, asHour=false){
  const series=items.map(value),valid=series.filter(number);
  if(!valid.length)return '';
  const w=mini?108:900,h=mini?32:165,px=mini?5:56,py=mini?5:22;
  const lo=Math.min(...valid),hi=Math.max(...valid),spread=hi-lo;
  const times=items.map(d=>asHour?d.sampleEpoch:Date.parse(d.date+'T00:00:00Z'));
  const span=times.at(-1)-times[0],timed=times.every(number)&&span>0;
  const x=i=>px+(w-2*px)*(items.length===1?.5:timed?(times[i]-times[0])/span:i/(items.length-1));
  function y(v){const t=spread?(v-lo)/spread:.5;return py+(h-2*py)*(invert?t:1-t)}
  const stamp=d=>esc(d.label||d.date);
  let prev=null,paths='',dots='';
  series.forEach((v,i)=>{
    if(!number(v)){prev=null;return;}
    const cx=x(i).toFixed(1),cy=y(v).toFixed(1);
    if(prev!==null){
      const broken=!asHour&&times[i]-times[prev]>86400000;
      if(!broken)paths+=`<path fill="none" stroke="${color}" stroke-width="${mini?1.6:2.2}" d="M${x(prev).toFixed(1)},${y(series[prev]).toFixed(1)} L${cx},${cy}"/>`;
    }
    prev=i;
    if(!mini||i===series.length-1||valid.length===1){
      const pt=items[i],fill=asHour?pt.hasBB===true?'var(--teal)':pt.hasBB===false?'var(--red)':'var(--muted)':color;
      const extra=asHour?' · '+val(pt.source)+' · 购物车 '+(pt.hasBB===false?'未显示':price(pt.buybox)):'';
      dots+=`<circle cx="${cx}" cy="${cy}" r="${mini?2.8:4}" fill="${fill}"><title>${stamp(pt)} · ${format(v)}${extra}</title></circle>`;
    }
  });
  let axis='';
  if(!mini){
    axis=[...new Set([hi,lo])].map(v=>`<line x1="${px}" x2="${w-px}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)" stroke-dasharray="3 4"/>
      <text x="${px-6}" y="${y(v)+4}" text-anchor="end">${format(v)}</text>`).join('');
    const ts=[0];let last=0;
    for(let i=1;i<items.length-1;i++)if(x(i)-x(last)>175&&x(items.length-1)-x(i)>180){ts.push(i);last=i}
    if(items.length>1)ts.push(items.length-1);
    axis+=ts.map(i=>`<text x="${x(i)}" y="${h-3}" text-anchor="${i===0?'start':i===items.length-1?'end':'middle'}">${stamp(items[i])}</text>`).join('');
  }
  return `<svg class="${mini?'spark':'plot'}" role="img" aria-label="${esc(label)}" viewBox="0 0 ${w} ${h}">${axis}${paths}${dots}</svg>`;
}
const trendDays=p=>(p.daily||[]).filter(d=>d.date>=shift(reportDay(),-13)&&d.date<=reportDay());
const spark=(items,invert,field='rank')=>plot(items,d=>d[field],invert,invert?'小类排名':'广告流量分',num,invert?'var(--teal)':'var(--blue)',true);
const offerPrice=d=>d.hasBuyBox===false?d.price:(d.buybox??d.price);
function trends(p){
  const rows=trendDays(p);if(rows.length<2)return '';
  const draw=(name,fn,rev,fmt,shade)=>{
    const svg=plot(rows,fn,rev,name,fmt,shade);
    return svg?`<div><b>${name}</b>${svg}</div>`:'';
  };
  return section('报价和小类排名',days(rows.map(d=>d.date))+' · 报价优先取购物车价，未显示时参考新品报价。排名越靠上越好。',
   `<div class="charts">${draw('报价',offerPrice,false,price,'var(--blue)')}${draw('小类排名',d=>d.rank,true,hash,'var(--teal)')}</div>`);
}
function hourlyCard(p){
  const points=p.hourlyBuyBox||[];if(!points.length)return '';
  const body=points.map((o,i)=>{
    const prev=points[i-1];
    const changed=prev&&(o.hasBB!==prev.hasBB||o.price!==prev.price||o.buybox!==prev.buybox);
    const status=o.hasBB===false?tag(o.highPrice===true?'无车 · High price':'无主购物车','bad'):o.hasBB===true?tag('有购物车','ok'):tag('未确认');
    const note=prev?.seller&&o.seller&&prev.seller!==o.seller?'卖家变化':prev?.source&&o.source&&prev.source!==o.source?'来源变化':'';
    return `<tr class="${changed?'event':''}">${td(val(o.label)+small(o.capturedAt&&o.capturedAt!==o.label?esc(o.capturedAt):''),'nowrap')}${td(val(o.source))}${td(priceWithMovement(o.price,prev?.price,note))}${td(priceWithMovement(o.buybox,prev?.buybox,note))}
      ${td(status)}${td(num(o.sellers))}${td(hash(o.rank))}${td(num(o.reviews))}${td(val(o.note)+small(esc(o.seller||'')),'detail')}</tr>`;
  });
  const chart=plot(points,t=>t.price??t.buybox,false,'分时报价',price,'var(--blue)',false,true);
  const note=points.length>1?'箭头比较相邻采集的同一栏。绿色有购物车，红色无主购物车。两次采集之间的动作顺序可能无法确定。':'仅一次采集，无法判断先后。';
  return section(esc(p.brand)+'　'+esc(p.asin)+' · 分时购物车',points.length+' 个记录 · '+val(p.buyBoxTimeZone||getDataset().buyBoxTimeZone||getDataset().displayTimeZone||'时间见记录')+' · '+note,
    `<div class="evidence"><div>${strong('发生了什么')}${esc(p.priceSummary||p.effectSummary||p.shortAction||'')}</div>
      <div>${strong('反向验证')}${esc(p.counterEvidence)}</div><div>${strong('下一步')}${esc(p.nextStep||p.actionReason)}</div></div>`+
    (chart?`<div class="hour-chart">${chart}</div>`:'')+
    table(['采集时间','来源','新品报价','购物车价','购买状态','卖家数','小类排名','评分数','具体记录'],body,'hourly'));
}
function descriptions(...fields) {
  return [...new Set(fields.filter(v=>v!=null&&String(v).trim()))].map(x=>small(esc(x))).join('');
}
function offerDetails(p) {
  const other=[p.otherOfferSeller,p.otherOfferFulfilledBy,p.otherOfferFba===true?'FBA':'',
    p.otherOfferPrice!=null?price(p.otherOfferPrice):'',p.otherOfferCheckedAt].filter(Boolean).map(esc);
  const status=p.highPrice===true&&p.hasBuyBox!==false?small('页面提示 High price'):'';
  return priceState(p)+status+(other.length?small('其他报价 · '+other.join(' · ')):'')+
    descriptions(p.highPriceNote,p.availabilityNote,p.otherOfferNote);
}
function termsOf(p) {
  return descriptions(p.promotionCondition,p.dealNote,p.promoNote,p.couponNote,
    p.couponNow!=null&&p.couponNow!==false&&p.couponNow!==true?'优惠券 '+p.couponNow:null,p.otherPriceRecord);
}
function priceModule(list){
  const day=reportDay(),dates=[3,2,1,0].map(n=>shift(day,-n));
  const rows=list.map(p=>{
    const map=new Map(p.daily.map(d=>[d.date,d]));
    const numbers=dates.map(d=>{
      const dayData=map.get(d),prev=map.get(shift(d,-1));
      const quote=d===day?currentQuote(p):dailyQuote(dayData);
      const gap=quoteChange(dailyQuote(prev),quote);
      const kind=quote.type==='购物车价'||gap.note||quote.amount==null?'':quote.type;
      return td(price(quote.amount)+movementBadge(gap)+small(kind)+
        small(dayData?.prime!=null?'会员 '+priceWithMovement(dayData.prime,prev?.prime):''),'day-quote');
    }).join('');
    return `<tr>${td(identity(p))}${td(offerDetails(p),'detail')}${td(currentAmount(p)+small(p.primeNow!=null?'会员 '+price(p.primeNow):'')+
      small(p.conditionalPrice!=null?'符合条件 '+price(p.conditionalPrice):''))}${numbers}
      ${td(esc(p.priceSummary||p.effectSummary||'')+termsOf(p),'detail')}
      ${td(val(p.counterEvidence),'detail')}</tr>`;
  });
  let html=section('价格、优惠及购物车',esc(day)+' · ↑ 高于前日，↓ 低于前日。优先看购物车价。转为其他报价时，价差不能证明原卖家调价。',
    table(['商品','当前状态','当前报价'+small('较前一天'),...dates.map(shortDate),'近期动作与效果','反向验证'],rows));
  if(list.length===1) html+=hourlyCard(list[0])+trends(list[0]);
  else html+=list.map(hourlyCard).join('');
  return html;
}
function adModule(list){
  const hourly=list.filter(p=>p.hourlyAdCompare);
  const show=(n,h)=>number(n)?num(n)+(number(h)?' / '+num(h):' 次'):'—';
  const rows=hourly.map(p=>{
    const h=p.hourlyAdCompare;
    const observation=(date,count,median,top)=>strong(shortDate(date))+'　'+show(count,h.sampleHours)+
        small([number(median)?'有位中位 '+hash(median):'',number(top)?'前五 '+num(top)+' 次':''].filter(Boolean).join(' · '));
    return `<tr>${td(identity(p))}${td(strong(val(h.keyword))+small(esc(h.timeZone||'')),'term')}
      ${td(num(h.prev7Avg))}${td(num(h.prev3Avg))}
      ${td(observation(h.previousDate,h.previousCount,h.previousMedianSP,h.previousTop5))}
      ${td(observation(h.currentDate,h.currentCount,h.currentMedianSP,h.currentTop5))}${td(val(h.note),'detail')}</tr>`;
  });
  const details=section('商品推广出现次数','同一关键词、相同时段对比。分母为每天采样数。'+esc(getDataset().hourlyCompareWindow||''),
    table(['商品','关键词 / 时区','前 7 天日均','前 3 天日均','前一天','最近一天','曝光变化'],rows));
  const daily=list.map(p=>{
    const series=p.daily.filter(d=>scoreDay(p)&&d.date<=scoreDay(p)).slice(-14);
    return `<tr>${td(identity(p))}${td(val(scoreDay(p)))}${td(pair(p.ad3d),'nowrap')}${td(change(p.ad3d))}
      ${td(pair(p.ad7d),'nowrap')}${td(change(p.ad7d))}${td(spark(series,false,'ad'))}${td(val(p.effectSummary),'detail')}</tr>`;
  });
  const dates=[...new Set(list.map(scoreDay))];
  return (hourly.length?details:'')+
    section('广告流量分 · 西柚洞察','流量分衡量广告曝光，无法反推花费、预算或投放开关。'+(dates.length===1?basis(dates[0]):'按每款的完整日计算。'),
      table(['商品','得分截至','前后 3 天','3 天变化','前后 7 天','7 天变化','走势','运营判断'],daily));
}
function rankModule(list){
  const dates=n=>n+' 天中位排名'+small(rangeLabel(reportDay(),n));
  const recent=p=>recentRanks(p,reportDay()).map((d,i)=>
    `<span${i===6?' class="last-day"':''}>${small(shortDate(d.date))}${number(d.rank)?num(d.rank):'—'}</span>`).join('');
  const rows=list.map(p=>`<tr>${td(identity(p))}${td(strong(hash(p.latestRank))+small(val(p.liveCheckedAt||reportDay())))}
    ${td(delta(p.rank3d),'nowrap')}${td(delta(p.rank7d),'nowrap')}${td('<div class="rank-days">'+recent(p)+'</div>')}
    ${td(val(scoreDay(p)))}${td(pair(p.org3d)+small(change(p.org3d)),'nowrap')}${td(pair(p.org7d)+small(change(p.org7d)),'nowrap')}${td(val(p.salesTier))}</tr>`);
  return section('小类排名与自然流量','最新排名取采集当时的名次。每段按名次从小到大排序，3 天取第 2 个，7 天取第 4 个。箭头从前期指向近期，名次越小越好。',
    table(['商品','最新小类排名'+small('单次读数'),dates(3),dates(7),'近 7 天每日排名'+small('最右边是最新一次'),'自然分截至','3 天自然分','7 天自然分','近 30 天销量档'],rows))+
    (list.length===1?trends(list[0]):'');
}
function keywordModule(list){
  const rows=[];
  const hourly=list.some(p=>p.keywords.some(k=>k.hourlyDate||k.hourlySampleCount!=null));
  list.forEach(p=>{
    const terms=p.keywords;
    if(!terms.length)rows.push(`<tr>${td(identity(p))}<td colspan="${hourly?9:8}">没有可用的关键词记录</td></tr>`);
    terms.forEach((k,i)=>{
      const observations=k.hourlySampleCount>0?
        shortDate(k.hourlyDate)+'　自然 '+hash(k.hourlyOrMedian)+small('SP '+num(k.hourlySpCount)+' / '+num(k.hourlySampleCount)+' 次'):'未提供小时记录';
      const latest=(prefix,when)=>strong(termPosition(k,prefix))+small(val(when));
      rows.push(`<tr class="${i===0?'start':''}">${td(i===0?identity(p):'')}${td(strong(esc(k.keyword))+small(val(scoreDay(p))),'term')}
        ${td(pair([k.prev7Org,k.curr7Org]),'nowrap')}${td(pair([k.prev7Ad,k.curr7Ad]),'nowrap')}${td(num(k.total7))}
        ${td(termChange(k,'Or'),'nowrap')}${td(termChange(k,'Sp'),'nowrap')}
        ${td(latest('latestOr',k.orUpdated))}${td(latest('latestSp',k.spUpdated))}${hourly?td(observations):''}</tr>`);
    });
  });
  return section('核心关键词','前 7 天 → 近 7 天。P2-3 指第 2 页第 3 位。未提供页码时只列总名次。自然位和商品推广位的采集时间各自标明。',
    table(['商品','搜索词 / 得分截至','自然分','广告分','近 7 天总分','自然位','SP 位','最新自然位 / 时间','最新 SP 位 / 时间',...(hourly?['同一时段小时样本']:[])],rows));
}
function inventoryModule(list){
  const rows=list.map(p=>`<tr>${td(identity(p))}${td(val(p.seller)+small(esc(p.fulfillment||'')))}${td(num(p.stockQty))}
    ${td(p.stockLimit==null?'未显示':num(p.stockLimit))}${td(stockState(p)+small(p.isLimitCapped&&String(p.stockNote||'').includes('受限购遮挡')?'':esc(p.stockNote||'')),'detail')}
    ${td(val(p.delivery))}${td(val(p.parentAsin)+small('变体 '+num(p.variantCount)))}
    ${td(val(p.selectedVariant)+small(esc(p.variantNote||'')),'detail')}${td(price(p.fbaFee))}</tr>`);
  return section('变体、库存和配送',esc(reportDay())+' · 只比较同一卖家、同一子款的新货。未显示件数不能当成断货，也不代表无限购。',
    table(['商品','卖家','插件库存','可选上限','库存说明','预计送达','父 ASIN','款式','FBA 费用'],rows));
}
function reviewsModule(list){
  return section('买家口碑与改进建议','评分数可能由多款共用。请区分商品质量问题与价格、广告和库存的变化。',
    table(['商品','星级 / 评分数','买家提到的问题','可采取的行动'],list.map(p=>`<tr>${td(identity(p))}
      ${td('★ '+num(p.star)+small(num(p.reviews)))}${td(p.painPoints.map(t=>'<div>'+esc(t)+'</div>').join('')||'暂无可归属的买家反馈','detail')}
      ${td(val(p.painSummary)+small(esc(p.painSource||'')),'detail')}</tr>`)));
}
function dailyModule(list){
  const rows=[];
  list.forEach(p=>{
    if(!p.daily.length) rows.push(`<tr>${td(identity(p))}<td colspan="11">没有逐日记录</td></tr>`);
    p.daily.slice().reverse().forEach((d,i,days)=>{
      const first=i===0;
      const prev=days[i+1]?.date===shift(d.date,-1)?days[i+1]:null;
      const changed=quoteChange(dailyQuote(prev),dailyQuote(d));
      const line=d.buybox!=null?priceWithMovement(d.buybox,prev?.buybox):d.hasBuyBox===false?'无主购物车':'—';
      rows.push(`<tr class="${first?'start ':''}${d.date===reportDay()?'current':''}">
        ${td(first?identity(p):'')}${td(esc(d.date),'nowrap')}${td(line+small(esc(changed.note)))}
        ${td(priceWithMovement(d.price,prev?.price))}${td(priceWithMovement(d.prime,prev?.prime))}${td(priceWithMovement(d.deal,prev?.deal))}${td(hash(d.rank))}${td(num(d.star))}${td(num(d.reviews))}
        ${td(d.salesTier==null?'—':esc(d.salesTier)+(number(d.salesTier)?'+':''))}${td(number(d.org)?num(d.org):'')}${td(number(d.ad)?num(d.ad):'')}</tr>`);
    });
  });
  return section('逐日对照','最新一天在前，箭头对比前一天同一栏。高亮为 '+esc(reportDay())+'，未更新的自然分和广告分留空。',
    table(['商品','日期','购物车价','页面价','会员价','活动价','小类排名','星级','评分数','销量档','自然分','广告分'],rows,'daily'));
}


const views={overview,actions:list=>typeof actionReview==='function'?actionReview(list):'',followup:followupModule,price:priceModule,ads:adModule,rank:rankModule,keywords:keywordModule,inventory:inventoryModule,reviews:reviewsModule,daily:dailyModule};
function renderViewOnly(){
  byId('preview').hidden=true;
  const list=getFilteredProducts();
  byId('view').innerHTML=list.length?views[state.module](list):
    '<section class="empty"><b>没有符合条件的商品</b><button data-reset>恢复全部商品</button></section>';
  if(state.module!=='overview'){
    const box=byId('view').querySelector('.scroll');
    if(box) box.setAttribute('tabindex','0');
  }
}
function render(){nav();tools();renderViewOnly();}
function resetFilters(){Object.assign(state,{query:'',size:'',sort:'',action:''});}
let focusToken=0;
function switchModule(module,asin){
  if(!Object.hasOwn(views,module))return;
  if(asin&&!getProducts().some(p=>p.asin===asin))return;
  const old=state.locked || state.drawer;
  if(byId('drawer').open) closeDrawer();
  const token=++focusToken;
  state.module=module;
  state.locked=module==='overview'?null:(asin||state.locked);
  render();
  if(module==='overview'&&old){
    const node=byId('row-'+old);
    if(node)requestAnimationFrame(()=>{
      if(token!==focusToken)return;
      node.scrollIntoView({block:'nearest',inline:'nearest'});
      node.querySelector('.name')?.focus({preventScroll:true});
      node.classList.add('flash');
    });
  }else if(module==='followup'&&window.innerWidth<=700){
    byId('lockBarHost').scrollIntoView?.({block:'start',behavior:'instant'});
  }else window.scrollTo({top:0,behavior:'instant'});
}
let toastTimer;
function showToast(value){
  const el=byId('toast');
  el.textContent=value;el.classList.add('on');clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>el.classList.remove('on'),3000);
}
function openDrawer(asin){
  const p=getProducts().find(x=>x.asin===asin);if(!p)return;
  state.drawer=asin;
  const pane=byId('drawer');
  pane.innerHTML=`<div class="drawer-inner"><div class="row"><h2 id="drawerName">${esc(p.brand)} · ${esc(asin)}</h2><button data-close>关闭</button></div>
    <div class="row">${img(p)}<div>${val(p.title||p.selectedVariant)}${small(currentAmount(p)+' · '+hash(p.latestRank)+' · '+val(p.seller))}</div></div>
    <h3>运营建议</h3>${advice(p)}<h3>复查节点</h3><p>${val(p.nextStep)}</p><h3>反向验证</h3>
    <p class="counter">${esc(p.counterEvidence)}</p>
    <h3>只看这款的明细</h3><div class="actions">${MODULES.slice(1).map(([id,name])=>moduleButton(id,name,asin)).join('')}</div>
    <label for="memo">本机备注</label>
    <textarea id="memo" rows="4" placeholder="记录下一步与复查日期">${esc(getMemo(p))}</textarea>
    <div class="row"><small>按站点、商品组和 ASIN 区分，导出时一并带出。</small><button class="primary" data-save>保存备注</button></div></div>`;
  pane.showModal();
}
function closeDrawer(){
  const pane=byId('drawer');
  pane.close();pane.replaceChildren();state.drawer=null;byId('preview').hidden=true;
}
function handleSaveMemo(){
  const p=getProducts().find(x=>x.asin===state.drawer);if(!p)return;
  const text=byId('memo').value.trim(),k=keyOf(p);
  drafts.set(k,text);
  try{localStorage.setItem(k,text);showToast('已保存在本机');}
  catch {showToast('浏览器未允许本机保存，本次可随表导出');}
  closeDrawer();renderViewOnly();
}
function initWorkbench(){
  render();
  document.addEventListener('click',async event=>{
    const el=event.target.closest('button,td.drill-cell');if(!el)return;
    const d=el.dataset;
    if(el.id==='export'){
      el.disabled=true;
      try{await exportToXlsx();}
      catch(error){showToast('导出失败，'+error.message)}
      finally{el.disabled=false}
    }else if('dataset' in d){
      if(state.ds===+d.dataset)return;
      state.ds=+d.dataset;state.locked=null;resetFilters();switchModule('overview');
    }else if('all' in d){state.locked=null;render();}
    else if(d.module)switchModule(d.module,d.asin);
    else if('action' in d){state.action=d.action===state.action?'':d.action;tools();renderViewOnly();}
    else if('reset' in d){resetFilters();tools();renderViewOnly();}
    else if(d.edit)openDrawer(d.edit);
    else if('save' in d)handleSaveMemo();
    else if('close' in d)closeDrawer();
  });
  const drawer=byId('drawer');
  drawer.addEventListener('click',e=>{if(e.target===drawer)closeDrawer()});
  drawer.addEventListener('cancel',e=>{e.preventDefault();closeDrawer()});
  document.addEventListener('keydown',e=>{
    if(e.target.matches('.drill-cell')&&(e.key==='Enter'||e.key===' ')){e.preventDefault();e.target.click();}
  });
  byId('tools').addEventListener('input',e=>{
    if(e.target.id==='search'){state.query=e.target.value;renderViewOnly();}
  });
  byId('tools').addEventListener('change',e=>{
    if(e.target.id==='sort'){state.sort=e.target.value;renderViewOnly();}
    if(e.target.id==='sizes'){state.size=e.target.value;renderViewOnly();}
  });
  const pop=byId('preview');
  document.addEventListener('pointerover',e=>{
    if(!e.target.matches('.thumb')||e.pointerType!=='mouse'||drawer.open)return;
    pop.replaceChildren(e.target.cloneNode());pop.hidden=false;
  });
  document.addEventListener('pointermove',e=>{
    if(pop.hidden)return;
    pop.style.left=Math.max(4,Math.min(innerWidth-pop.offsetWidth-6,e.clientX+16))+'px';
    pop.style.top=Math.max(4,Math.min(innerHeight-pop.offsetHeight-6,e.clientY-42))+'px';
  });
  document.addEventListener('pointerout',e=>{if(e.target.matches('.thumb'))pop.hidden=true;});
  window.addEventListener('scroll',()=>pop.hidden=true,true);
}
