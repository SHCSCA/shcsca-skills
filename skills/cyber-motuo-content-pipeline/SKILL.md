---
name: cyber-motuo-content-pipeline
description: >
  赛博墨拓微信公众号内容生产主控。用于今日头条与快评、选题写作、08 配图、09 排版、准备公众号草稿或数据复盘。
---

# 赛博墨拓公众号内容生产 V2.3.3

新稿在正文输入与素材清单同步 `pipeline_version="2.3.3"`，按[V2.3.3升级说明](references/v2.3.3-upgrade.md)启用配图混排、至少 2 张 GIF（无 0 GIF 豁免）、无图注正文、两段固定关注尾区与自包含双封预览。

这是调度入口。选题、核验、写作、配图和排版分别读取下表所列模块。工具未发现内部模块时直接读文件，并在交付记录中标明实际执行的阶段。使用示例见[用户指南](README.md)。

## 内容与运行方式

选题覆盖三大内容支柱：工作流与工具实测、AI 大事件与新产品的人话解读、一人公司与 AI 实战变现（涵盖轻量化 AI 玩法、AI 加电商、AI 独立开发与小游戏实战）。涉及亚马逊、跨境电商或独立开发/小游戏实战时，均须核查隐私并严禁泄露真实商品标识、私有密钥、未公开源码路径与真实经营流水。品牌以真实实践、清楚表达和独立判断为主。

| 模式 | 交付 |
| --- | --- |
| 默认 `standard_tiered` | 1 篇深度头条（`deep_feature`，3,000–4,500 字），可加 0–1 篇快评（`quick_take`，1,200–1,800 字）。 |

采用 `Asia/Shanghai`。资讯优先取过去 24 小时，材料不足时扩到 7 天。以实有证据决定篇数和稿型。

## 依赖加载

G0 前完整读取 [AIHOT Skill](../aihot/SKILL.md)。该目录随附上游 `LICENSE` 与 `agents/openai.yaml`。

仓库路径不可用时，按已安装技能名称定位 AIHOT 和 Khazix Writer，读取同名文件。Writer Gate 的 source_files 使用仓库相对路径作为已读文件标识，实际读取路径另记入交付证明。

G4 前完整读取 [Khazix Writer](../khazix-writer/SKILL.md)、[创作方法](../khazix-writer/references/content_methodology.md)、[风格示例](../khazix-writer/references/style_examples.md)和[赛博墨拓标杆范例](child_skills/writer-adapter/references/cyber-motuo-gold-samples.md)。把实际读取的文件路径写入交付证明。必需文件读不到时阻断对应关卡。Writer Adapter 负责品牌适配，保留 Khazix Writer 的原型、叙事方法与四层自检。

## 关卡与交接

