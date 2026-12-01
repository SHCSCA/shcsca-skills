# Amazon 功能需求验证

`zach-feature-demand-validator` 用于验证一个具体功能，比如用户是否真正需要空气炸锅的蒸汽功能，以及这个功能能否成为卖点。交付时把判断与能够复查的证据放在一起。

[执行规范](SKILL.md) · [本地评论证据包](references/review_fallback_pack.md) · [脚本指南](scripts/README.md) · [返回 Skill 目录](../../README.md#父级-skills)

## 快速开始

```text
验证 steam 功能在美国站 air fryer 上是不是真需求。
区分用户主动搜索、评论中的使用情境和竞品宣传，把证据薄弱的部分标出来。
```

提供目标站点、品类或 ASIN、要验证的功能。有现成评论或样本时一同提供。

## 三类证据

| 证据 | 核对的问题 | 常见来源 |
| --- | --- | --- |
| 评论 | 用户是否主动提到、抱怨缺失或对现有实现不满 | Sorftime 评论或本地评论证据包 |
| 关键词 | 用户是否主动搜索功能及其相关痛点 | Sorftime 关键词、趋势或延伸词 |
| 社区 | 用户是否会在购买前讨论该功能 | Reddit、Quora 等公开讨论 |

Sorftime 不可用时，可以用[示例评论证据包](examples/review-source-pack/README.md)的结构提供自有证据，仍保留社区来源，关键词维度标记待验证。

## 交付与复核

交付一份 Markdown 结论、五个标准 CSV，并在使用本地评论资料时保留相应证据包。CSV 保留来源类型、来源链接或查询词、原始文件名和采集时间。维护时参见[校验工具](scripts/README.md)和 [Windows 调用方式](scripts/WINDOWS_USAGE.md)。

安装整个 Skill 目录，保留脚本、样例和参考资料。按[仓库安装说明](../../README.md#安装与使用)操作。
