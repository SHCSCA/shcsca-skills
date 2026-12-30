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

在正式写稿前留两份输入。初选记录当时能想到的候选，复选保留每一项的原始字段，只新增 `result`。先对全部问题做独立盲评，再把判断和核实结果写回。详见[五问及评分标准](../child_skills/topic-selection/MODULE.md)。

```sh
python -B scripts/editorial.py shortlist candidates.json --out first.json
python -B scripts/editorial.py topic-blind candidates.json --out cards.json
python -B scripts/editorial.py shortlist checked.json --initial first.json --out ranking.json
python -B scripts/editorial.py route issue/lead
```

**初选**　输入 JSON 数组，或含 `candidates` 数组的对象。下例只展示一个假设，不代表实测结论。

```json
[
  {
    "id": "q1",
    "channel": "experiment",
    "column": "AI 深度实测",
    "event": "同一份名单从文字转换成网页",
    "question": "AI 算对了座位，发给同事的网页也一定对吗？",
    "benefit": "学会在发名单前复核最后一份文件",
    "reader": "怕把同事排重、排漏的活动组织者",
    "why_now": "年会临时换座，名单反复改动",
    "hkr": [true, true, true],
    "scores": [3, 4, 4, 4, 3]
  }
]
```

- `channel` 取 aihot、primary、community、experiment 或 feedback。HKR 依次标记悬念、知识和读者关联。普通题需要读者关联及另一项。缺 `why_now` 则新闻项为 0。
- `story_type` 默认 `direct`。可选 `breaking`（突发）、`business`（商业变局）、`profile`（人物经历）和 `discovery`（突破）。行业题缺直接痛点时，允许 `"hkr":[true,true,false]`，仍须提供 `reader` 和具体的 `impact`，例如「这次公布了哪一步能跑通，改变读者对整套系统已开放的判断」。第 4 项分数看目标读者对这项改变的关注程度。栏目仍按文章主要价值选。
- 只有用户明确指定头条时，才给唯一一个候选加 `"pinned_lead":true`。指定信息不出现在盲评，不能补分或跳过查证。推荐时先放合格的指定头条，再对其余候选去重。若指定题未通过，保留头条空位，次条仍可入选。
- `scores` 按新闻、传播、增量、读者、视觉顺序，各 0–5 分，权重为 15%、30%、15%、30%、10%。旧版六项分数仅供追溯，程序提示重评，不会把旧可信度当作视觉分。稿件协议仍为 3.0.0，已交付的稿件无需重做。
- `research_queue` 最多列六个问题，给符合条件的指定头条与原创实验各留机会。将 `cards.json` 交给未参与选题的读者或独立模型，记录其真正给出的选择及理由，不把初分、来源、作者和拟定版位交给评审。

**复选**　复制初选候选，在每项中加下列 `result`。下面用假设情形展示各字段，核实状态默认关闭。改用实际材料、实际执行者和真实盲评后再跑。确定不选的题可只填 `"result": {"reject": "和昨天同一事件，未找到新增依据"}`。

```json
{
  "result": {
    "finding": "样例假设，源表正确但网页出现重复座位",
    "scores": [2, 4, 5, 4, 4],
    "rescore_reason": "只有一次样本，降低新闻分。对照输出直接揭示漏检点，信息与视觉分上调",
    "retell": "要复核的是发出去的网页，单看计算过程会漏掉交付错误",
    "ai_extra": "普通表格能去重，额外试的是跨格式导出后还能否查重",
    "blind": {"reviewer": "", "pick": null, "reason": ""},
    "evidence": [],
    "executor": "assistant",
    "verified": false,
    "privacy_ok": false,
    "rights_ok": false
  }
}
```

- `verified` 代表编辑核对了原始材料和适用范围。`evidence` 用公开原文网址或相对候选文件的脱敏原件路径。AIHOT 聚合页不能充当依据。实测须有本地原件，执行者填 assistant 或 author。工具与实测补 `ai_extra`，写对照做法和具体增量。隐私与使用权各自核对。
- `blind.pick` 用布尔值。false 表示弃选，缺评审则暂缓。评审只模拟时在 `reviewer` 写清。若没有可复述发现或独立复评理由，则留待补查。同分会提示复核，避免为改变排序硬调分。
- `--initial` 可读取首次 shortlist 输出或主控初选输出，核对候选与初分未改动。快照校验仅比较内容，不能证明实际操作时间或评审独立性。`ranking` 保存复选排序，`recommended` 以事件和收益去重，`missing_positions` 标注缺位，`rejected` 列明淘汰依据，`unresolved` 表示首轮仍需说明的候选。所有问题都被淘汰时，主控返回 reselect_topics，重新找题。若跳过快照，排序只供讨论。主编仍要核对重复、证据强度与版位。
- 可传 `--feedback feedback.json`。只读正式库 `mode=live` 的前两条建议，程序不改分。用 `manager.py daily --run --candidates checked.json` 复选时同时传 `--initial first.json` 和正式数据目录 `--center`。缺位、未处理首轮候选或缺初选快照，先回选题阶段。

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
| cover_options、cover_choice | 三种构图与取舍，说明主体、动作、关键物件以及是否需要独立大字。横方分别验收原生标题压字、人物与道具是否可辨。 |
| short_title | 对应清单唯一封面资产的 `cover_short_title`。默认 `short` 写 2–8 字。场景主导时在该资产上给 `"cover_text_mode":"scene","cover_short_title":""`，编辑记录的 `short_title` 为空字符串。场景封面仍要如实登记画面暗示及证据。 |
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
