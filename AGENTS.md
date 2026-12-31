# AGENTS.md

## 仓库与文档

- 使用 `rg` 和 `rg --files` 搜索。临时文件、测试输出和生成的报告留在本地，除非用户要求提交。
- 根 [README](README.md) 面向用户，只列可安装的父 Skill。内部模块只在父 Skill 下说明；它们随父目录分发。
- `SKILL.md` 维护 Agent 执行规则，同目录 README 说明使用、输入和交付。细节优先放在所属 Skill 的 `references/`、`scripts/` 或 `templates/`，由入口链接。保留上游资料的来源与许可。

## 维护入口

| 父 Skill | 维护时优先核对 |
| --- | --- |
| [赛博墨拓公众号主控](skills/cyber-motuo-content-pipeline/README.md) | 检查三目录联动、五个正式合集、标题证据、每篇双封与至少 2 张正文 GIF、唯一尾区及同一草稿的回读。写入须有授权，公开发表由用户决定。 |
| [Amazon 竞品动作与效果](skills/amz-competitor-workbench/README.md) | 核对动作日期、竞品与本品身份、前后相同天数和订单归属，保留原判断及盲测隔离。 |
| [Amazon 市场调研](skills/amz-market-research-orchestrated/README.md) | 主控统一调度。客户版按唯一清洗数据包和对应模板生成。完整交付与诊断交付使用不同验收状态。 |
| [Amazon 广告架构](skills/amz-ad-architecture/SKILL.md) | 七张基础工作表的功能、CPC 与成本口径、总预算及来源公式。 |
| [Amazon 商品视觉需求稿](skills/amz-create-image/README.md) | 主图副图和 A+ 两阶段工作表、参考图可用性及高级 A+ 轮播布局。 |

## 验证

- 公众号改动按[父 Skill 的本地验证入口](skills/cyber-motuo-content-pipeline/README.md#交付与验收)运行四组离线测试和两个示例。旧版演示保持 `writer_gate_passed=false` 与 `wechat_ready=false`。V3 合成三篇保留 `TEST_ONLY` 标记，必须拒绝线上交付和正式数据登记。
- 竞品动作与效果在父 Skill 目录运行 `python -B -m unittest discover -s tests -v`。核对盲测和日常报告的商品跳转及 Excel 导出，不提交业务资料。
- 市场调研改动按[父 Skill 的验证步骤](skills/amz-market-research-orchestrated/README.md#维护与验证)运行相关测试和交付检查。完整交付要求 `overall_pass=true`、`delivery_mode=full_acceptance` 和 `full_acceptance_pass=true`。诊断交付标记 `overall_pass=false`、`delivery_mode=diagnostic_delivery` 和 `full_acceptance_pass=false`。视觉审计可单列远程图片 400/403/404，页面脚本错误、溢出和缺组件仍视为失败。
- 修改入口或移动文档后，核对父 Skill 目录、相对链接和示例命令。依赖须以实际仓库内容为准。

<!-- CODEX-OBSIDIAN-PROTOCOL:START -->
## Obsidian 项目记忆

- `project_id`: `shcsca-skills`
- 项目知识库入口：`C:\Users\wz\Documents\Obsidian Vault\20_Projects\shcsca-skills\项目主页.md`
- 默认不自动检索 Vault。只有用户明确要求查知识库、历史记录或过往决策时，才运行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Users\wz\Documents\Codex\obsidian-memory-system\scripts\get-context.ps1" -Project shcsca-skills`；普通任务不得自动运行。
- Vault 默认只读；只有用户明确要求整理或更新笔记时才允许写入。
- 本文件的 full acceptance / diagnostic delivery 边界优先；事实状态以当前 Git、代码、运行、测试和交付证据为准。Vault 是历史上下文和可重建投影，冲突时标记旧笔记可能过期。
- 自动更新只能替换一对 `CODEX-KB-CURATOR` marker 之间的内容；marker 缺失、重复、嵌套或失衡时停止并报告。
- 不得修改 marker 外的人工内容，不得写入密钥、令牌、Cookie、完整原始对话或未筛选工具输出。
- 项目链接必须使用包含 `project_id` 的限定路径，禁止生成跨项目歧义裸链接。
<!-- CODEX-OBSIDIAN-PROTOCOL:END -->
