// Share calendar and quotation logic between the workbook and the offline page.
function calendarOffset(date, offset) {
  return new Date(Date.parse(date+'T00:00:00Z') + offset*86400000).toISOString().slice(0,10);
}
function dailyQuote(d) {
  if (!d) return {};
  const has = d.hasBuyBox ?? d.hasBB;
  if (has !== false && Number.isFinite(d.buybox)) return {amount:d.buybox, type:'购物车价', seller:d.seller};
  const other = has === false || (d.buybox === null && d.fba > 0 && d.sellers > 0);
  return {amount:d.price, type:other ? '其他报价':'页面价', seller:d.seller};
}
function currentQuote(p) {
  return dailyQuote({hasBuyBox:p.hasBuyBox, buybox:p.buyboxNow, seller:p.hasBuyBox===false?p.otherOfferSeller:p.seller,
    price:p.effectivePrice});
}
function priceDifference(before, current) {
  if (!Number.isFinite(before) || !Number.isFinite(current)) return null;
  return (Math.round(current*100) - Math.round(before*100)) / 100;
}
function quoteChange(before, current) {
  const value = priceDifference(before.amount, current.amount);
  if (value == null) return {value:null, note:''};
  let note = '';
  if (before.type !== current.type) {
    note = current.type==='其他报价' ? '转为其他报价' :
      (current.type==='购物车价' && before.type==='其他报价') ? '购物车恢复' : '报价类型变化';
  }
  if (before.seller && current.seller && before.seller !== current.seller)
    note = note ? note+' · 卖家变化' : '卖家变化';
  return {value,note};
}
function searchPosition(term, prefix) {
  const page=term?.[prefix+'Page'], pos=term?.[prefix+'Position'];
  return [page,pos].every(n=>Number.isSafeInteger(n)&&n>0) ? 'P'+page+'-'+pos : null;
}
function latestPriceChange(p, today) {
  const yesterday = calendarOffset(today,-1);
  return quoteChange(dailyQuote(p.daily?.find(d=>d.date===yesterday)),currentQuote(p));
}
function recentRanks(p, day) {
  const map = new Map((p.daily||[]).map(d=>[d.date,d.rank]));
  if (Number.isFinite(p.latestRank)) map.set(day,p.latestRank);
  return Array.from({length:7},(_,i)=>{
    const date = calendarOffset(day,i-6);
    return {date,rank:map.get(date)};
  });
}
// Shared by the page and workbook. A new forecast must not hide completed checks.
function followupSummary(rows) {
  const latest = new Map();
  let nextDue = null, events = 0;
  for (const r of rows || []) {
    if (r.kind === 'event') events++;
    if (r.kind !== 'forecast') continue;
    if (r.status === 'early') {
      if (!nextDue || r.dueOn < nextDue) nextDue = r.dueOn;
      continue;
    }
    let period = latest.get(r.horizon);
    if (!period || period.madeOn < r.madeOn) {
      period = {horizon: r.horizon, madeOn: r.madeOn, hits: 0, scored: 0,
        baselineHits: 0, compared: 0, missing: 0, changed: 0};
      latest.set(r.horizon, period);
    }
    if (period.madeOn !== r.madeOn) continue;
    if (r.status === 'missing') period.missing++;
    if (r.status === 'changed') period.changed++;
    if (r.status !== 'hit' && r.status !== 'miss') continue;
    period.scored++;
    if (r.status === 'hit') period.hits++;
    if (typeof r.baselineHit === 'boolean') {
      period.compared++;
      if (r.baselineHit) period.baselineHits++;
    }
  }
  const periods = [...latest.values()].sort((a, b) => a.horizon - b.horizon);
  return {periods, nextDue, events};
}

