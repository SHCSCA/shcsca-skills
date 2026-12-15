# V3.0 编辑工作台

本表用于选题、创作和独立复查。命令从内容生产 Skill 根目录运行，使用 Python 3.10 或以上版本。编辑程序只读输入。默认输出 JSON 到标准输出，指定 `--out 文件` 时只创建新文件。不会自动批准稿件、下载原文、移动草稿或写入公众号。

## 1　把栏目、版位与篇幅分开

每篇的 `article-input.json` 与 `asset-manifest.json` 同时记录以下字段。

- `column` 用 **AI 前沿解读、AI 深度实测、AI 工具与教程、AI 商业探索、AI 电商实战** 中的一个完整名称。读者是在了解变化、确认能力、复做操作、做经营决策还是解决店铺问题？按主要需求选择。可在稿件里用 `reader_task` 提示，依次取 understand、evaluate、learn、business、ecommerce。推荐不自动修改合集。
- `batch_role` 取 lead、support_1、support_2。`article_tier` 保留 deep_feature、quick_take 兼容标识，篇幅跟 `format_type` 走。
- `evidence_mode` 取 public_source（L2 公开资料）、assistant_test（L1 助手实跑）、author_test（L1 作者本人）或 mixed（L1 独立实证和公开资料并存）。选题时仅有 L2，写作后产生独立实验的，留存初审记录，更新成稿字段及可承诺范围。

| format_type | 参考字数 | 正文图位 |
|---|---:|---:|
| breaking_news 突发 | 800–1,500 | 5–8 |
| launch 产品解读 | 1,500–2,500 | 7–12 |
| analysis 深度分析 | 2,500–4,500 | 10–16 |
| review 原创测评 | 2,500–6,000 | 12–22 |
| tutorial 实操教程 | 1,200–3,500 | 8–18 |
| business 商业案例 | 2,000–4,000 | 8–15 |
| tool 工具推荐 | 800–1,800 | 5–10 |

字数偏离写 `format_policy.length_reason`，图位偏离或 GIF 超过三段写 `visual_plan.adjustment_reason`。正文均需至少两张不同动图，动图计入总数，双封单列。程序统一读取[稿型定义](../child_skills/wechat-layout/scripts/format_rules.py)。

## 2　先选问题，再用结果竞争版位

```sh
python -B scripts/editorial.py shortlist candidates.json
python -B scripts/editorial.py shortlist candidates.json --feedback feedback.json --out ranking.json
python -B scripts/editorial.py route issue/lead
```

候选文件为 JSON 数组，每项如下面的结构示例。示例没有真实运行结果，不能直接入选。

```json
[
  {
    "id": "example-only",
    "channel": "experiment",
    "column": "AI 深度实测",
    "event": "同一份名单从文字转换成网页",
    "question": "答案写对了，交付网页时还会错吗？",
    "benefit": "学会保留一份独立原表做验收",
    "hkr": [true, true, true],
    "scores": [3, 5, 4, 5, 3, 5],
    "result": {
      "finding": "",
      "scores": [0, 0, 0, 0, 0, 0],
      "evidence": [],
      "executor": "assistant",
      "verified": false,
      "privacy_ok": false,
      "rights_ok": false
    }
  }
]
```

1. `channel` 选 aihot、primary、community、experiment 或 feedback。H、K、R 分别代表吸引力、信息增量与读者关联。至少通过两项。分数依次为新闻、传播、增量、读者、可信度、视觉，各 0–5。估分依据和商业七问留在选题记录。
2. 首轮允许缺 result。research_queue 取前六个问题，如有合格的原创实验则至少给一个小样机会。G2 查证、试跑、记录失败和限制后，填写 result 的结论、重评分、依据及三项核实状态。原始依据为 HTTP(S) 原文或候选文件同目录下的脱敏原件相对路径。独立实测须有原件与执行者，只有可核查的作者本人实证才加 5 分。
3. ranking 展示核实后重排，recommended 按分数和不同事件、收益提出顺序，missing_positions 列缺位。仍需主编按[选题规范](../child_skills/topic-selection/MODULE.md)检查近义重复、证据适用度和商业候选分差。不要把排序自动当定稿。
4. 可选分析模块导出的 `feedback.json`，仅接收 `mode=live`，最多带回 feedback 列表前两条建议。编辑据此在新候选中提出问题，脚本不擅自改分。演示样本不进真实复盘。

