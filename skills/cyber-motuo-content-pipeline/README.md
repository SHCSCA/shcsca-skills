# 赛博墨拓公众号内容生产 V2.3.1

`cyber-motuo-content-pipeline` 是从选题到复盘的公众号主控 Skill。常用题材是工作流与工具实测、AI 大事件解读、轻量化 AI 玩法。AI 加电商适合作为专题，涉及实际业务信息时按隐私规则核查。

[执行规范](SKILL.md) · [选题、封面与正文配图适配](references/style-routing-matrix.md) · [质量关卡](references/quality-gates.md) · [返回 Skill 目录](../../README.md#父级-skills)

新版加入品牌范例、配图混排、独立局限节与固定关注尾区。字段和迁移方式见[V2.3.1升级说明](references/v2.3.1-upgrade.md)。

## 快速开始

```text
按赛博墨拓流程做今天的头条和快评。
优先使用我给过的工具实测记录，缺少亲测的选题按公开资料拆解。
输出可预览的完整图文稿和配图验收记录。
```

| 稿型 | 使用条件 | 正文字数 | 正文图位 |
| --- | --- | ---: | ---: |
| 深度头条 `deep_feature` | 默认择优准备 1 篇 | 3,000–4,500 | 10–15 |
| 快评 `quick_take` | 有清楚判断和足够证据时加 0–1 篇 | 1,200–1,800 | 4–8 |
| 长文兼容 `legacy_long` | 明确要求「今日三篇全长文」时使用 | 4,000–8,000 | 15–22 |

图数为目标区间，封面另计。每篇按证据和阅读需要排图，偏离时在素材清单说明原因。

## 安装与依赖

按[仓库安装步骤](../../README.md#安装与使用)保留这三个完整目录：`skills/cyber-motuo-content-pipeline/`、`skills/aihot/`、`skills/khazix-writer/`。执行时读取 [AIHOT 采集说明](../aihot/SKILL.md)和 [Khazix 写作规范](../khazix-writer/SKILL.md)及其两份参考文件，并加载[赛博墨拓标杆](child_skills/writer-adapter/references/cyber-motuo-gold-samples.md)。

微信草稿和腾讯文档归档使用已授权的通道。连接不可用时交付本地图文、素材和归档记录，由状态标明实际完成到哪一步。

## 工作流与内部模块

以下模块放在本目录的 `child_skills/` 内，由主控按关卡读取和调用。

| 阶段 | 内部模块 | 交接物 |
| --- | --- | --- |
| G0–G1 采集与选题 | [AIHOT 采集](child_skills/aihot-intake/SKILL.md)、[一手素材](child_skills/first-party-input/SKILL.md)、[03 选题](child_skills/topic-selection/SKILL.md) | 资讯与证据记录、稿型、原型、封面和标题主备套系 |
| G2–G3 核验 | [信源核验](child_skills/source-verification/SKILL.md)、[亚马逊隐私](child_skills/amazon-privacy/SKILL.md) | 原始证据、素材权利和适用的脱敏记录 |
| G4–G5.5 成稿 | [写作适配](child_skills/writer-adapter/SKILL.md)、[编辑质检](child_skills/editorial-qa/SKILL.md)、[标题首屏](child_skills/headline-hook-studio/SKILL.md) | 定稿与四层质检，3 个主力标题和 2 个跨风格备选 |
| G6–G7 图文制作 | [08 封面与配图](child_skills/visual-packaging/SKILL.md)、[09 微信排版](child_skills/wechat-layout/README.md) | 封面、逐图清单、正文素材、HTML、手机预览和校验报告 |
| G8–G10 草稿与复盘 | [草稿保存](child_skills/wechat-draft/SKILL.md)、[归档](child_skills/content-archive/SKILL.md)、[数据复盘](child_skills/performance-review/SKILL.md) | 草稿与归档回读，发文 48 小时数据及后续选题建议 |

## 封面与动图

- **封面**按题材选择 C1–C5 构图，横封用全宽排短标题和主体，方封独立排版，两版都检查实际显示大小。横图底部约 20%–25% 压暗，留给微信标题。文案位置、字号层级和用光实例见[九张封面样本](references/cover-sample-audit.md)。
- **正文**按文章原型优先取用合适的图种，再按段落位置配证据、解释或演示。实际图数从 `asset-manifest.json` 重算。每篇至少 1 张正文 GIF，有多个独立动作时按内容增加，并记录手机完整播放。文字卡最多占正文图位的 50%。
- **固定结尾**包含具体互动问题与品牌关注卡，资料要实际准备，文案采用已确认的交付渠道。

## 交付与验收

| 可用状态 | 如何确认 |
| --- | --- |
| 本地图文可预览 | 有 `article.wechat.html`、`preview.mobile.html`、完整素材和清单。 |
| 09 校验通过 | `layout-report.json` 通过 Writer、字数、段落和素材核对。手机裁切、GIF 实播与微信编辑器表现保留各自验收结果。 |
| 草稿已保存 | 用户确认保存当篇，授权通道成功返回草稿 ID，并回读核对。正式发布由人工完成。 |
| 已归档 | 腾讯文档写入后回读成功。实际发文满 48 小时才回填运营数据。 |

维护或复现本地校验时，使用[排版工具的验证步骤](child_skills/wechat-layout/README.md#本地验证)。记录入口见[每日生产记录](references/daily-run-template.md)和[单篇文章记录](references/article-record-template.md)。
