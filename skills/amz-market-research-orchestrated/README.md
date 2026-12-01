# Amazon 市场调研

`amz-market-research-orchestrated` 用于选品、进入新市场、竞品差异化和产品迭代。它把市场、生命周期和用户需求三份研究汇成一个可离线打开的交付包。

[执行规范](SKILL.md) · [数据深度](references/research-scope-menu.md) · [验收场景](references/acceptance-scenarios.md) · [返回 Skill 目录](../../README.md#父级-skills)

## 快速开始

```text
请调研美国 Amazon 的智能户外壁灯，目标是判断新品进入机会。
用标准深度，重点看竞品价格带、评论需求和供应成本。
```

完整调研先确认研究对象、主要决策、目标市场、数据深度、输出方向和约束。Sorftime MCP 提供 Amazon、TikTok Shop 和 1688 数据，Firecrawl 补充公开网页。工具与字段见[数据源映射](references/sorftime-firecrawl-tool-map.md)。

## 内部模块与交付

主控统一采集、清洗去重和质量评分，然后将同一份只读数据包交给内部模块。

| 内部模块 | 回答的问题 | 对应输出 |
| --- | --- | --- |
| [市场深度](child_skills/market-depth-report/SKILL.md) | 谁在竞争、需求从哪来、有哪些切入点 | `output/html_reports/market-depth-report.html` |
| [生命周期策略](child_skills/lifecycle-strategy-report/SKILL.md) | 推荐哪些 SKU，如何安排拓品、组合和阶段路线 | `output/html_reports/lifecycle-strategy-report.html` |
| [需求断层](child_skills/demand-gap-report/SKILL.md) | 用户遇到哪些痛点，优先解决什么 | `output/html_reports/demand-gap-report.html` |
| [评审](child_skills/market-research-critic/SKILL.md) | 数据与结论是否一致，哪些问题需要返工 | 评审和差量修正记录 |

从 `output/html_reports/report.html` 打开总览。交付时保留整个 `html_reports/` 目录及共享资产。Markdown 稿用于编辑与审计，`data/normalized/normalized_data_pack.json` 保留证据口径。结构详见[数据包契约](references/data-pack-contract.md)。

## 完整交付与诊断交付

| 状态 | 使用方式 | 验收记录 |
| --- | --- | --- |
| 完整交付 | 核心数据、评审和排版通过，可使用报告结论 | `delivery_mode=full_acceptance`，`overall_pass=true`，`full_acceptance_pass=true` |
| 诊断交付 | 完整模板显示数据缺口与补采动作，未达门槛的结论保持阻断 | `delivery_mode=diagnostic_delivery`，`diagnostic_delivery_pass=true`，`overall_pass=false`，`full_acceptance_pass=false` |

供应链数据不足时按实际证据处理利润结论。COSMO 标签、竞品图片、SKU 候选和客户可见字段的具体约束见[报告设计规范](references/html-report-design-contract.md)及[模板检查表](references/html-template-parity-checklist.md)。

## 维护与验证

在仓库根目录运行：

```bash
python -m unittest discover -s skills/amz-market-research-orchestrated/scripts -p "test_*.py" -v
npm run test:amz-browser
```

浏览器测试需要仓库的 Node 依赖和 Playwright 浏览器运行环境。对某次调研执行交付校验、视觉核对与整体验收时，参见[脚本指南](scripts/README.md)。无真实数据的测试结果作为工具验证记录。
