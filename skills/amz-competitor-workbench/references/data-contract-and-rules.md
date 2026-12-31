# 数据契约与核对方法

每次只使用本次商品和证据。三步共用 `scripts/workbench_data.py` 的日历、字段和计算规则。`scripts/validate_snapshot.py` 为校验入口，`scripts/append_history.py` 和 `scripts/render_workbench.py` 在写入前重复校验。界面与导出源码在 `assets/`，产物无需附带这些文件。修改后在 Skill 目录运行 `python -B -m unittest discover -s tests -v`，用隔离台账和不同批次生成结果复验。不可将本次品牌、日期、排名、价格、广告词或判断写入模板。

## 文件、样本与时间

- 根对象包含 `generatedAt`（生成时刻）及非空 `datasets` 数组。优先用带偏移的 ISO 时间，例如 `YYYY-MM-DDThh:mm:ss+08:00`。生成时间、前台核对时间、关键词采集时间、各来源业务日期各自独立。时间不是重新生成时自动更新的。
- 每组包含唯一 `id`、`name`、`subtitle`、`marketplace`（默认 US）、`currency`（默认 USD）、`categoryName`、`asOfDate`（业务日 YYYY-MM-DD）、`anchorAsin`、`freshness`、`products`。回放历史时写明业务日，不允许未来日期。无本品时 `anchorAsin` 为 null。多组之间不重复提交同一天同站点同一子款。
- `freshness` 各项包含 `label`、`source`、`time`、`level`。live 为带时区的前台采集时刻，hourly 为最新小时数据时间，daily 为完整日分截止日期。按用到的来源给出，未能读取的来源不得写“今天已更新”。只有周词表时提供 daily 来源即可。只有在提供位置读数或小时对比时才声明 hourly。站点日和北京时间要标明，不能把美西晚间误标为该站点次日。
- `products` 按子 ASIN 区分。商品卖家变化时核对卖家和配送，避免横向相加。无读数用 JSON null。0 仅用于已采集的真实零值。未见折扣标记、未知和确认无货不可混用。

## 实时读数与旧日表合并

拿到今天的商品页和插件读数后，优先直接组装当前商品字段并同步当日行。如果还需导入同一天更早的历史日表，可将新的实测数据单列为商品级 `liveObservation` 对象，不必手工重写当日行。三个脚本会使用同一个合并结果，原始 JSON 不会被改写。

- 必填 `source`、带时区 `capturedAt` 和至少一项实测值，可带 `asin`。字段名与商品层相同，如 `latestRank`、`latestBsr`、`star`、`reviews`。实测时间须属于报告业务日，不早于该款顶层或当日行已有实测，不晚于报告生成时间。未经授权不把新读数写入旧报告。
- 若更新库存，一起给出 `stockQty, stockLimit, isLimitCapped`。若更新报价，一起给出 `hasBuyBox, buyboxNow, effectivePrice, highPrice`，并带上当时的优惠、会员价、其他卖家或替代报价。更新报价时不沿用旧优惠。有依据才填 false，未能看到时填 null。
- 未提供 `liveObservation` 时，顶层与当天行的矛盾会报错。仅缺当天字段则从本品实测值补齐，不用历史值反填。实时核查必须由采集端完成。脚本能校验时间与字段是否相符，无法从一份自洽的旧输入辨认页面已经变化。当天读数是采集时所见，不代表全天。
- 按商品核对取样时区。跨午夜生成时，`asOfDate` 允许对应前台采集地的日期或报告时区所对应的日期，时间比较按同一实际时刻进行。可显式写入每款 `buyBoxTimeZone` 说明分时图时间。无报价时据实标注无购物车或未知，提供 `priceSummary` 说明。

## 单款字段