// One row per product in the overview. All other tabs use that same selected group.
function xlsxTables(ds) {
  const isAnchor = p => ds.anchorAsin ? ds.anchorAsin === p.asin : p.isAnchor === true || p.actionCode === 'anchor';
  // Capture the selected dataset and local notes before the first image decode.
  const products = [...(ds.products ?? getProducts())].sort((a, b) => Number(isAnchor(b)) - Number(isAnchor(a)));
  const hasFollowups = products.some(p => p.followups?.length);
  const reviewMode = ds.reviewMode === 'blind' ? '历史模拟' : ds.reviewMode === 'live' ? '实际跟踪' : null;
  const reviewDate = r => (r.kind === 'event' && r.eventOn) || r.madeOn || '';
  const title = `亚马逊竞品作战台 · ${ds.name} · ${ds.asOfDate}`;
  const scope = `当前商品组全部 ${products.length} 款，包含本机备注。页面筛选、搜索和单款锁定不影响导出范围。`;
  const currency = ds.currency || 'USD';
  const sheets = [];
  const anchor = products.find(isAnchor);
  const norm = word => String(word || '').trim().replace(/\s+/g, ' ').toLowerCase();
  const anchorTerms = new Map((anchor?.keywords || []).map(k => [norm(k.keyword), k]));
  const common = [['ASIN', 16], ['品牌', 19]];
  const money = label => [`${label}(${currency})`, 16, 'money'];
  const amountChange = ({value,note},showFlat=true) => {
    if (!Number.isFinite(value)) return null;
    const arrow = value > 0 ? '↑ ' : value < 0 ? '↓ ' : '';
    const money = arrow ? arrow+Math.abs(value).toFixed(2) : showFlat ? '→ 持平' : '';
    return [money,note].filter(Boolean).join(' · ') || null;
  };
  const dayChange = (now, prev) => amountChange(quoteChange(dailyQuote(prev),dailyQuote(now)),false);
  const fieldChanges = (now,prev,fields) => {
    if (!prev) return null;
    const notes = [];
    for (const [key,label] of Object.entries(fields)) {
      const change = amountChange({value:priceDifference(prev[key],now[key])},false);
      if (change) notes.push(label+' '+change);
    }
    if (!notes.length) return null;
    if (prev.seller && now.seller && prev.seller!==now.seller) notes.push('卖家变化');
    if (prev.source && now.source && prev.source!==now.source) notes.push('来源变化');
    return notes.join('\n');
  };
  const join = (...values) => [...new Set(values.filter(v => v != null && v !== ''))].join('\n');
  const box = v => v === true ? '有主购物车' : v === false ? '无主购物车' : null;
  const high = p => p.highPrice === true || p.hasHighPrice === true ? '有提示'
    : p.highPrice === false || p.hasHighPrice === false ? '未见提示' : null;
  const numberOrText = v => typeof v === 'string' && /^\d+(\.\d+)?$/.test(v.trim()) ? Number(v) : v;
  function when(k, side) {
    const timestamp = k?.[side + 'Updated'];
    return /\d/.test(timestamp || '') ? timestamp : k?.[side + 'CapturedAt'] || null;
  }
  function windows(day) {
    const date = daysAgo => calendarOffset(day,-daysAgo);
    return [3, 7].map(n => `${n} 天 ${date(n*2-1)} 至 ${date(n)} 对 ${date(n-1)} 至 ${day}`).join('\n');
  }
  function stock(p) {
    if (p.stockQty == null) return p.stockNote || '未读到库存';
    if (p.isLimitCapped === true || p.stockLimit === p.stockQty) {
      return `受限购遮挡，真实余量≥${p.stockQty} 件。`;
    }
    return p.stockNote;
  }
  function change(pair, score = false) {
    const [before, after] = pair || [];
    if (!Number.isFinite(before) || !Number.isFinite(after)) return null;
    const path = `${before}→${after}`;
    if (!score || before === 0) return path;
    const pct = pair[2] ?? (after - before) / before * 100;
    return `${path}（${pct > 0 ? '+' : ''}${pct.toFixed(1)}%）`;
  }
  function reviewBrief(rows) {
    if (!rows?.length) return null;
    const {periods, nextDue, events} = followupSummary(rows);
    const lines = periods.map(p => {
      const results = [];
      if (p.scored) {
        results.push(`说对 ${p.hits} / ${p.scored} 项`);
        results.push(p.compared ? `假设不变，说对 ${p.baselineHits} / ${p.compared} 项` : '暂无对照结果');
        const changed=rows.filter(r=>r.kind==='forecast'&&r.madeOn===p.madeOn&&r.horizon===p.horizon&&r.baselineHit===false&&['hit','miss'].includes(r.status));
        if(changed.length)results.push(`实际有变化时说对 ${changed.filter(r=>r.status==='hit').length} / ${changed.length} 项`);
      }
      if (p.missing) results.push(`${p.missing} 项缺记录`);
      if (p.changed) results.push(`${p.changed} 项无法比较`);
      return `${p.horizon} 天（${p.madeOn} 判断）${results.join('，')}`;
    });
    const alerts=[...new Set(rows.map(r=>r.alert).filter(Boolean))];
    if(alerts.length)lines.push(...alerts);
    if (nextDue) lines.push((periods.length ? '下次复查 ' : '还没到期，最早复查 ') + nextDue);
    if (events) lines.push(`动作前后对比 ${events} 项，不计分`);
    return join(reviewMode, ...lines);
  }

  // Column definitions carry both field labels and widths. Reject a shifted row
  // immediately, so adding a field can never move values under the wrong labels.
  function sheet(name, columns, frozen = 2) {
    const rows = [];
    const result = {name, columns, rows, frozen, add(anchorRow, ...values) {
      if (values.length !== columns.length) throw new Error(`${name} 的字段与表头不匹配`);
      rows.push({anchorRow, values});
    }};
    sheets.push(result);
    return result;
  }
  const summary = sheet('总览雷达', [
    common[0], ['首图', 13], common[1], ['作战标签', 15], ['尺寸/规格', 22],
    money('单件比价'), ['报价较前日('+currency+')', 28], ['购物车状态', 15], ['High Price 提示', 17], ['库存读数', 12], ['限购上限', 12],
    ['库存说明', 29], ['预计送达', 16], ['最新小类排名', 17], ['最新排名时间', 28], ['3天中位排名', 19], ['7天中位排名', 19], ['近7天每日排名', 28],
    ['流量分截至', 16], ['3天自然分变化', 25], ['7天自然分变化', 25], ['3天广告分变化', 25], ['7天广告分变化', 25],
    ['评分', 10], ['评分数', 11], money('FBA费用'), ['30天销量档', 14], ['核心词Top1', 31],
    ['商品链接', 37], ['动作与效果', 44], ...(hasFollowups ? [['历史判断', 56]] : []),
    ['下次复查', 40], ['反向验证', 46], ['运营备注', 34], ['运营建议', 76]
  ], 3);
  const checks = hasFollowups && sheet('历史判断', [
    ...common, ['复盘方式', 14], ['记录类型', 19], ['判断日', 15], ['复查周期', 12], ['指标', 20],
    ['关键词', 28], ['预期', 18], ['实际', 18], ['判断结果', 24], ['实际情况或未比较原因', 46],
    ['为什么对或错', 44], ['下一步', 42], ['当时的理由', 44], ['当时的反例', 42], ['判断标准', 40],
    ['假设不变时的预期', 18], ['假设不变时的结果', 18], ['动作发生日', 15], ['应复查日', 15], ['实际复查日', 15], ['复盘截至', 15]
  ]);
  const actionSheet=products.some(p=>p.actionReviews?.length)&&sheet('竞品动作与效果',[
    ...common,['动作日期',17],['前台变化',35],['本品 ASIN',18],['周期',10],['指标',15],['预计',10],['实际',10],
    ['前期',12],['后期',12],['结果',26],['当时依据',45],['其他可能',42],['复盘',46],['运营建议',65]
  ]);
  const terms = sheet('核心关键词', [
    ...common, ['核心关键词', 36], ['自然页内位置', 16], ['最新自然位', 14], ['自然位采集时间', 27], ['SP页内位置', 16], ['最新SP位', 14], ['SP位采集时间', 27],
    ['前7天自然分', 14], ['近7天自然分', 14], ['前7天广告分', 14], ['近7天广告分', 14], ['近7天合计', 14],
    ['前7天自然位', 14], ['近7天自然位', 14], ['前7天SP位', 14], ['近7天SP位', 14], ['流量分截至', 16],
    ['小时采样日', 16], ['采样次数', 12], ['自然有位次数', 15], ['自然位中位数', 16], ['SP有位次数', 15], ['SP位中位数', 16],
    ['本品同词自然位', 17], ['本品自然位采集时间', 27], ['本品同词SP位', 16], ['本品SP位采集时间', 27],
    ['前7天自然页内位置', 21], ['近7天自然页内位置', 21], ['前7天SP页内位置', 20], ['近7天SP页内位置', 20],
    ['本品同词自然页内位置', 23], ['本品同词SP页内位置', 22]
  ], 3);
  const daily = sheet('逐日明细', [
    ...common, ['日期', 16], money('页面价'), money('购物车价'), ['报价较前日('+currency+')', 30], money('会员价'), money('划线价'),
    ['促销', 27], ['小类排名', 13], ['大类排名', 13], ['星级', 10], ['评分数', 12], ['销量档', 12],
    ['自然分(西柚)', 15], ['广告分(西柚)', 15], ['购物车状态', 16], ['High Price 提示', 17],
    ['库存读数', 12], ['限购上限', 12], ['库存说明', 29], ['预计送达', 16], ['卖家', 20], ['Coupon', 15]
  ]);
  const hourly = sheet('购物车分时复盘', [
    ...common, ['来源', 21], ['采集时间', 26], ['时区', 24], money('新品报价'), money('购物车价'), money('会员价'),
    ['较上次采集('+currency+')', 27], ['购物车状态', 16], ['High Price 提示', 17], ['卖家数', 12], ['小类排名', 13], ['评分数', 12], ['说明', 51]
  ]);
  const promotion = sheet('价格与促销', [
    ...common, ['实时核对时间', 26], money('页面报价'), money('购物车价'), money('会员价'), money('单件比价'),
    ['报价较前日('+currency+')', 28], ['近4天报价与变化('+currency+')', 42], ['购物车状态', 16], ['High Price 提示', 17], ['高价提示说明', 36], ['Coupon', 15], ['Coupon 说明', 34],
    ['品牌优惠(%)', 15], money('符合条件价'), ['优惠条件', 46], ['价格变化', 48],
    ['卖家', 20], ['配送方式', 14], money('其他报价'), ['其他报价卖家', 22], ['其他报价配送方', 22],
    ['其他报价核对时间', 26], ['其他价格记录', 41], money('FBA费用'), ['费用来源', 26], money('西柚FBA费用')
  ]);
  const ads = sheet('小时广告对比', [
    ...common, ['对比词', 36], ['时区', 25], ['对比时段', 32], ['每日样本数', 14],
    ['前次日期', 16], ['本次日期', 16], ['前次SP有位次数', 18], ['本次SP有位次数', 18],
    ['前次SP前五次数', 18], ['本次SP前五次数', 18], ['前次SP位中位数', 18], ['本次SP位中位数', 18],
    ['前次自然位中位数', 19], ['本次自然位中位数', 19], ['前3日平均次数', 16], ['前7日平均次数', 16], ['曝光变化说明', 52]
  ]);
  const reviews = sheet('评价与变体', [
    ...common, ['差评痛点', 54], ['页面与广告建议', 48], ['评价来源', 38], ['评价采集时间', 25],
    ['父 ASIN', 17], ['变体数', 12], ['选中变体', 25], ['变体说明', 43], ['商品标题', 64]
  ]);
  const sources = sheet('来源与口径', [['项目', 25], ['内容或来源', 72], ['更新时间或说明', 48]], 1);
  sources.add(true, '报告', title, ds.subtitle);
  sources.add(false, '商品组 ID', ds.id, ds.asOfDate);
  sources.add(false, '导出范围', scope, `站点 ${ds.marketplace || 'US'} · 币种 ${currency}`);
  sources.add(false, '本品 ASIN', anchor?.asin, ds.categoryName);
  if (checks) {
    sources.add(false, '历史判断', '总览分别选取 3 天、7 天最近到期的一轮判断。每款的历次预测和动作对比都在同名工作表。', join(reviewMode, ds.reviewAsOf));
    if (ds.reviewMode === 'blind') sources.add(false, '历史模拟', '仅用过去的记录验证判断，不能代表实际运营业绩。', null);
    sources.add(false, '怎么算判对', '只统计已能判断对错的预测。没到期、缺记录、比较对象改变和动作前后对比都不计分。', '假设价格、排名和流量都不变，购物车延续前期状态。只统计有明确对照结果的预测。');
  }
  sources.add(false, '排名对比', windows(ds.asOfDate), '最新排名是采集时的名次。将各期每日名次从小到大排，3 天取第 2 个，7 天取第 4 个，前期 → 近期。');
  sources.add(false, '报价箭头', '↑ 比前一次高，↓ 比前一次低，→ 持平。按日只比前一天，按小时比上一次采集。', '优先看购物车价。转为其他报价或卖家变化时，价差不代表原卖家调价。');
  for (const day of new Set(products.map(p => p.scoreThrough).filter(Boolean))) {
    sources.add(false, '流量分对比', windows(day), '按各款流量分截止日汇总。广告分衡量曝光可见度，无法据此推算花费或预算。');
  }
  sources.add(false, '小时对比', ds.hourlyCompareWindow, '同词自然位与 SP 位按各自采集时间读取。');
  sources.add(false, '关键词位置', 'P2-3 表示搜索结果第 2 页第 3 位。未提供实际页码时，页内位置留空。', '总名次和小类排名按原数字保留。');
  sources.add(false, '空白与零值', '空白表示未取得该项或尚未更新。0 表示来源实际记录为零。', '前期为零时只列前后数值。');
  for (const f of ds.freshness || []) sources.add(false, f.label, f.source, f.time);

  for (const p of products) {
    const row = [isAnchor(p), p.asin, p.brand];
    const dailyByDate = new Map((p.daily || []).map(d=>[d.date,d]));
    const movement = amountChange(latestPriceChange(p,ds.asOfDate));
    const dates = recentRanks(p,ds.asOfDate);
    const short = d=>d.slice(5).replace('-','/');
    const rankDays = dates.map(d=>short(d.date)+'  '+(d.rank ?? '—')).join('\n');
    const priceDays = dates.slice(-4).map(({date})=>{
      const d=dailyByDate.get(date);
      const q=date===ds.asOfDate?currentQuote(p):dailyQuote(d);
      const diff=quoteChange(dailyQuote(dailyByDate.get(calendarOffset(date,-1))),q);
      return [short(date),Number.isFinite(q.amount)?q.type+' '+q.amount.toFixed(2):'—',amountChange(diff,false)].filter(Boolean).join('  ');
    }).join('\n');
    const bullets = getAdviceBullets(p).map((s, i) => `${i + 1}. ${s}`).join('\n');
    summary.add(isAnchor(p), p.asin, null, p.brand, p.actionLabel, join(p.size, p.selectedVariant),
      p.effectivePrice ?? p.buyboxNow, movement, box(p.hasBuyBox), high(p), p.stockQty, p.stockLimit, stock(p), p.delivery, p.latestRank,
      p.liveCheckedAt || (p.latestRank!=null?ds.asOfDate:null), change(p.rank3d), change(p.rank7d), rankDays, p.scoreThrough,
      change(p.org3d, true), change(p.org7d, true), change(p.ad3d, true), change(p.ad7d, true),
      p.star, p.reviews, numberOrText(p.fbaFee), p.salesTier, p.keywords?.[0]?.keyword, p.link,
      join(p.shortAction || p.actionReason, p.effectSummary), ...(checks ? [join(reviewBrief(p.followups),p.reviewTakeaway)] : []),
      p.nextStep, p.counterEvidence, getMemo(p), bullets);
    for(const event of p.actionReviews||[])for(const part of event.results){
      for(const [key,name] of [['rank','小类排名'],['org','自然分'],['orders','本品订单']]){
        const m=part[key];
        actionSheet.add(...row,event.date,event.action,event.anchorAsin,part.days+'天',name,m.expected,m.actual,m.pre,m.post,
          m.hit===true?'说对':m.hit===false?'看错':m.status,event.reason,event.risk,event.lesson||event.decision,
          '1. '+event.response+'\n2. '+event.stop);
      }
    }
    const history = [...(p.followups || [])].sort((a, b) => reviewDate(b).localeCompare(reviewDate(a)));
    for (const r of history) {
      const checked = r.kind === 'forecast' && (r.status === 'hit' || r.status === 'miss');
      const baseline = checked && typeof r.baselineHit === 'boolean' ? (r.baselineHit ? '判断正确' : '判断错误') : null;
      checks.add(...row, reviewMode, r.kind === 'event' ? '动作前后对比（不计分）' : '走势预测',
        r.madeOn, `${r.horizon} 天`, r.label, r.subject, r.expected, r.actual, r.statusLabel, r.evidence,
        r.why, r.next, r.reason, r.risk, r.criterion, r.baselineExpected, baseline, r.eventOn, r.dueOn,
        r.reviewedOn, ds.reviewAsOf);
    }
    for (const k of p.keywords || []) {
      const same = isAnchor(p) ? null : anchorTerms.get(norm(k.keyword));
      terms.add(...row, k.keyword, searchPosition(k,'latestOr'), k.latestOrRank, when(k, 'or'), searchPosition(k,'latestSp'), k.latestSpRank, when(k, 'sp'),
        k.prev7Org, k.curr7Org, k.prev7Ad, k.curr7Ad, k.total7, k.prev7OrRank, k.curr7OrRank, k.prev7SpRank, k.curr7SpRank,
        p.scoreThrough, k.hourlyDate, k.hourlySampleCount, k.hourlyOrCount, k.hourlyOrMedian, k.hourlySpCount, k.hourlySpMedian,
        same?.latestOrRank, when(same, 'or'), same?.latestSpRank, when(same, 'sp'),
        ...['prev7Or','curr7Or','prev7Sp','curr7Sp'].map(prefix=>searchPosition(k,prefix)),
        searchPosition(same,'latestOr'), searchPosition(same,'latestSp'));
    }
    for (const d of p.daily || []) {
      const published = d.date && (!p.scoreThrough || d.date <= p.scoreThrough);
      const prev=dailyByDate.get(calendarOffset(d.date,-1));
      daily.add(...row, d.date, d.price, d.buybox, join(dayChange(d,prev),fieldChanges(d,prev,{prime:'会员',deal:'活动'})), d.prime, d.listPrice, join(d.deal, d.dealInfo),
        d.rank, d.bsr, d.star, d.reviews, d.salesTier, published ? d.org : null, published ? d.ad : null,
        box(d.hasBuyBox ?? d.hasBB), high(d), d.stockQty, d.stockLimit, d.stockQty == null ? d.stockNote : stock(d),
        d.delivery, d.seller, d.couponNow);
    }
    for (const [i,t] of (p.hourlyBuyBox || []).entries()) {
      hourly.add(...row, t.source, t.capturedAt ?? t.label ?? t.time, t.timeZone || p.buyBoxTimeZone || ds.buyBoxTimeZone,
        t.price, t.buybox, t.prime, fieldChanges(t,p.hourlyBuyBox[i-1],{price:'新品',buybox:'购物车',prime:'会员'}), box(t.hasBB ?? t.hasBuyBox),
        high(t), t.sellers, t.rank, t.reviews, t.note);
    }
    promotion.add(...row, p.liveCheckedAt, p.offerNow, p.buyboxNow, p.primeNow, p.effectivePrice ?? p.buyboxNow,
      movement, priceDays, box(p.hasBuyBox), high(p), p.highPriceNote, p.couponNow, p.couponNote, p.brandPromotionPct, p.conditionalPrice,
      join(p.promotionCondition, p.dealNote, p.promoNote), join(p.priceSummary, p.availabilityNote, p.otherOfferNote),
      p.seller, p.fulfillment, p.otherOfferPrice,
      p.otherOfferSeller, p.otherOfferFulfilledBy, p.otherOfferCheckedAt, p.otherPriceRecord,
      numberOrText(p.fbaFee), p.fbaSource, numberOrText(p.fbaXiyou));
    const h = p.hourlyAdCompare;
    if (h) ads.add(...row, h.keyword, h.timeZone, p.hourlyCompareWindow || ds.hourlyCompareWindow, h.sampleHours,
      h.previousDate, h.currentDate, h.previousCount, h.currentCount, h.previousTop5, h.currentTop5,
      h.previousMedianSP, h.currentMedianSP, h.previousMedianOR, h.currentMedianOR, h.prev3Avg, h.prev7Avg, h.note);
    reviews.add(...row, (p.painPoints || []).join('\n'), p.painSummary, p.painSource, p.reviewCheckedAt,
      p.parentAsin, p.variantCount, p.selectedVariant, p.variantNote, p.title);
  }
  return {products, title, sheets, summary, sources, sheet};
}

