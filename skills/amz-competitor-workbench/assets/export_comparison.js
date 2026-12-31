// The comparison is a study across ASIN-specific dates. It always exports all products.
function comparisonWorkbook(datasets){
  const products=datasets.flatMap(ds=>ds.products);
  const sheets=[];
  function sheet(name,columns,frozen=2){
    const t={name,columns,frozen,rows:[],add(anchorRow,...values){
      if(values.length!==columns.length)throw Error('表头和内容未对齐');
      this.rows.push({anchorRow,values});
    }};
    sheets.push(t);
    return t;
  }
  const summary=sheet('新旧对比',[
    ['子 ASIN',18],['首图',14],['品牌',22],['规格',28],['判断日',16],['3 天实际变化中说对',28],['7 天实际变化中说对',28],
    ['误报次数',20],['全部判断说对',24],['复盘',55],['运营建议',72]
  ]);
  const checks=sheet('历史判断',[
    ['子 ASIN',18],['品牌',20],['判断日',16],['指标',22],['天数',9],['当时用哪些日期',28],['后来用哪些日期',28],
    ['旧版预期',14],['新版预期',14],['实际',14],['结果',18],['实际有变化',18],['实际记录',44],
    ['旧版依据',42],['新版依据',42],['复盘',52],['下次怎么做',50],['判断标准',44],['旧版反例',43],['新版反例',43]
  ]);
  const totals=sheet('判断成绩',[
    ['周期',14],['实际变化',14],['旧版说对变化',18],['新版说对变化',18],['实际未变',14],['旧版误报',16],['新版误报',16],
    ['全部判断',14],['旧版全部说对',18],['新版全部说对',18]
  ],1);
  const sources=sheet('资料日期',[['子 ASIN',18],['资料',35],['来源',56],['覆盖至',32]],1);
  const marks=rows=>{
    const moved=rows.filter(r=>r.baselineHit===false),same=rows.filter(r=>r.baselineHit===true);
    const score=(subset,old)=>subset.filter(r=>(old?r.earlier:r).status==='hit').length;
    const value=(subset,old)=>score(subset,old)+' / '+subset.length;
    const versus=subset=>subset.length?value(subset,true)+' → '+value(subset,false):'无此项';
    const fp=old=>same.length-score(same,old);
    return {change:versus(moved),overall:versus(rows),falseRows:fp(true)+' → '+fp(false),
      stats:[moved.length,score(moved,true),score(moved,false),same.length,fp(true),fp(false),rows.length,score(rows,true),score(rows,false)]};
  };
  const range=days=>days.length===1?days[0]:days[0]+' 至 '+days.at(-1);
  const all=[];
  for(const ds of datasets)for(const p of ds.products){
    const rows=p.followups;
    all.push(...rows);
    const s=marks(rows),horizon=n=>marks(rows.filter(r=>r.horizon===n)).change;
    summary.add(false,p.asin,null,p.brand,p.size,range([...new Set(rows.map(r=>r.madeOn))].sort()),horizon(3),horizon(7),s.falseRows,s.overall,p.reviewTakeaway,
      getAdviceBullets(p).map((t,i)=>(i+1)+'. '+t).join('\n'));
    for(const r of rows){
      const old=r.earlier;
      const outcome=r.status===old.status?(r.status==='hit'?'两版都对':'两版都错'):(r.status==='hit'?'新版改对':'新版改错');
      const arrow=r.metric==='price'?(r.post>r.pre?'↑ ':r.post<r.pre?'↓ ':'→ '):'';
      checks.add(false,p.asin,p.brand,r.madeOn,r.label,r.horizon,range(r.priorDays),range(r.actualDays),old.expected,r.expected,r.actual,outcome,
        r.baselineHit?'否':'是',arrow+r.evidence,old.reason,r.reason,r.why,r.next,r.criterion,old.risk,r.risk);
    }
    for(const f of ds.freshness)sources.add(false,p.asin,f.label,f.source,f.time);
  }
  for(const n of [3,7,null])totals.add(!n,n?n+' 天':'共计',...marks(n?all.filter(r=>r.horizon===n):all).stats);
  sources.add(false,'说明','旧版 → 新版','同一款、同一天、同样的资料和判断标准。3 天和 7 天有重叠。','只用于历史盲测');
  return {products,sheets,summary,sources,sheet,title:'历史判断 · 新旧方法对比'};
}
async function exportComparison(){
  const report=comparisonWorkbook(RAW_DATA.datasets);
  const pictures=await xlsxPictures(report);
  const {blob}=xlsxPackage(report,pictures);
  const url=URL.createObjectURL(blob),a=document.createElement('a');
  a.href=url;
  a.download='历史判断_'+days(report.products.flatMap(p=>p.followups.map(r=>r.madeOn)))+'.xlsx';
  document.body.appendChild(a);
  try{a.click();showToast('已导出 '+report.products.length+' 款的完整对比和复盘。')}
  finally{a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000)}
}