| 模块 | 字段和约束 |
|---|---|
| 商品 | `asin` 为 10 位字母数字，`brand`、`title`、`link`、`image`、`size`、`selectedVariant`、`variantCount`、`parentAsin`、`variantNote`、`fbaFee`、`isAnchor`。属同店不代表同一父体。新首图放在指定目录的 `<ASIN>.jpg`，亦支持 PNG、GIF、WebP 或 image 内嵌 data URL。显式图片目录优先，缺图或非图片不得宣称嵌入成功。 |
| 价格 | `liveCheckedAt` 记录实查时刻。`effectivePrice` 是无需额外资格、当前可以买到的单件报价，无车时取已确认的其他可售新货报价。另列 `offerNow`、`buyboxNow`、`primeNow`、`couponNow`、`couponNote`、`brandPromotionPct`、`conditionalPrice`、`promotionCondition`、`dealNote`、`priceSummary`。优惠比例按百分数填。买多件折一件不能按单件价减，折前比较价不是上次售价，品牌优惠未确认资格时不当作成交价。 |
| 购物车 | `hasBuyBox` 与 `highPrice` 分开记录，分别支持 true / false / null。无车时 `buyboxNow` 填 null。高价提示要有前台证据。另记 `highPriceNote`、`otherOfferPrice`、`otherOfferSeller`、`otherOfferSameSeller`、`otherOfferFba`、`otherOfferFulfilledBy`、`otherOfferCheckedAt`、`otherPriceRecord`。双价都为空时给出未显示的原因，不把未知改成无购物车。 |
| 库存 | `seller`、`fulfillment`、`delivery`、`stockQty`、`stockLimit`、`isLimitCapped`、`stockNote`。两个数均有且相等才标 true。不把未显示上限写成无限制，分开记录不同地区、套装、二手或其他卖家。 |
| 排名与口碑 | `latestRank` 用同一小类的前台最新名次，`latestBsr` 为大类，`star`、`reviews`、`salesTier` 为本次星级、评分数和子款近 30 天档位。不能以整组名次代替子款销量。 |
| 行动 | `actionCode`、`shortAction`、`actionReason`、`effectSummary`、`nextStep`、`counterEvidence`。必填 `actionBullets` 字符串数组，每项一条不带序号，至少一项，不限三条。可写 `defaultMemo`。 |
| 买家反馈 | `painPoints` 每项是可追溯的消费者问题，优先 3–5 条。信息少时仅写有依据的条目。`painSource`、`reviewCheckedAt` 说明来源和是否同组共用，`painSummary` 给出对应实物、图片或投放建议。不把价格、失车、推测的广告动作或别款投诉填成差评。 |

动作类别固定为 `anchor` 本品锚点、`attack` 趁虚进攻、`watch` 重点盯防、`learn` 拆解借鉴、`internal` 同店防内耗、`hold` 暂不动。可省略 `actionLabel`，程序按类别补齐。锚点、是否本品和分类必须一致。价格竞争力、供货和本品的利润空间共同决定是否值得测试。不要自动套用统一利润阈值。标题、建议、痛点、备注等运营内容不得含“待核”“快照”“观测窗口”“数据不足”“待观察”。直接写出已知事实、不确定原因和下一次复查条件。

## 逐日、分时及关键词

