# 赛博墨拓公众号 V2.4.0

执行以 [主控](SKILL.md) 为准。日常请求「做今天的一主两从」会自主选题，按深度头条、快评一、快评二的顺序准备同一条多图文。只看选题或单篇改稿时按明确范围执行。真实采集失败就停止，素材不足不拼凑。

[主控执行规范](SKILL.md) · [整期检查与回读](references/issue-contract.md) · [返回仓库](../../README.md#父级-skills)

## 快速开始

> 做今天的一主两从。头条深入拆解一个值得试的机会，另两篇各给一个独立判断。先交三篇图文预览和核验记录。

| 顺序 | 稿型 | 正文字数 | 正文图位目标 | 每篇独立多帧 GIF |
|---|---|---:|---:|---:|
| 头条 `lead` | 深度稿 | 3,000–4,500 | 10–15 | 至少 2 |
| 从一 `support_1` | 快评 | 1,200–1,800 | 4–8 | 至少 2 |
| 从二 `support_2` | 快评 | 1,200–1,800 | 4–8 | 至少 2 |

封面另计。按北京时间设置一个 `issue_id` 和三个不同的 `article_id`。新稿的正文输入与素材清单均填 `pipeline_version="2.4.0"`。可以按要求只改一篇，整期草稿须三篇齐备。

## 安装与依赖

按[仓库安装步骤](../../README.md#安装与使用)完整保留 `skills/cyber-motuo-content-pipeline/` 与同级的 [aihot](../aihot/SKILL.md)。采集使用 AIHOT 官方只读接口。排版使用 Python 3.10+ 和 Pillow，可在虚拟环境运行 `python3 -m pip install Pillow`。

写作使用本包固定的[内置写作主文](references/khazix-writer/WRITER.md)、[创作方法](references/khazix-writer/references/content_methodology.md)、[风格示例](references/khazix-writer/references/style_examples.md)和[品牌样稿](child_skills/writer-adapter/references/cyber-motuo-gold-samples.md)。前三份基于[仓库写作参考](https://github.com/SHCSCA/shcsca-skills/tree/87148c15023dba6bbb507cdce12e0f7ba5b932a6/skills/khazix-writer)，来源见[仓库说明](../../README.md#来源与许可)。保留原写作标识与实际读取路径，详见[09 的输入说明](child_skills/wechat-layout/README.md#正文和清单)。

## 工作流与内部模块

以下模块放在本目录的 `child_skills/` 内，由主控按关卡读取和调用。

| 阶段 | 内部模块 | 交接物 |
| --- | --- | --- |
| G0–G1 采集与选题 | [AIHOT 采集](child_skills/aihot-intake/MODULE.md)、[一手素材](child_skills/first-party-input/MODULE.md)、[03 选题](child_skills/topic-selection/MODULE.md) | 资讯与证据记录、稿型、原型、封面和标题主备套系 |
| G2–G3 核验 | [信源核验](child_skills/source-verification/MODULE.md)、[亚马逊隐私](child_skills/amazon-privacy/MODULE.md) | 原始证据、素材权利和适用的脱敏记录 |
| G4–G5.5 成稿 | [写作适配](child_skills/writer-adapter/MODULE.md)、[编辑质检](child_skills/editorial-qa/MODULE.md)、[标题首屏](child_skills/headline-hook-studio/MODULE.md) | 定稿与四层质检，3 个主力标题和 2 个跨风格备选 |
| G6–G7 图文制作 | [08 封面与配图](child_skills/visual-packaging/MODULE.md)、[09 微信排版](child_skills/wechat-layout/README.md) | 封面、逐图清单、正文素材、HTML、手机预览和校验报告 |
| G8–G10 草稿与复盘 | [草稿保存](child_skills/wechat-draft/MODULE.md)、[归档](child_skills/content-archive/MODULE.md)、[数据复盘](child_skills/performance-review/MODULE.md) | 一条草稿内三篇回读、归档核对，发文 48 小时数据及后续选题建议 |

主控直接读取 13 个模块的 `MODULE.md`。原有 `child_skills/*/SKILL.md` 路径保留作导航，避免同一阶段有两套执行规则。升级时完整更新本目录，旧版样例只供复现。

## 交付与验收

- 先看[每日记录](references/daily-run-template.md)中三席分别带来什么新价值。商业题必须有七问记录。标题允许夸张修辞，封面可以放大冲突和尺度，所有具体事实要能核验。
- 逐个打开三篇的 `preview.standalone.html`。横封与方封独立构图，正文至少两张真实多帧 GIF。每篇结尾只有一次互动和一次品牌关注，确认资料可领时才有一次领取提示。
- 按[09 运行说明](child_skills/wechat-layout/README.md)检查正式稿。用[整期检查](references/issue-contract.md)生成交接清单并对照真实回读。合刊生成一条多图文，三篇内容各自完整。不得重复贴入页尾。
- 先处理草稿，再归档。写入需符合授权和可用性条件。无法写入时交本地备份和待办，不宣称外部成功。正式发布由人工执行。

[逐关验收表](references/quality-gates.md) · [配图与标题](references/style-routing-matrix.md) · [单篇记录](references/article-record-template.md) · [数据复盘](references/feedback-loop-rubric.md)

### 本地验证

在本目录运行以下命令。演示数据只做排版检查，应保持 `writer_gate_passed=false` 和 `wechat_ready=false`。真实稿另按[整期检查说明](references/issue-contract.md)核对。

```sh
L=child_skills/wechat-layout
python3 -B -m unittest discover -s "$L/scripts" -p 'test_*.py'
python3 -B "$L/scripts/render_wechat_article.py" --article "$L/examples/article-input.example.json" --manifest "$L/examples/asset-manifest.example.json" --out-dir output/wechat-demo
python3 -B "$L/scripts/validate_wechat_layout.py" --html output/wechat-demo/preview.mobile.html --manifest output/wechat-demo/asset-manifest.json --article "$L/examples/article-input.example.json"
```

获得本批授权后才可用正式通道准备微信素材、查重和创建草稿。按同一草稿 ID 逐篇回读。微信与腾讯文档分别记录写入状态，正式发布由人工完成。发布满 48 小时后按位置复盘。
