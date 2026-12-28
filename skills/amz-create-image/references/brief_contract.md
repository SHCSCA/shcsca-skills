# 08–10 项目清单与审核记录

由执行者在本次项目工作区整理 JSON，用户无需手填。仅出意见、分析或视觉提案时无需建 JSON。使用 Python 3.10+，预览需要 Pillow，标准出表还需 openpyxl。示例路径相对于技能根目录。清单、原图、参考图和审核页不放到技能目录。预览含原始文件字节和可能的元数据，只供获授权的内部审核。避免使用有敏感信息的素材。

## 预览阶段

用 [10 的示例](10_designer_delivery.md) 开始。顶层 product、site、variant、version、rows。每行 id 唯一，按清单顺序。多款不能共用图号时分清单，或按共用范围列一行。图片路径都是 JSON 所在文件夹内的本地相对路径。正式表优先 PNG、JPEG。previous 指上版，新增 revision_of 可记录上一图位版本。A+ 双端按 A02-D / A02-M 分别录入，轮播如 A02-F1-D / A02-F1-M，每帧写 frame_count 为计划总数。独立问答填 kind 为 qa。

```sh
python3 -B scripts/proof_sheet.py brief.json preview.html
```

## 正式交付

先按照 01 陈述事实、07 核定断行稿。顶层 facts 是以事实 ID 为键的字典，记录本款、部件、范围和来源定位。每行 evidence 只列真正支持该图画面与文字的 ID（至少一项）。示意格式：

```json
{
  "F1": {"level":"B","verified":true,"source":"项目中用户明确确认的原话或资料位置","text":"本款配置及其适用范围"}
}
```

未核准事实可记录，但严禁用到出表的 evidence 中。测试、认证、时长及特殊承诺等必须用 01 的 A 级对应资料，额外用 allowed 字符串列表逐项记录对应核准原文，逐字匹配文案，禁止用宽泛词组代替证明。脚本仅能辅助筛出若干常见词，仍需人工检查实际成图、图标、标注、所有语言和需求列。

```sh
python3 -B scripts/review_gate.py brief.json --digests
```

输出 rows 下的各图位指纹和 set 整套指纹，不会代写审查。按照 09 真实审核后才补以下字段，禁止自动填通过、伪造验收或在改稿后只刷新指纹。

| 位置 | 字段与内容 |
|---|---|
| 每行 review | digest 为对应行指纹，finding 写可见依据、影响或文字核对，blockers 是未解决的否决项列表，全部解决才为空列表 |
| 图像行 review | views 列出确实查看的 single、thumbnail，scores 按 09 顺序给 7 个整数，分别不超过 20、20、20、10、10、10、10。记录实际观察，不给未见图打分 |
| 修订行 review | 有 previous 或 revision_of 时，comparison 写具体前后变化，核实无退步才将 no_regression 设为 true。缺上版不能假称对照 |
| 问答行 review | text_checked 代表文字、适用型号和事实一并核对，为 true 才能交付。无需视觉打分 |
| 顶层 signoff | digest 填 set，decision 记录用户定稿原话、范围或明确委托自主选择的依据。含图需 overview 记录完整实图预览结果；双端还需 desktop 与 mobile 分别记录联屏、文字、换帧和裁切结论 |

```sh
python3 -B scripts/review_gate.py brief.json
python3 -B scripts/designer_workbook.py brief.json brief.xlsx
```

无审核记录、缺图、未通过或内容变动会阻止标准正式出表。返回相应阶段修订。不能靠删除问题记录、降为草案或复制批准来绕过。仅用户要早期简表时可使用 10 的 --draft 单独标明。用户自带表格与旧表更新走 10 的副本流程，同样执行事实和视觉核对，不强制迁移模板。

行指纹关联产品、变体、站点、使用的证据、图位内容和原图/参考/旧图字节。整套指纹还关联版本、图位和顺序。单纯变更无关事实不影响其他图位。检查不会代替确认来源和对应范围，也不能判断实物真实性、设计好坏和用户是否确实批准。