async function xlsxPictures({products, summary}) {
  // Only accept local images. Shrink large originals and convert WebP to PNG.
  async function picture(p, index) {
    const match = /^data:image\/(jpe?g|png|gif|webp);base64,/i.exec(p.image || '');
    if (!match) return null;
    let ext = match[1].toLowerCase().replace('jpeg', 'jpg');
    let source = p.image, w = 1, h = 1;
    if (typeof Image !== 'undefined') {
      const img = new Image();
      await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = reject;
        img.src = source;
      });
      w = img.naturalWidth;
      h = img.naturalHeight;
      if (!w || !h) return null;
      const scale = Math.min(1, 180 / Math.max(w, h));
      if (ext === 'webp' || scale < 1 || ext === 'gif') {
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(w * scale));
        canvas.height = Math.max(1, Math.round(h * scale));
        canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
        source = canvas.toDataURL('image/png');
        ext = 'png';
      }
    }
    if (ext === 'webp') return null;
    const bytes = Uint8Array.from(atob(source.slice(source.indexOf(',') + 1)), c => c.charCodeAt(0));
    return {index, name: `image${index + 1}.${ext}`, bytes, w, h};
  }
  const pictures = [];
  for (let first = 0; first < products.length; first += 4) {
    const group = await Promise.all(products.slice(first, first + 4).map((p, i) => picture(p, first + i).catch(() => null)));
    group.forEach((img, i) => {
      if (img) pictures.push(img);
      else summary.rows[first + i].values[1] = '无首图';
    });
  }
  return pictures;
}

