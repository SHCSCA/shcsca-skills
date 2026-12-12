---
name: cyber-motuo-content-pipeline
description: 赛博墨拓微信公众号内容主控。遇到今日三篇、一主两从、选题换题、工具实测、强标题封面、图文排版、文末重复、合并草稿、腾讯归档或发文复盘时使用。默认一篇深度头条加两篇快评。
---

# 赛博墨拓公众号 V2.4.0

这份主控和它的 13 个内置模块是赛博墨拓新稿的唯一执行规范。按阶段读取本包文件，同名独立入口只负责导航。外部作者范文只供参考。不得把旧稿示例、其他模型惯例或兼容代码当作新规。

## 每日批次

- 「今日三篇」「今天的公众号」「一主两从」都执行一批三篇。按北京时间建立唯一 `issue_id`，每篇另有独立 `article_id`。所选角度、标题、正文、双封与互动问题各自成立，互补且不重复。主文负责主要发现，从一补充另一项应用或反差，从二给出另一个独立判断或机会。按题材灵活搭配，不强制三个栏目平均分配。
- 三个内容方向为工作流与工具实测、AI 大事件与新产品的人话解读、一人公司与 AI 实战变现（轻量玩法、电商、独立开发与小游戏）。像一位好奇、幽默、肯动手的科技商业玩家，讲明确判断和可验证的失败条件。
- 选题由主控自主完成。用户指定选题、排序、只看选题、单独改稿或只做某个环节时按指定范围执行。指定单篇允许单独预览，不自动扩写成三篇。只有完整三篇能作为一期一主两从交接。旧稿只读或复现时保留历史版本，加入新批次前按新规重审。
- 证据不够先扩到 7 天，按实补采、换题或换角度。仍不够就交已有合格稿与缺口，标为未成刊。不得用同一事件拆稿、标题换皮、虚构数据或降低标准补位。未成刊不创建整期草稿。

| 序位 | batch_role | article_tier | 正文字数 | 正文图位目标 | 其中 GIF |
|---|---|---|---:|---:|---|
| 1 主文 | lead | deep_feature | 3,000–4,500 | 10–15 | 至少 2，建议 2–3 |
| 2 从一 | support_1 | quick_take | 1,200–1,800 | 4–8 | 至少 2 |
| 3 从二 | support_2 | quick_take | 1,200–1,800 | 4–8 | 至少 2 |

图位偏离目标须解释。每篇至少两段独立的多帧动图，无豁免。三篇是同一条多图文中的三个独立条目，绝不把 HTML 直接拼成长文。不得自动群发或发布。

## 关键约束

1. **标题、封面和文内关键画面必须抓眼。** 用真实冲突、意外结果、极端尺度、夸张比喻、人物表情和电影光影。允许夸张表达与视觉隐喻。数字、金额、人物动作、产品能力、时间和实验结果必须可证实。不得捏造收益、恐慌或伪造截图。先看列表缩略图，再核正文兑现和三篇区分度。见[标题与封面搭配](references/style-routing-matrix.md)。
2. **文末引导只由 09 生成。** G4 正文停在内容结论，G5.5 只填元数据，08 不做关注图。09 独自渲染每篇末尾一组「互动提问＋品牌关注」，G8、G9、合刊和导出逐篇原样使用。三篇共三组，每篇恰好一组。禁止把旧 HTML、手写 CTA、关注底图、空关键词、外部作者签名或统一整期尾区再拼进去。发现重复时定位原段或素材，保留有意义的结论，移出引导，重新渲染和验证；不得静默删除正常正文。
3. **写入与验收分开。** 固定先 G7 校验，G8 处理草稿，G9 归档并回读。凭据仅留在授权通道，严禁写进稿件或日志。程序通过、本地预览、真机实播、草稿回读、腾讯回读和正式发布逐项记录。严禁把模拟回执当成在线成功。

## 分阶段执行

| 阶段 | 模块 | 条件和交付 |
|---|---|---|
| G0 | [真实资讯采集](child_skills/aihot-intake/MODULE.md) | 先完整读取已安装的 `aihot`，按官方只读规则至少试三条不同路径，至少一条返回真实资讯。全失败停止选题与写稿。记录来源、日期、用途与授权。|
| G0.5 | [一手素材](child_skills/first-party-input/MODULE.md) | 分清作者本人可核实的亲测 L1 和公开原始资料 L2。没有亲测不写亲历。|
| G1 | [03 选题](child_skills/topic-selection/MODULE.md) | 三个方向各至多 10 题，去重，先 HKR 再六维排序，商业七问影响取舍。定三席、主线、稿型、标题与双封主备方案。|
| G2 | [信源核验](child_skills/source-verification/MODULE.md) | 回到公告、论文或演示，核事件时间、分母、状态、权利。核心事实不成立回 G1。|
| G3 | [隐私检查](child_skills/amazon-privacy/MODULE.md) | 写前、配图后、交付前三查。业务案例不暴露商品、广告、流水、源码、密钥与可拼接身份。|
| G4 | [写作适配](child_skills/writer-adapter/MODULE.md) | 先读下列四份写作材料。交付锁定正文、段落编号、摘要和检查记录。|
| G5 | [编辑质检](child_skills/editorial-qa/MODULE.md) | L1–L4 全部通过，核事实、版权、品牌、隐私、结构和重复尾区。|
| G5.5 | [标题与首屏](child_skills/headline-hook-studio/MODULE.md) | 每篇 3 个主力标题、2 个跨风格备选和主推理由。前两句兑现冲突或收益。修改正文重过 G5。|
| G6 | [08 视觉](child_skills/visual-packaging/MODULE.md) | 三套双封，共六个独立封面。正文混排，纯文字卡不超一半。逐图登记锚点、来源、权利与验收情况。|
| G7 | [09 排版](child_skills/wechat-layout/MODULE.md) | 稿件和清单同步 2.4.0。校验双封、段落、动图、唯一尾区。保留可看图文、报告与实播记录。|
| G8 | [合刊草稿](child_skills/wechat-draft/MODULE.md) | 经本批授权和官方可用通道准备素材。复检就绪后合刊，一次建一条草稿。按一个真实 ID 回读三篇，失败不盲重建。|
| G9 | [归档](child_skills/content-archive/MODULE.md) | 腾讯文档按一期三篇记录，写后回读。不可用就交 Markdown，标注待写入。|
| G10 | [复盘](child_skills/performance-review/MODULE.md) | 实际发布满 48 小时分位置取数。每 14 天或发 10–14 篇比较，将结论送回 G1。|

## 必读依赖与交付

G0 若本地无同级 aihot 目录，按安装名称读取。G4 固定使用本包的 [Writer 主文](references/khazix-writer/WRITER.md)、[创作方法](references/khazix-writer/references/content_methodology.md)、[风格示例](references/khazix-writer/references/style_examples.md)（基于上游 87148c1，内置主文已适配品牌与收尾）和[品牌标杆](child_skills/writer-adapter/references/cyber-motuo-gold-samples.md)。只借写法与四层自检，不借用外部作者身份。缺必需依赖时阻断对应阶段。交付证明记实际路径，程序中的 source_files 使用[09 约定](child_skills/wechat-layout/README.md)的稳定标识。

按[每日记录](references/daily-run-template.md)、[单篇记录](references/article-record-template.md)、[质量关卡](references/quality-gates.md)检查。合刊与回读使用[批次验收说明](references/issue-contract.md)及 `child_skills/wechat-layout/scripts/check_issue.py`。无法核实的状态如实标记。后续按[复盘规则](references/feedback-loop-rubric.md)执行。