| 关卡 | 内部执行模块 | 主要输出与继续条件 |
| --- | --- | --- |
| G0 采集 | [AIHOT 采集](child_skills/aihot-intake/SKILL.md) | 按 `/api/v1/agent` 尝试至少三条不同 GET 路径，至少一条返回真实条目。记录 ID、链接、收录时间、原始发布时间、来源与摘要。全失败时停止选题与写作。 |
| G0.5 一手素材 | [一手素材](child_skills/first-party-input/SKILL.md) | 优先使用真实操作、录屏、报错与结果。博主亲测标 L1，公开原始资料标 L2。 |
| G1 选题 | [03 选题](child_skills/topic-selection/SKILL.md) | HKR 先于六维评分。每个支柱最多 10 个候选，自主选择符合证据的稿件，确定档位、原型、主线、读者收获和 [封面主备套系及正文配图方向](references/style-routing-matrix.md)。 |
| G2 核验 | [原始信源](child_skills/source-verification/SKILL.md) | 追溯公告、论文、原始演示或当事方。记录事实、数据、状态、时间及素材使用条件。区分收录、发布与事件发生时间。 |
| G3 隐私 | [亚马逊隐私](child_skills/amazon-privacy/SKILL.md) | 涉及亚马逊、跨境电商、用户工作经验或商品运营时强制启动；独立开发与小游戏实战同步核查私有密钥、未公开源码路径与真实经营流水。写作前、图做完后和排版交付前分别复核。 |
| G4 写作 | [写作适配](child_skills/writer-adapter/SKILL.md) | 按原型和档位完成正文，保留自然转场、短段与稳定段落 ID。快评围绕一个判断。工具、体验和方法论稿准备速览与3–4个两行标题，故事稿按悬念组织。 |
| G5 质检 | [编辑质检](child_skills/editorial-qa/SKILL.md) | 正文 L1 扫描清零，完成L1–L4、事实、版权、逻辑、品牌和隐私检查，工具及新品稿含独立局限节。按具体问题返工。 |
| G5.5 标题 | [首屏与标题](child_skills/headline-hook-studio/SKILL.md) | 定稿后交 3 个主力标题、2 个跨风格备选。用正文核实标题承诺，定稿含互动问题与关注文案；无配套资料的快评允许关键词留空，仅留互动与关注卡。改正文后复过 G5。 |
| G6 配图 | [08 封面与正文](child_skills/visual-packaging/SKILL.md) | 按题材、原型和证据选图。分别设计横封、方封，按微信列表尺寸验收。正文按段落任务混排，交付素材、逐图登记表及 `asset-manifest.json`。 |
| G7 排版 | [09 微信图文](child_skills/wechat-layout/SKILL.md) | 按段落锚点生成 HTML、移动端预览和校验报告。保留成稿结构，生成固定两段关注尾区，检查混排、实际图数、素材及手机验收。 |
| G8 草稿 | [微信草稿](child_skills/wechat-draft/SKILL.md) | 用户明确确认当篇且官方授权通道可用时保存并回读。无授权通道时输出 `YYYY-MM-DD_微信草稿可复制与归档包.md` 并合入交付 ZIP，如实标注未写入。发布由人工执行。 |
| G9 归档 | [内容归档](child_skills/content-archive/SKILL.md) | 腾讯文档「公众号内容资产库」写入后回读。失败时交 Markdown 记录并标记待写入。 |
| G10 复盘 | [发文数据](child_skills/performance-review/SKILL.md) | 实际发文满 48 小时回填可读数据。每 14 天或累计发 10–14 篇时复盘并反馈选题。 |

## 核验边界

- **信源与权利**。AIHOT 的 MIT 许可只覆盖随附 Skill 文件。面向外部的商业产品、收费服务、客户交付、数据转售、公开镜像或批量公开再分发等用途，先核对使用规则及所需书面授权。授权未确认时可做内部研究。对外商业稿以有权使用的独立原始来源重新核验，或先取得授权。公开网页转述不得计作 AIHOT 采集结果。第三方图、视频和论文素材要单独记录使用条件。
- **一手材料**。第一人称只写有证据的真实体验。使用公告、研究或官方演示时清楚标注来源，保留限制，避免借用卡兹克本人的经历、用词或独特故事。审查截图、GIF、图注、alt 与文件名，避免公开真实商品标识和经营数据。
- **封面与 GIF**。封面按题材选 C1–C5，在左侧或上部叠 2–8 字。横封用全宽安排主体与文字，方封独立构图。横封底部压暗留给微信标题。V2.3.3 新稿每篇从实际正文清单统计至少 2 张 GIF，不设 0 GIF 豁免，按独立动态内容增加，手机预览核对完整播放。
- **排版与外部写入**。按原段落和图片锚点排版。方法论条目保留在正文，按 G4 稿型规则使用叙事标题。正文图片与 GIF 下方不渲染灰色图注文字，结尾固定互动与关注卡，来源与说明仅记录在研究资料和清单。保护正文段落及图片次序。微信后台访问受阻时走获得授权的正式通道或交本地稿。代码通过、手机真机验收、草稿回读和归档回读分别记录。

## 交付记录

使用[每日生产记录](references/daily-run-template.md)和[单篇文章记录](references/article-record-template.md)。记录采集路径、授权及失败项，选题评分、原型、分档和标题，Writer 读取与 L1–L4 结果，08混排比例、逐图清单和手机实播，09 的 HTML、预览和校验报告，以及草稿 ID、写入结果和归档回读。遇到无法核验的步骤，记录待审核、待授权、待写入、失败或待微信端验收。需要回填数据时按[复盘口径](references/feedback-loop-rubric.md)。