## 3　编辑记录、盲读和验收

```sh
python -B scripts/editorial.py init issue/support_1 --out issue/support_1/editorial.json
python -B scripts/editorial.py blind issue/support_1
python -B scripts/editorial.py audit issue/support_1
python -B scripts/editorial.py audit issue/support_1 --strict
```

init 仅读正文和清单，生成空白待填记录，不会补写运行结果。换题后再建独立版本目录。渲染输出在另一目录时，将 editorial.json、它引用的脱敏证据原件按相对路径带到输出目录。只有成文、清单和最终 HTML 同目录时才做交付复核。

| 记录 | 怎么填 |
|---|---|
| headline_options、chosen_reason | 至少五个不同角度，包含最终标题。写明首屏如何兑现和选择理由。 |
| blind_reviews | 使用 blind 命令打散标题，附实际缩略图。让未参与写稿的人或独立模型盲读。reviewer 明示身份，audience 记录目标读者，pick 填候选原文或「弃选」，expectation 和 risk 记录预期与风险。不可伪造评论或点击率。 |
| claims | 每条填 claim、block_ids、evidence、limit。引用现有段落编号、独立原文或本篇目录内脱敏原件路径。数字和型号用与标题一致的口径。标题改动后对照最新结论，核对范围与分母。 |
| experiment | 有实测时填 executor（author、assistant 或 mixed 中的 both）、task、environment、expected、observed、boundary、artifacts。至少一份独立本地原件。实验设计见[实验室](../child_skills/experiment-lab/MODULE.md)。 |
| cover_options、cover_choice | 三种构图草案和最终选择理由。横方分别制作。首图、双封、四周留白和微信列表压字分别检查。 |
| gif_roles | 以 asset_id 为键，kind 取 result、operation、comparison、failure、fix 或 data。change 写清静态图会丢掉哪个变化。相同变化的两次剪辑不能充数。 |
| actions | 每项写 block_id、kind、target、checked。init 会提出初步建议，审稿时逐项确认。详情见下文。 |
| approval | 完成独立审核后由审核方写 reviewer、title_evidence_checked、privacy_checked 和 digest。保留原始审核意见，不得通过脚本自动勾选。 |

**读者操作检查**

- link 只接受最终正文里实际存在的 HTTP(S) 链接，并在 checked 记录从微信打开的核对结果。网页工具教程如引导操作读者自己的浏览器，可填 external_tool 为 true，target 用本段出现的真实工具名并写清环境。仅有 GIF 就把「点到乙」改为「等动图切到乙」。
- copy 的 target 是最终正文中至少六个非空白字符的可复制原文，不把图片中的文字算作代码或模板。
- reply 仅在资料和回复渠道都已验证时使用，target 填真实关键词，checked 写实查记录，同时填写稿件的 redemption_evidence。没有资料不要承诺领取。尾区只由 09 渲染。
- 自动检测只覆盖常见提示语，图里的按钮、扫码、登录后是否可见、查验回复是否准确仍需审稿人逐项复核。

**版本复核**

先跑 audit 查看问题和 digest。完成实际核验后将这次摘要写入 approval.digest，明确审核者与核对结果，再运行 --strict。换标题、正文、关键证据、图像内容、可见文本或编辑记录都会使旧批准失效。摘要只能防止无意沿用旧审核，无法证明外部链接内容真实或评审真正独立，仍需查原件。

默认 audit 只给 review 建议。V3 严格检查通过返回 pass，阻断返回 blocked 和退出码 2。V2.4.0 仅兼容审阅，不能充当新稿批准。排版、手机实播、草稿回读、腾讯归档和公开发布分别记录。证据文件不含账号、店铺、签名地址或登录凭据，不把编辑记录和实验原件作为正文上传。

## 4　离线回归

```sh
python -B -m unittest discover -s scripts -p "test_*.py"
python -B scripts/test_demo_issue.py NEW_EMPTY_TEST_DIRECTORY
```

测试夹具只接收空目录，会产生带 TEST_ONLY 标记的合成稿件。只能用于本机验证，不得导入生产报表、上传微信或冒充读者数据。
