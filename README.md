# shcsca-skills

> 面向跨境电商运营、内容生产、市场研究和工程协作的 Agent Skills 合集。

[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-111827)](https://agentskills.io)
[![Skills](https://img.shields.io/badge/skills-curated%20%2B%20original-2563eb)](#skills-%E9%80%9F%E6%9F%A5)
[![Amazon Ops](https://img.shields.io/badge/Amazon%20Ops-ready-16a34a)](#%E8%B7%A8%E5%A2%83%E7%94%B5%E5%95%86-skills)

本仓库把可复用的业务方法论沉淀成 Skills：让 AI 不只是回答问题，而是按固定流程完成调研、判断、写作、需求拆解和工程协作。

## 适合谁

| 角色 | 能解决的问题 |
|---|---|
| Amazon 卖家 / 跨境运营 | 广告架构、CPC 与成本利润模型、图片需求稿、功能需求验证、竞品拆解、Listing 转化判断 |
| 市场研究人员 | 公司、概念、赛道、竞品的横纵向深度研究 |
| 内容创作者 | 长文写作、风格约束、反空话表达 |
| 工程团队 | TDD、调试、需求拷问、Issue 拆解、架构改进 |
| AI Agent 用户 | 把团队经验变成可重复调用的工作流 |

## 快速开始

### 让 AI 自动安装

在支持 Skills 的 AI 工具里发送：

```text
帮我安装 <skill-name>，来源仓库 SHCSCA/shcsca-skills，直接装到当前工作区
```

### 手动安装

```bash
git clone https://github.com/SHCSCA/shcsca-skills.git
cd shcsca-skills

# 复制单个 skill 到你的 skills 目录
cp -r skills/<skill-name> ~/.openclaw/skills/
```

如果你的工具使用其他目录，把最后一行替换成对应的 Skills 目录即可。

## Skills 速查

| Skill | 类型 | 适用场景 |
|---|---|---|
| `amz-ad-architecture` | 自建 | Amazon 中文广告架构、预算分配、CPC/成本利润联动、指标解释、否词与 7 天优化规则 |
| `amz-create-image` | 自建 · v8 | Amazon 主图 / 副图 / 高级 A+ 简版美工需求稿，支持功能轮播与场景轮播 |
| `amz-market-research-orchestrated` | 自建 · 可执行 v2 | Amazon / 电商市场深度调研主控，使用 Sorftime MCP + Firecrawl 生成可审计静态站点三报告 |
| `zach-feature-demand-validator` | 自建 | 用 Review、关键词、社区证据判断功能点是不是真需求 |
| `hv-analysis` | khazix | 横向竞品 + 纵向演变的深度调研报告 |
| `khazix-writer` | khazix | 模拟“有见识的普通人”写长文，拒绝空洞套话 |
| `cyber-motuo-content-pipeline` | 自建 · 主控 | 每日三篇公众号长文生产：AIHOT、HKR+六维选题、Khazix Writer四层质检、08视觉、09排版、草稿与归档 |
| `aihot` | 上游 Skill · 随仓库提供 | 通过AIHOT官方只读接口查询最新资讯、热点、日报和主题动态 |
| `neat-freak` | khazix | 任务结束后同步项目文档、Agent 记忆和 README |
| `mattpocock/*` | mattpocock | 工程协作 Skills：TDD、诊断、需求拷问、Issue 拆解等 |

## AI 公众号内容生产

### `cyber-motuo-content-pipeline`

每日三篇公众号长文生产主控，固定覆盖 AI 前沿、AI + 电商、AI 商业探索。流程包含 AIHOT Skill真实采集、HKR选题门槛、六维评分、文章原型和标题策划、原始信源核验、亚马逊信息匿名化、强制加载Khazix Writer、L1–L4四层自检、08叙事视觉生产、09保留长文节奏的图文排版、微信公众号草稿和腾讯文档归档。标准长文通常4000–8000字；不够深度时换题或标记短稿例外，不凑字数。

主控目录内的 `child_skills/` 包含十个内部模块：01 AIHOT采集、03 选题策划、02 事实核验、04 亚马逊隐私、05 写作适配、06 编辑质检、08 视觉生产、09 微信图文排版、10 草稿保存、11 内容归档。它们是该主控的内部模块，不作为同级顶层 Skill 单独安装。

核心Skills已随仓库提供：
- `khazix-writer`：`skills/khazix-writer/`，写作前必须读取SKILL.md、content_methodology.md、style_examples.md三个文件并执行L1–L4自检。未加载不得回退通用写作。
- `aihot`：`skills/aihot/`，包含上游SKILL.md、MIT LICENSE和agents/openai.yaml。AIHOT服务、数据及第三方原文不因Skill文件MIT许可而自动获得商业使用授权；请遵守[AIHOT公开使用规则](https://aihot.news/terms)。
- 微信草稿与腾讯文档写入：需要对应官方授权接口或MCP/连接器；未连接时只生成可复制稿件，不声称写入成功。

安装主控：
```bash
cp -r skills/cyber-motuo-content-pipeline ~/.agents/skills/
```

Windows PowerShell：
```powershell
Copy-Item -Recurse skills/cyber-motuo-content-pipeline "$HOME/.agents/skills/"
```

## 跨境电商 Skills

### `amz-ad-architecture`

Amazon 中文广告架构与可执行 Excel 投放表 Skill。它根据产品资料、关键词/竞品数据、售价、成本、预算和阶段目标，建立带公式的广告活动结构，并用盈亏平衡 CPA/ACOS 约束理论最高 CPC，而不是只给一张静态关键词表。

每份广告架构默认使用中文活动命名，并强制包含：

| 工作表 | 作用 |
|---|---|
| `广告架构总览` | 汇总活动职责、预算、竞价策略、广告位、风险与调整逻辑 |
| `CPC参数模型` | 用目标 CPA、盈亏平衡 CPA、预期 CVR、预算和广告位加价计算理论最高 CPC 与竞价压力 |
| `成本利润模型` | 按 SKU 计算广告前贡献利润、盈亏平衡 ACOS/CPA 和安全差额，并回传 CPC 模型 |
| `指标名词解释` | 解释目标 CPA、CPC 压力、广告位加价、位置后最高竞价等指标的公式与操作口径 |
| `否词与流量隔离` | 管理否定精准、否定词组、品牌/ASIN 排除和活动间流量路由 |
| `7天优化规则` | 规定新品前 7 天的加价、降价、迁词、否词和预算转移条件 |
| `数据来源与公式` | 记录市场 CPC、购买率/CVR、CPA、ACOS 与关键公式的数据口径 |

精准、词组、自动、广泛和商品投放等活动明细表按实际需求增加；用户指定活动数量或总预算时，不擅自扩充结构。

示例触发：

```text
/amz-ad-architecture 为 U08 设计一个 $40/天的自动、词组、精准三活动广告架构
```

### `amz-market-research-orchestrated`（可执行 v2）

Amazon / 电商市场调研主控 Skill，用 Sorftime MCP 做主数据源，Firecrawl 做公开网页补充，生成带数据血缘、方法链、清洗去重和交互式静态站点交付规范的市场研究报告。

v2 已内置最小可执行流程，不再依赖未随仓库提供的外部 orchestrator。`amz-market-research-orchestrated` 是唯一对外触发入口；市场深度、生命周期、需求断层和 critic 都是它目录内的 `child_skills/` 模块，不作为同级 skill 单独安装或触发。

默认输出 `HTML + Markdown + Data Pack`，其中 HTML 是离线可打开的静态站点包，不是 Markdown 套壳：`output/html_reports/` 内含入口页、三份子报告和共享 `assets/report.css`、`assets/report.js`、`assets/report-data.json`；`output/report.html` 只保留为兼容入口。主控先生成唯一 `data/normalized/normalized_data_pack.json`，完成全局清洗、去重、中文映射和质量评分，再由内部报告模块按只读数据口径生成各自报告。`validate_market_research_deliverables.py` 校验数据血缘、方法链、静态站点资产、HTML 深度、交互声明和关键质量规则。

当前标准化报告模板已固定为四页静态站点：

| 文件 | 用途 |
|---|---|
| `output/html_reports/report.html` | PC 决策驾驶舱：核心判断、可用结论、阻断项、数据完整度、三份报告入口 |
| `output/html_reports/market-depth-report.html` | 市场深度页：COSMO + Alexa 15 标签、竞品全景、VOC、TikTok、1688 供应链诊断 |
| `output/html_reports/lifecycle-strategy-report.html` | 生命周期页：真实 SKU 候选池、推荐 SKU、拓品生态、Bundle 和阶段路线 |
| `output/html_reports/demand-gap-report.html` | 需求断层页：正负评论分栏、中文洞察、未满足点和可执行动作 |

模板采用“完整模板诊断模式”：章节、卡片、图表容器和表格槽位保持稳定；当竞品池、1688 供应链、评论或 TikTok 信号未达可决策门槛时，客户页显示中文诊断和补采动作，不生成伪结论。

内部模块职责：

| 模块 | 职责 |
|---|---|
| `amz-market-research-orchestrated` | 主控：确认、采集、全局清洗去重、质量评分、调度三子报告、整合交付 |
| `child_skills/market-depth-report` | 市场深度：大盘、COSMO + Alexa 15 标签、竞品、VOC、标杆打法、TikTok、1688、风险行动 |
| `child_skills/lifecycle-strategy-report` | 生命周期：SKU 候选池、推荐 SKU、Bundle、30/60/90 路线图、风险矩阵 |
| `child_skills/demand-gap-report` | 需求断层：Pain/Joy、KANO × JTBD、用户原声、未满足点和优先级 |
| `child_skills/market-research-critic` | 证据强度、结论一致性、数据门禁和客户安全语义评审 |

计划覆盖的调研任务：

| 任务 | 目标 |
|---|---|
| 新市场 / 新品类进入 | 判断是否值得进入，以及切入点在哪里 |
| 产品迭代 | 从 Review、VOC、竞品差异中提炼优化方向 |
| 细分市场发现 | 找新人群、场景、价格带和未满足需求 |
| 竞品差异化 | 找功能、定位、价格和内容表达上的机会 |
| TikTok / VOC 洞察 | 用 TikTok Shop、评论、公开网页和内容信号辅助判断真实需求 |
| 1688 供应链验证 | 用 1688 相似货源判断采购成本带、同款供给和可复制风险 |

v2 主要数据源：

| 数据层 | 工具 |
|---|---|
| Amazon 商品 / 关键词 / 类目 / 评论 / 趋势 | Sorftime MCP |
| TikTok Shop 商品 / 趋势 / 视频 / 达人 | Sorftime MCP |
| 1688 相似货源和采购成本代理 | Sorftime MCP |
| 行业报告 / 品牌站 / 测评 / 法规 / 召回 | Firecrawl MCP |

质量门禁：

| 门禁 | 规则 |
|---|---|
| 竞品池 | 有效竞品不足标准门槛时，不输出完整市场结论，改为补采诊断 |
| 相关性 | 非当前研究对象的产品、关键词、评论和供应记录不得进入客户 view model |
| 1688 供应链 | 去重有效报价、标题/链接覆盖率、赛道匹配和价格分布同时达标后才允许毛利率测算 |
| COSMO + Alexa 15 标签 | 15 类关系必须全部存在；客户页展示中文标签、证据覆盖、置信度、业务解释和 Listing / QA / 广告动作 |
| 竞品图片 | 有 Amazon 图片 URL 时渲染竞品图；URL 运行时失败时保留稳定图片框并静默兜底，不展示“图片加载失败”类客户文案 |
| 生命周期优先级 | SKU 候选池按数量自适应：`<=8` 为紧凑评分卡，`9-20` 为完整横向榜，`>20` 为 Top 15 + 完整候选池 |
| 客户安全 | 客户 HTML 禁止展示 `source_id`、`provider`、`raw_path`、技术错误和占位字段 |

常用验证命令：

```bash
python -m unittest discover -s skills/amz-market-research-orchestrated/scripts -p "test_*.py" -v
npm run test:amz-browser
python skills/amz-market-research-orchestrated/scripts/validate_market_research_deliverables.py --dir reports/<report_dir>
python skills/amz-market-research-orchestrated/scripts/run_visual_parity_audit.py --dir reports/<report_dir>
python skills/amz-market-research-orchestrated/scripts/run_acceptance_proof.py --dir reports/<report_dir> --depth standard
python skills/amz-market-research-orchestrated/scripts/run_acceptance_proof.py --dir reports/<report_dir> --depth deep --reference-visual --download-root C:\Users\wz\Downloads\downloadpage
```

验收口径：

| 场景 | 期望结果 |
|---|---|
| 完整验收样本 | `acceptance_proof.json` 中 `overall_pass=true`、`delivery_mode=full_acceptance`、`full_acceptance_pass=true` |
| 真实数据不达门槛样本 | 保留四页完整模板并输出中文诊断；`overall_pass=false`、`delivery_mode=diagnostic_delivery`、`diagnostic_delivery_pass=true` |
| PC 视觉审计 | `run_visual_parity_audit.py` 通过；外部图片 400/403/404 可过滤，但 JavaScript/pageerror、布局溢出、缺组件仍失败 |

### `amz-create-image`

Amazon 主图、副图、普通 A+ 与高级 A+ 简版视觉需求稿 Skill。

运营分析仍会覆盖产品定位、关键词意图、Review/VOC、竞品、A9/COSMO/Rufus 和合规风险，但交给摄影师/美工的 Excel 不再堆十几张分析 Sheet：

| 阶段 | 默认交付 |
|---|---|
| 主图/副图 | `主图副图` 1张工作表，默认1张主图＋7张副图 |
| A+ | 在原文件增加 `A+需求`，最终共2张工作表 |
| 高级 A+ | 默认5模块，支持功能轮播2–5帧、场景轮播2–6帧 |

两张表均采用六列执行卡片：编号、适用范围、画面要求、英文文案、参考图、备注/禁用。参考图直接嵌入对应行，不使用路径或 WPS `DISPIMG`。

高级 A+ 对需要双端素材的模块分别规划桌面 `1464 × 600` 与手机 `600 × 450`，并按 Amazon 原生字段控制导航、标题和正文字符数。

内置模板：`skills/amz-create-image/templates/amz-create-image_workbook.xlsx`

示例触发：

```text
/amz-create-image 帮我做一个带功能轮播和场景轮播的高级 A+ 简版需求稿
```

### `zach-feature-demand-validator`

用于判断“这个功能点到底是不是用户真的在意”。

它把需求验证拆成三类证据：

| 信号 | 看什么 |
|---|---|
| Review 信号 | 用户是否主动提到、抱怨缺失、因为它退货或差评 |
| 关键词信号 | 用户是否搜索这个功能或相关痛点 |
| 社区信号 | Reddit、Quora 等社区是否反复讨论同类需求 |

适合用于微创新立项、卖点筛选、竞品功能判断和产品路线取舍。

```text
/zach-feature-demand-validator 帮我验证 air fryer 的 steam 功能在美国站是不是真需求
```

## 公众号09排版工具

排版模块目录：`skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/`。09默认不增加报告式小标题、品牌横条或重复标题，保留Khazix Writer的短段落、独立短句和连续叙事；只有方法论编号条目或明确批准的例外允许结构标题。运行 `scripts/render_wechat_article.py` 生成公众号HTML和移动端预览，再运行 `scripts/validate_wechat_layout.py` 检查Writer加载证明、L1–L4、字数、正文锚点、视觉数量、素材映射、来源、GIF和占位状态。真实微信编辑器/手机验收仍需单独完成。

## 研究与写作 Skills

### `hv-analysis`

横纵分析法调研 Skill：

| 方向 | 作用 |
|---|---|
| 纵向 | 追踪对象从诞生到当下的完整演变 |
| 横向 | 对比同一时期的主要竞品、替代方案和关键玩家 |
| 交汇判断 | 在时间线和竞争格局中形成结论 |

适合调研公司、概念、赛道、竞品和写作前的系统素材准备。

### `khazix-writer`

长文写作 Skill，目标是写出“有见识的普通人在认真聊一件打动他的事”。

它会主动避开空泛表达，比如“赋能、抓手、闭环”“首先其次最后”“在当今 AI 快速发展的时代”等模板味文字，并通过结构、节奏、内容和文字四层自检提升文章质感。

## 工作流与工程 Skills

### `neat-freak`

任务完成后的同步 Skill，关注三层收尾：

| 层级 | 同步内容 |
|---|---|
| 项目文档 | `CLAUDE.md`、`AGENTS.md`、`docs/` |
| Agent 记忆 | 跨会话需要保留的项目事实和流程 |
| 项目 README | 给团队成员看的最新使用说明 |

触发方式：`/neat`、`整理一下`、`同步一下`、`sync up`。本仓库当前没有独立 `docs/` 目录，收尾时优先同步根 `README.md`、项目根 `AGENTS.md` 和各 skill 的 `SKILL.md` / `references/`。

### `mattpocock/*`

来源：[mattpocock/skills](https://github.com/mattpocock/skills)，偏工程协作和软件开发工作流。

| 分类 | Skills |
|---|---|
| 工程 | `diagnose`、`grill-with-docs`、`triage`、`improve-codebase-architecture`、`setup-matt-pocock-skills`、`tdd`、`to-issues`、`to-prd`、`zoom-out` |
| 生产力 | `caveman`、`grill-me`、`write-a-skill` |
| 工具 | `git-guardrails-claude-code`、`setup-pre-commit`、`scaffold-exercises`、`migrate-to-shoehorn` |
| 个人 / 废弃 | `edit-article`、`obsidian-vault`、`design-an-interface`、`qa`、`request-refactor-plan`、`ubiquitous-language` |

## 仓库结构

```text
shcsca-skills/
├── README.md
├── AGENTS.md
└── skills/
    ├── amz-ad-architecture/               # 自建 · Amazon 中文广告架构、成本利润与 CPC 联动
    │   ├── SKILL.md
    │   ├── agents/
    │   └── references/
    ├── amz-create-image/                  # 自建 · Amazon 图片需求稿
    │   ├── SKILL.md
    │   ├── agents/
    │   ├── assets/
    │   ├── references/
    │   └── templates/
    ├── amz-market-research-orchestrated/  # 自建 · 可执行 v2 · Amazon 市场研究总控
    │   ├── child_skills/                  # 内部报告模块和 critic，不作为同级 skill 暴露
    │   ├── references/
    │   ├── scripts/
    │   └── assets/
    ├── zach-feature-demand-validator/     # 自建 · 功能需求验证
    ├── aihot/                             # 上游 · AIHOT Agent Skill（MIT仅覆盖Skill文件）
    ├── hv-analysis/                       # khazix · 横纵分析法
    ├── khazix-writer/                     # khazix · 长文写作
    ├── neat-freak/                        # khazix · 任务收尾同步
    └── mattpocock/                        # mattpocock · 工程开发系列
        ├── engineering/
        ├── productivity/
        ├── misc/
        ├── personal/
        └── deprecated/
```

## 维护原则

| 原则 | 说明 |
|---|---|
| 可直接使用 | 每个 Skill 尽量保留完整 `SKILL.md`、必要 references 和模板 |
| 业务优先 | 自建 Skills 聚焦跨境电商、Amazon 运营、AI 工作流 |
| 渐进披露 | 大块规则放入 `references/`，主 `SKILL.md` 保持可读 |
| 不空谈 | Skill 应该沉淀流程、检查表、交付物规范，而不只是提示词 |

## 致谢

本仓库整理和引用了以下优质来源：

| 来源 | 作者 / 说明 |
|---|---|
| [KKKKhazix/khazix-skills](https://github.com/KKKKhazix/khazix-skills) | 数字生命卡兹克 |
| [mattpocock/skills](https://github.com/mattpocock/skills) | Matt Pocock |
| 自建 Skills | SHCSCA 跨境电商和 AI 工作流实践 |

欢迎提交 Issue 或 PR 推荐新的优质 Skills。
