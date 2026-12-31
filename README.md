# shcsca-skills

按任务选择入口。每个父 Skill 的指南说明安装、输入和验收方式，内部模块由父 Skill 调度。

[父级 Skills](#父级-skills) · [安装与使用](#安装与使用) · [仓库约定](#仓库约定) · [来源与许可](#来源与许可)

[![赛博墨拓离线测试](https://github.com/SHCSCA/shcsca-skills/actions/workflows/wechat-layout-tests.yml/badge.svg?branch=master)](https://github.com/SHCSCA/shcsca-skills/actions/workflows/wechat-layout-tests.yml)

## 父级 Skills

| 方向 | 可安装入口 | 适合的任务与主要交付 |
| --- | --- | --- |
| 竞品运营 | [`amz-competitor-workbench`](skills/amz-competitor-workbench/README.md) | V3.0 追踪竞品调价与活动，核对前后 3 天、7 天的排名、自然流量与本品订单，交付可导出 Excel 的离线复盘报告。 |
| 广告投放 | [`amz-ad-architecture`](skills/amz-ad-architecture/SKILL.md) | 给定产品、站点与预算，设计中文广告活动，交付带 CPC、成本利润、否词和 7 天优化规则的 Excel。 |
| 商品视觉 | [`amz-create-image`](skills/amz-create-image/README.md) | 给摄影师或美工准备主图、副图、普通 A+ 或高级 A+ 的 Excel 需求稿。 |
| 市场与选品 | [`amz-market-research-orchestrated`](skills/amz-market-research-orchestrated/README.md) | 评估市场进入、竞品与拓品机会，交付可离线打开的研究报告、Markdown 稿和数据包。 |
| 功能验证 | [`zach-feature-demand-validator`](skills/zach-feature-demand-validator/README.md) | 用评论、关键词和社区讨论验证某项功能需求，交付证据、判断和 CSV。 |
| 公众号运营 | [`cyber-motuo-content-pipeline`](skills/cyber-motuo-content-pipeline/README.md) | V3.0.3 支持指定头条、选题盲评和两种封面模式。制作一主两从，保存预览草稿，分析微信导出报表。 |
| AI 资讯 | [`aihot`](skills/aihot/SKILL.md) | 通过只读接口查询最新资讯、热点、日报和主题动态。 |
| 深度研究 | [`hv-analysis`](skills/hv-analysis/SKILL.md) | 纵向追踪演变、横向对比竞品，形成可回查的研究报告。 |
| 中文长文 | [`khazix-writer`](skills/khazix-writer/SKILL.md) | 按叙事方法完成中文长文，用四层自检校验结构、表达和内容。 |
| 项目收尾 | [`neat-freak`](skills/neat-freak/SKILL.md) | 任务完成后核对项目文档、README 和已有 Agent 记忆。 |

工程协作的上游集合另设分类索引：[工程](skills/mattpocock/engineering/README.md) · [生产力](skills/mattpocock/productivity/README.md) · [工具与配置](skills/mattpocock/misc/README.md) · [个人](skills/mattpocock/personal/README.md) · [已弃用](skills/mattpocock/deprecated/README.md)。

## 安装与使用

1. 从上表选一个 Skill，并阅读它的使用指南或 `SKILL.md`。
2. 按 Agent 工具的安装方式复制整个 Skill 目录，保留其中的脚本、模板、参考资料和内部模块。
3. 确认工具已发现该 Skill，再向它说明对象、目标和期望交付。有外部数据或写入依赖的流程，按对应指南检查连接与授权。

**安装示例**

```text
请从 SHCSCA/shcsca-skills 安装赛博墨拓公众号主控。
按主控 README 同步配套目录与 Python 依赖，运行离线样例，不连接真实公众号。
```

手动安装时，从 [仓库](https://github.com/SHCSCA/shcsca-skills) 下载源码或使用 `git clone https://github.com/SHCSCA/shcsca-skills.git`。例如，把 `skills/amz-ad-architecture/` 整个复制到工具配置的 Skills 目录。

### 亚马逊竞品动作与效果 V3.0

可以直接说「这是我的子 ASIN 和几款竞品链接，帮我看看谁在降价，三天和七天后效果怎样，我要不要跟」。请保留整个 [Skill 目录](skills/amz-competitor-workbench/README.md)。报告按商品展示，下一次分析可接着核对原判断。真实店铺数据请在本地保存。

### 赛博墨拓 V3.0.3

可以直接说「把这条科技新闻放头条，另外两篇重新选，先给我看列表」。主控会保留指定位次，核实事件和影响，再让其余候选竞争两个次条。若头条证据不足，主控会说明缺口，保留该版位。

封面可以让人物、动作和道具讲清事件，也可以用 2–8 字突出关键数字或反差。横封和方封分别构图。详见[主控使用指南](skills/cyber-motuo-content-pipeline/README.md)中的选题、封面与交付说明。

**安装提示**　安装时请按[安装与依赖](skills/cyber-motuo-content-pipeline/README.md#安装与依赖)保留同级配套目录，使用 AIHOT 渠道时再安装 `aihot`。首次使用可先[离线试跑](skills/cyber-motuo-content-pipeline/README.md#交付与验收)，不需要账号凭据。

## 仓库约定

| 位置 | 用途 |
| --- | --- |
| `README.md` | 用户入口，用于选型、安装和查找指南。 |
| [`AGENTS.md`](AGENTS.md) | 维护规则与验证入口。 |
| `skills/<父级 Skill>/SKILL.md` | Agent 执行入口。同目录的用户指南解释输入、输出与使用方式。 |
| `references/`、`templates/`、`scripts/` | 随所属 Skill 一并交付的规则、模板和工具。 |

调研与公众号等主控 Skill 的内部模块由父 Skill 调度。模块清单和交接规则集中在对应父 Skill 的指南里。

## 来源与许可

- 自建业务流程由 SHCSCA 维护。改进可以通过 GitHub Issue 或 PR 提交。
- 横纵分析、中文长文和项目收尾来源于 [KKKKhazix/khazix-skills](https://github.com/KKKKhazix/khazix-skills)；工程协作集合来源于 [mattpocock/skills](https://github.com/mattpocock/skills)。
- [AIHOT Skill 的 MIT 许可](skills/aihot/LICENSE)适用于随仓库提供的 Skill 文件。服务、数据和第三方原文按各自适用的[使用规则](https://aihot.news/terms)处理。