1. `daily` 是按日记录的数组。每项为 `date, buybox, price, prime, listPrice, deal, dealInfo, hasBuyBox, highPrice, rank, bsr, star, reviews, salesTier, org, ad`，可另记 `time`、`source` 和库存字段。当日节点的报价、名次及购物车等和最新前台保持一致。历史导出与实测不一致时留在原文件及分时证据中，绝不能覆盖实时值。请用完整年份，兼容 MM-DD 时按业务日识别跨年日期。
2. 准备至少 14 天相邻日表并延伸至当日。排名以业务日为终点，流量以各款 `scoreThrough` 为终点，未发布的日期 `org/ad` 填 null。若较早的记录缺失，不捏造补值。按完整自然日段计算 `rank3d/rank7d`（前段、本段中位排名）和 `org3d/org7d/ad3d/ad7d`（前段合计、本段合计、环比百分数）。前期为零、本期有值时只展示数值变化，不造百分比。动作复盘另外以发生日为中心，跳过当天比较前后 3 天、7 天，不满时写实际进度和复查日，不能把滚动比较当成动作效果。
3. `hourlyBuyBox` 中每个点分别给出 `source, capturedAt, label, price, buybox, hasBB, rank, sellers, reviews, note`，按需加 `highPrice`。建议 `capturedAt` 带时区，`label` 为显示时间，`buyBoxTimeZone` 写图表时间基准。历史兼容仅有 label 的数据，须与生成时区一致。合并商品页实测和卖家精灵分时点，按时间排序，保留前后相邻点、冲突和反例。每款都能独立展示，不设点数、价格范围或事件数。不要用无车推断断货或手动提价。
4. `keywords` 每个词包括 `keyword, prev7Org, curr7Org, prev7Ad, curr7Ad, total7, prev7OrRank, curr7OrRank, prev7SpRank, curr7SpRank`。按本期贡献排列，保留上期领先、明显下滑和本品同词。没有证据时允许空数组并说明原因。
5. 各词 `latestOrRank, orUpdated` 和 `latestSpRank, spUpdated` 必须分别按自然位、SP 位最近有效采样写入，建议同时提供 `orCapturedAt, spCapturedAt` 带偏移时间。只精确到小时就注明到小时。区分无小时样本、该时段未见排名、最后一次有位和未发布的日分。美国站高频词优先查小时级，完整小时列表没有覆盖时另查有时间戳的关键词反查结果。不可用流量分倒推出价、花费或预算。
6. 新输入的词级小时统计使用 `hourlyDate, hourlySampleCount, hourlySpCount, hourlyOrCount, hourlyOrMedian, hourlySpMedian`。商品的 `hourlyAdCompare` 写 `keyword, timeZone, previousDate, currentDate, sampleHours, previousCount, currentCount, prev3Avg, prev7Avg, note`。可另列 `previousTop5/currentTop5` 和 `previousMedianSP/currentMedianSP`、`previousMedianOR/currentMedianOR`。按同一关键词同一时区的相同时段（默认 20 个整点）计算，有位中位数只计有位样本。缺少往期样本时均值填 null。用 `hourlyCompareWindow` 标明起止时段。禁止用带某月某日的键作为长期字段。旧版日期后缀仅在日期证据一致时兼容。

## 面向运营的价格和排名

- 同一商品的价格升降相对前一自然日，分时相对前一实测。没有上一次的记录就不画升降。购物车与其他报价切换时，价差只能解释为展示报价变化。不要写成原卖家主动提价。普通价变化可与会员价相反。
- 小类 BSR 保留总名次。最新一栏表示当时读数，3 天、7 天两栏显示两段等长期间的中位名次，并列各期日期及每日名次。小类名次、逐日名次和多日中位数均没有搜索页码。
- 关键词实际位置按同一 ASIN、词、展示位置、总名次和采集时刻的西柚 page、pageRank 成对填入。例如 `latestOrPage` + `latestOrPosition`，`latestSpPage` + `latestSpPosition`。自然和广告分开取样，可分别来自小时明细或关键词反查。前后期同一时刻的实测可用 `prev7Or`、`curr7Or`、`prev7Sp`、`curr7Sp` 后接 Page、Position；区间中位数不要附加单次页码。只知总名次时保留“第几名”。禁止用假定的每页条数推算、拼接不同时间点或把当前页码套到过去。

## V3.0 动作与效果

按 [动作复查约定](operations.md) 录入 operations、actionNotes 和仅限本品的 ownOrders。完整日与早间数分开，订单由本品授权来源核对。没有预先判断的动作只做回顾。小类名次和自然分用于判断竞品公开表现，本品订单只能验证同期影响，不能直接证明竞品抢单。单品维度的历史预测继续兼容。

## 持续验证

采集前与写入前执行 [持续验证](continuous-review.md) 的两次只读查询。组级 `reviewMode` 区分正式分析和历史盲测，`closedThrough` 指已经结束且可复查的最后日期。商品的 `forecasts` 保存本轮的可验证判断，`reviewNotes` 补充旧判断的实际原因和下一步，`reviewTakeaway` 放一句本品下次怎么做。同一站点、同一子 ASIN 的判断跨目录复用。只有程序计算出的 `followups` 能写入成品。旧数据兼容，不从文字倒推出预测。

## 落库与复核

- 台账按业务日期、站点和 ASIN 合并。旧版未标站点的历史记录沿用 US。相同实测幂等，旧实测晚到不覆盖新实测，失败时保留原文件。台账旁的锁文件用于并发控制。保留不同日期历史，日内变化在报告分时表中查看。
- 若生成后仍需改显示，修改 Skill 的源码和相应用例后重新执行三步。禁止对成品替换文案。测试数据只在隔离目录使用。