// Store Open XML directly in the browser. No network, spreadsheet library or helper process.
function xlsxPackage({products, title, sheets, summary, sources, sheet}, pictures) {
  const XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
  const mainNS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
  const relNS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
  const packageNS = 'http://schemas.openxmlformats.org/package/2006';
  const drawingNS = 'http://schemas.openxmlformats.org/drawingml/2006';
  const xml = v => String(v ?? '').replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uD800-\uDFFF\uFFFE\uFFFF]/gu, '')
    .replace(/\r\n?/g, '\n').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const rels = entries => XML + `<Relationships xmlns="${packageNS}/relationships">` +
    entries.map(([type, path], i) => `<Relationship Id="rId${i + 1}" Type="${type.startsWith('metadata/') ? packageNS + '/relationships' : relNS}/${type}" Target="${path}"/>`).join('') +
    '</Relationships>';
  function colName(n) {
    let out = '';
    for (++n; n; n = Math.floor((n - 1) / 26)) out = String.fromCharCode((n - 1) % 26 + 65) + out;
    return out;
  }

  function drawing() {
    const anchors = pictures.map(({index, w, h}, i) => {
      const ratio = 64 / Math.max(w, h);
      const width = Math.round(w * ratio * 9525), height = Math.round(h * ratio * 9525);
      const x = Math.round((84 * 9525 - width) / 2), y = Math.round((80 * 9525 - height) / 2);
      return `<xdr:oneCellAnchor>
        <xdr:from><xdr:col>1</xdr:col><xdr:colOff>${x}</xdr:colOff><xdr:row>${index + 1}</xdr:row><xdr:rowOff>${y}</xdr:rowOff></xdr:from>
        <xdr:ext cx="${width}" cy="${height}"/>
        <xdr:pic><xdr:nvPicPr><xdr:cNvPr id="${i + 1}" name="${xml(products[index].asin)}"/><xdr:cNvPicPr/></xdr:nvPicPr>
        <xdr:blipFill><a:blip r:embed="rId${i + 1}"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>
        <xdr:spPr><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic>
        <xdr:clientData/></xdr:oneCellAnchor>`;
    });
    return XML + `<xdr:wsDr xmlns:xdr="${drawingNS}/spreadsheetDrawing" xmlns:a="${drawingNS}/main" xmlns:r="${relNS}">${anchors.join('')}</xdr:wsDr>`;
  }

  // Excel limits a row to 409 pt. Preserve full text and provide a continuation
  // sheet for unusually long notes or advice without splitting a product row.
  let continued, reviewTexts = 0;
  function linesFor(value, width) {
    if (typeof value !== 'string') return 1;
    let lines = 1, used = 0;
    for (const ch of value) {
      if (ch === '\n') { lines++; used = 0; continue; }
      const units = ch === '\t' ? 4 : ch.codePointAt(0) < 128 ? 1 : 2;
      if (used + units > (width - 1) * 0.85) { lines++; used = 0; }
      used += units;
    }
    return lines;
  }
  function saveLongText(table, row, index, value) {
    if (!continued) {
      continued = sheet('长文续读', [['工作表', 20], ['ASIN 或项目', 22], ['栏目', 27], ['段落', 11], ['原文', 100]]);
      sources.add(false, '长文续读', '个别内容超过 Excel 单行可见高度，可在「长文续读」按 ASIN 与栏目查看全文。', null);
    }
    // Two reviews of the same ASIN can overflow the same column. Keep each
    // reference attached to its original text even after sorting in Excel.
    const ref = table.name === '历史判断' && value.length > 32767 ? ` · 复盘原文 ${++reviewTexts}` : '';
    const field = table.columns[index][0] + ref;
    let part = 0;
    for (const paragraph of value.split('\n')) {
      const chars = Array.from(paragraph);
      for (let i = 0; i < Math.max(1, chars.length); i += 650) {
        continued.add(row.anchorRow, table.name, row.values[0], field, ++part, chars.slice(i, i + 650).join(''));
      }
    }
    return value.length > 32767 ? '全文见「长文续读」' + ref : value;
  }
  function sheetXml(table) {
    const {columns, rows, frozen} = table;
    if (rows.length >= 1048576) throw new Error(`${table.name} 超过 Excel 的单表行数限制`);
    const end = colName(columns.length - 1) + (rows.length + 1);
    const cols = columns.map(([, w], i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`);
    function writeRow(row, n) {
      const header = n === 1;
      let lines = 1;
      const cells = row.values.map((value, i) => {
        const count = linesFor(value, columns[i][1]);
        if (count > 22 && table !== continued) value = saveLongText(table, row, i, value);
        lines = Math.max(lines, count);
        const base = row.anchorRow ? 4 : n % 2 === 0 ? 2 : 3;
        const style = header ? 1 : base + (columns[i][2] === 'money' ? 3 : 0);
        const tag = `<c r="${colName(i)}${n}" s="${style}"`;
        if (value == null || value === '' || (typeof value === 'number' && !Number.isFinite(value))) return tag + '/>';
        if (typeof value === 'number') return tag + `><v>${value}</v></c>`;
        // Treat untrusted strings as literal inline text, including =, +, -, @.
        const text = typeof value === 'boolean' ? (value ? '是' : '否') : value;
        return tag + ` t="inlineStr"><is><t xml:space="preserve">${xml(text)}</t></is></c>`;
      });
      const height = header ? 42 : Math.min(408, Math.max(table === summary ? 60 : 26, 18 * lines + 8));
      return `<row r="${n}" ht="${height}" customHeight="1">${cells.join('')}</row>`;
    }
    const head = writeRow({values: columns.map(c => c[0])}, 1);
    const body = rows.map((row, i) => writeRow(row, i + 2)).join('');
    return XML + `<worksheet xmlns="${mainNS}" xmlns:r="${relNS}">
      <dimension ref="A1:${end}"/>
      <sheetViews><sheetView workbookViewId="0" showGridLines="0">
        <pane xSplit="${frozen}" ySplit="1" topLeftCell="${colName(frozen)}2" activePane="bottomRight" state="frozen"/>
      </sheetView></sheetViews>
      <cols>${cols.join('')}</cols>
      <sheetData>${head}${body}</sheetData>
      ${rows.length && table !== sources ? `<autoFilter ref="A1:${end}"/>` : ''}
      ${table === summary && pictures.length ? '<drawing r:id="rId1"/>' : ''}
    </worksheet>`;
  }

  function crc32(buf) {
    let c = -1;
    for (let i = 0; i < buf.length; i++) {
      c = (c >>> 8) ^ CRC_TABLE[(c ^ buf[i]) & 0xFF];
    }
    return (c ^ -1) >>> 0;
  }
  const CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
      t[n] = c >>> 0;
    }
    return t;
  })();

  function buildZip(files) {
    const enc = new TextEncoder();
    const localParts = [];
    const centralParts = [];
    let offset = 0;
    for (const { name, content } of files) {
      const nameBytes = enc.encode(name);
      const dataBytes = typeof content === 'string' ? enc.encode(content) : content;
      const crc = crc32(dataBytes);
      const lh = new Uint8Array(30 + nameBytes.length);
      const lv = new DataView(lh.buffer);
      lv.setUint32(0, 0x04034b50, true);
      lv.setUint16(4, 20, true);
      lv.setUint16(6, 0x0800, true); // UTF-8
      lv.setUint16(8, 0, true); // Store
      lv.setUint16(12, 33, true); // DOS 1980-01-01
      lv.setUint32(14, crc, true);
      lv.setUint32(18, dataBytes.length, true);
      lv.setUint32(22, dataBytes.length, true);
      lv.setUint16(26, nameBytes.length, true);
      lh.set(nameBytes, 30);
      localParts.push(lh, dataBytes);

      const ch = new Uint8Array(46 + nameBytes.length);
      const cv = new DataView(ch.buffer);
      cv.setUint32(0, 0x02014b50, true);
      cv.setUint16(4, 20, true);
      cv.setUint16(6, 20, true);
      cv.setUint16(8, 0x0800, true);
      cv.setUint16(10, 0, true);
      cv.setUint16(14, 33, true);
      cv.setUint32(16, crc, true);
      cv.setUint32(20, dataBytes.length, true);
      cv.setUint32(24, dataBytes.length, true);
      cv.setUint16(28, nameBytes.length, true);
      cv.setUint32(42, offset, true);
      ch.set(nameBytes, 46);
      centralParts.push(ch);
      offset += lh.length + dataBytes.length;
    }
    const centralSize = centralParts.reduce((s, a) => s + a.length, 0);
    if (files.length >= 65535 || offset + centralSize >= 0xffffffff) {
      throw new Error('当前商品组超过 ZIP 文件容量，请分组导出。');
    }
    const eocd = new Uint8Array(22);
    const ev = new DataView(eocd.buffer);
    ev.setUint32(0, 0x06054b50, true);
    ev.setUint16(8, files.length, true);
    ev.setUint16(10, files.length, true);
    ev.setUint32(12, centralSize, true);
    ev.setUint32(16, offset, true);
    return new Blob([...localParts, ...centralParts, eocd], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  }

  const colors = ['12395A', 'FFFFFF', 'F3F7FB', 'DDF4F0'];
  const fills = colors.map(c => `<fill><patternFill patternType="solid"><fgColor rgb="FF${c}"/><bgColor indexed="64"/></patternFill></fill>`);
  const formats = [2, 3, 4, 5, 3, 4, 5].map((fill, i) =>
    `<xf numFmtId="${i >= 4 ? 2 : 0}" fontId="${i === 0 ? 1 : 0}" fillId="${fill}" borderId="1" xfId="0"
      applyFill="1" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment vertical="center" wrapText="1"/></xf>`);
  const styles = XML + `<styleSheet xmlns="${mainNS}">
    <fonts count="2"><font><sz val="10"/><color rgb="FF17304A"/><name val="Microsoft YaHei"/></font>
      <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Microsoft YaHei"/></font></fonts>
    <fills count="6"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>${fills.join('')}</fills>
    <borders count="2"><border/><border><bottom style="thin"><color rgb="FFDDE5ED"/></bottom></border></borders>
    <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
    <cellXfs count="8"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>${formats.join('')}</cellXfs>
    <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
  </styleSheet>`;

  const files = [];
  const add = (name, content) => files.push({name, content});
  // A long text sheet may be appended while rendering these rows.
  for (const [i, table] of sheets.entries()) add(`xl/worksheets/sheet${i + 1}.xml`, sheetXml(table));
  if (pictures.length) {
    add('xl/worksheets/_rels/sheet1.xml.rels', rels([['drawing', '../drawings/drawing1.xml']]));
    add('xl/drawings/drawing1.xml', drawing());
    add('xl/drawings/_rels/drawing1.xml.rels', rels(pictures.map(p => ['image', `../media/${p.name}`])));
    for (const p of pictures) add(`xl/media/${p.name}`, p.bytes);
  }
  const mime = 'application/vnd.openxmlformats-officedocument';
  add('[Content_Types].xml', XML + `<Types xmlns="${packageNS}/content-types">
    <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
    <Default Extension="xml" ContentType="application/xml"/>
    <Default Extension="png" ContentType="image/png"/><Default Extension="jpg" ContentType="image/jpeg"/>
    <Default Extension="gif" ContentType="image/gif"/>
    <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
    <Override PartName="/xl/workbook.xml" ContentType="${mime}.spreadsheetml.sheet.main+xml"/>
    <Override PartName="/xl/styles.xml" ContentType="${mime}.spreadsheetml.styles+xml"/>
    ${pictures.length ? `<Override PartName="/xl/drawings/drawing1.xml" ContentType="${mime}.drawing+xml"/>` : ''}
    ${sheets.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="${mime}.spreadsheetml.worksheet+xml"/>`).join('')}
  </Types>`);
  add('_rels/.rels', rels([['officeDocument', 'xl/workbook.xml'], ['metadata/core-properties', 'docProps/core.xml']]));
  add('docProps/core.xml', XML + `<cp:coreProperties xmlns:cp="${packageNS}/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>${xml(title)}</dc:title></cp:coreProperties>`);
  add('xl/workbook.xml', XML + `<workbook xmlns="${mainNS}" xmlns:r="${relNS}">
    <bookViews><workbookView/></bookViews><sheets>${sheets.map((s, i) =>
      `<sheet name="${xml(s.name)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('')}</sheets>
  </workbook>`);
  add('xl/_rels/workbook.xml.rels', rels([...sheets.map((_, i) => ['worksheet', `worksheets/sheet${i + 1}.xml`]), ['styles', 'styles.xml']]));
  add('xl/styles.xml', styles);
  return {blob: buildZip(files), continued: Boolean(continued)};
}

async function exportToXlsx() {
  const ds = getDataset();
  const report = xlsxTables(ds);
  const {products} = report;
  const pictures = await xlsxPictures(report);
  const {blob, continued} = xlsxPackage(report, pictures);
  const fileId = Array.from(String(ds.id).replace(/[<>:"/\\|?*\u0000-\u001F]/g, '_')).slice(0, 80).join('');
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `亚马逊竞品作战台_${fileId}_${ds.asOfDate.replace(/-/g, '')}.xlsx`;
  document.body.appendChild(a);
  try {
    a.click();
    showToast(`已导出「${ds.name}」全部 ${products.length} 款，含 ${pictures.length} 张首图和本机备注。${continued ? '超长内容见「长文续读」。' : ''}`);
  } finally {
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }
}
