# 赛博墨拓 · 公众号主控

**V3.0.3**　｜　稿件格式 `3.0.0`　｜　一个入口，五个合集，一主两从

从选题、试跑和图文制作到预览草稿与数据复盘，都向 `cyber-motuo-content-pipeline` 说明目标。主控根据任务加载需要的模块。单独改一个标题、回读一条草稿或分析一份报表，都不必重新做整期。

[快速开始](#快速开始) · [安装与依赖](#安装与依赖) · [选题与合集](#选题与合集) · [交付与验收](#交付与验收) · [复盘](#复盘)

## 快速开始

| 直接告诉主控 | 你会收到 |
| --- | --- |
| 今天先给三个选题，等我选完再写 | 候选、可核实的证据、值得试的问题和缺口 |
| 做今天的一主两从，先给本地预览 | 三篇独立图文、封面、动图、列表预览和逐篇核验结果 |
| 只换次条一的封面，正文别动 | 目标版位的横方双封，以及其他内容保持原样的检查结果 |
| 把确认过的三篇存到草稿箱 | 同一期的一条预览草稿、三篇回读结果和手机待验清单 |
| 分析最近一周，给下一期建议 | 真实数据能支持的发现、样本限制和下一步试验 |

**保存草稿需要当前账号和相应范围的授权。** 仅要求本地预览时不写入微信。系统不自动公开发布、群发或代签原创声明。

## 安装与依赖

将下面三个目录完整复制到同一个 Skills 根目录。保留目录名和相对位置。只有第一项默认参与自动匹配。

| 层级 | 目录与说明 | 职责 |
| --- | --- | --- |
| 主控 | [cyber-motuo-content-pipeline](SKILL.md) | 规划、选题、原创实验、标题盲读、双封、排版与整期交接 |
| 主控按需调用 | [cyber-motuo-wechat-operator](../cyber-motuo-wechat-operator/README.md) | 查重、保存与更新同一期草稿、回读、逐项验收 |
| 主控按需调用 | [cyber-motuo-analytics](../cyber-motuo-analytics/SKILL.md) | 读取微信导出表、保存本地统计、分析并反馈给选题 |

使用 Python 3.10 或更高版本。**从仓库根目录**安装三份依赖。

```sh
python -m pip install -r skills/cyber-motuo-content-pipeline/requirements.txt -r skills/cyber-motuo-wechat-operator/requirements.txt -r skills/cyber-motuo-analytics/requirements.txt
```

- 走 AIHOT 渠道时，另安装同级的 [aihot](https://github.com/SHCSCA/shcsca-skills/tree/master/skills/aihot)。该渠道不可用时，独立原始资料和自制实验仍可参与选题。
- 写作参考已随包提供，前三份基于[上游写作参考的仓库快照](https://github.com/SHCSCA/shcsca-skills/tree/87148c15023dba6bbb507cdce12e0f7ba5b932a6/skills/khazix-writer)。[品牌样稿](child_skills/writer-adapter/references/cyber-motuo-gold-samples.md)用于核对赛博墨拓的语气和证据边界。
- 可选的列表截图需要本机 Node、Playwright 和 Chromium。未安装时省略 `--list-image`，仍可生成离线图文。
- 从旧版升级时，先备份旧目录再整体替换，避免旧子入口残留。数据目录、账号连接配置与草稿私有状态保存在安装目录外。旧稿保留原版，V2.4.0 可以预览与接管回读，重新保存须完成 V3 复核。

## 选题与合集

**先看今天发生了什么。** 一条新闻可以因产业影响、技术突破或人物命运成为头条。讲清哪些事实改变了判断，读者日常使用的建议可放在后面。说「把这条新闻放头条，重做今天三篇」，主控会保留指定版位并独立核稿。

**一篇文章，两张独立封面。** 横封按 2.35∶1 展开事件，方封按 1∶1 重新取景。在同一期里，不同文章可以选择不同模式。

| 模式 | 适合什么画面 | 缩小后检查什么 |
| --- | --- | --- |
| 场景主导 `scene` | 人物、动作和关键物件足以交代事件，横方封面都不另叠大字 | 遮住微信原生标题，主体和动作仍然清楚。品牌角标、道具铭文可以保留 |
| 短标题 `short` | 数字、专名或结论对理解反差很重要，在左侧或上部排 2–8 字 | 文字可读，人物和动作没有被遮挡，横封底部留给微信标题 |

例如，谷歌相关新闻可以选用皮查伊的肖像，让人物交代企业身份，画面中的动作交代发生了什么。详见[人物封面示例](references/style-routing-matrix.md#人物封面示例)和[素材清单说明](child_skills/visual-packaging/MODULE.md)。

**先盲评问题，再盲读标题。** 开写前，先让没看过分数的评审选值得点开的题，也允许全跳过。用核实后的发现重新排序，传播吸引力和读者关联各占 30%，信源、隐私和使用权另行核验。工具还要说明相比直接做多解决了什么。

每篇按读者最想解决的一个问题选主合集。文章位置由证据和阅读价值决定。字数和图位由[七种稿型](references/editorial-v3.md)决定，次条同样可以承载完整测评。

| 读者的问题 | 推荐合集 | 边界 |
| --- | --- | --- |
| 这次到底更新了什么？ | **AI 前沿解读** | 标清支持条件和未上线部分 |
| 真的能做成吗？ | **AI 深度实测** | 有原始输入、执行记录、结果与限制 |
| 我该怎么做？ | **AI 工具与教程** | 给能复制、能照做的步骤或素材 |
| 这笔投入值不值？ | **AI 商业探索** | 核对成本、付费证据和经营风险 |
| 我的店铺该怎么处理？ | **AI 电商实战** | 以店铺任务为主，原始材料先脱敏 |

一个工具经过试跑，仍可因读者主要想复做而归教程。合集建议、声明原创和赞赏设置须按实际后台结果核对。

### 内部流程

1. [多源采集](child_skills/aihot-intake/MODULE.md)与[选题](child_skills/topic-selection/MODULE.md)先找问题。[原创实验室](child_skills/experiment-lab/MODULE.md)先定判据，再试跑。按[候选示例](references/editorial-v3.md)保留初选、查证结果、复评分和淘汰理由，再比较三个版位。
2. [核验来源](child_skills/source-verification/MODULE.md)、[隐私检查](child_skills/amazon-privacy/MODULE.md)和[写作](child_skills/writer-adapter/MODULE.md)区分作者亲测、助手实跑与官方资料。证据保留在编辑记录，文末不附信源列表。
3. [标题盲读](child_skills/headline-hook-studio/MODULE.md)先看候选和缩略图，再核首屏与主张。每篇独立制作[横方双封](child_skills/visual-packaging/MODULE.md)，实际嵌入至少两张展示不同变化的多帧 GIF。
4. [09 排版](child_skills/wechat-layout/README.md)独自生成每篇唯一的互动与关注。主控复核读者能否真正点击、复制或领取。换标题、正文、证据或图片后，重新核对审核摘要。

## 交付与验收

以下命令从**内容主控目录**运行。先用新的空目录试跑，不需要微信公众号凭据。

```sh
python -B scripts/manager.py daily --local
python -B scripts/test_demo_issue.py new-test-only
python -B scripts/manager.py preview --run --issue-dir new-test-only --out new-test-preview
```

第一行只显示执行计划。后两行产生带 `TEST_ONLY` 标记的三篇模拟稿、可点选的 `今日三篇.html`、预览包与验收记录。重复试跑请换目录。模拟稿不能提交微信或登记为正式统计。

| 检查点 | 通过后能做什么 |
| --- | --- |
| 本地预览 | 在同一列表分别打开三篇，核对图序、尾区、动图和需要修订的地方 |
| 编辑审核 | 三篇通过当前版本的严格检查并取得授权后，可保存一条预览草稿 |
| 微信回读 | 对照同一草稿标识核对标题、署名、摘要、正文、封面、链接、图序和 GIF 转码 |
| 真机验收 | 逐张记录封面裁切和 GIF 播放证据。更换素材后对应旧证据失效 |

真实稿件按[调度表](references/coordinator.md)与[编辑记录](references/editorial-v3.md)准备。三篇目录为 `lead`、`support_1`、`support_2`。保留各自的正文、清单、素材、独立审核和预览。遇到人工改稿、标识失效或写入结果不明，按[交接规则](references/issue-contract.md)核查，避免新建重复草稿。

## 复盘

将微信导出的报表放入当前账号的专用数据目录。主控只向用户返回有证据的发现、限制和下一步建议。没有真实报表时照常独立选题；明确要求以历史表现为前提的任务会在材料不足时暂停。

- [导入与去重](../cyber-motuo-analytics/references/import.md)按文章、账号趋势和用户增长分别处理。保留空值，不把多个累计快照相加。
- [选题反馈](references/feedback-loop-rubric.md)按同专栏、同版位、同统计日龄比较。自然日累计不推算为精确的 48 小时数据。

## 本地回归

从仓库根目录运行以下四组测试。CI 另外渲染旧版示例并验证 V3 模拟稿禁止上线。

```sh
python -B -m unittest discover -s skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts
python -B -m unittest discover -s skills/cyber-motuo-content-pipeline/scripts
python -B -m unittest discover -s skills/cyber-motuo-wechat-operator/tests
python -B -m unittest discover -s skills/cyber-motuo-analytics/tests
```
