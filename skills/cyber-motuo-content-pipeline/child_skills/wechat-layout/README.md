# 09｜微信公众号图文排版 V2.0

09读取Khazix Writer定稿正文和08的asset-manifest.json，按block_id/anchor_block_id组装公众号正文，生成HTML、移动端预览和检查报告。不会重写文章、自动添加小标题或创建公众号草稿。

正式稿门禁：Khazix Writer三文件已加载；L1–L4全部pass；正文通常4000–8000字；默认无结构性小标题；08素材、GIF和视觉数量计划与manifest一致。

渲染器生成HTML与预览，校验器检查Writer Gate、正文锚点、视觉数量和素材映射。示例内容与素材均为虚构占位，明确标记为demo_fixture。Writer Gate未通过、wechat_ready=false，不能作为正式文章或公众号草稿。真实微信编辑器/手机端验收必须单独完成。
