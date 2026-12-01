---
name: cyber-motuo-wechat-layout
description: >
  赛博墨拓09微信公众号图文排版。读取08素材登记表和Khazix Writer正文结构，
  保留连续叙事与段落节奏，生成微信HTML、移动端预览和排版质检报告。
---

# 09 微信公众号图文排版 V2.3

09把已通过G5的长文和08交付的封面、正文图片、GIF、数据图及asset-manifest.json组装成完整微信公众号图文稿。它负责读取Writer加载证明和L1–L4报告、校验block_id/anchor_block_id、按08 manifest放置图片/GIF、保留文章段落节奏、应用手机排版并生成HTML/预览/报告。

09不负责重新选题、研究、改写事实、重新设计08素材、擅自删图或创建公众号草稿。正文默认锁定。

## 与Khazix Writer兼容

深度头条、快评和兼容长文均保留短段、长短句变化和自然转场。结构性小标题遵循下列例外条件。

- 默认不新增章节标题、分节卡片、目录、品牌横条或报告式分割组件。
- 不把正文自动切成固定长度段落，不合并原作者独立成段的短句。
- 不重复插入文章标题；微信标题字段与正文分离。
- 正文自身的编号条目保留为普通正文块，不转成独立大标题。
- chapter block默认禁止。只有用户明确批准结构性标题例外，且format_policy写明allow_structural_headings=true和heading_exception_reason时才允许。
- 不因图片排版而改写、删减、调序正文段落。

## 输入契约

正式稿提供 Khazix Writer 三文件加载证明、L1–L4 全部通过、文章原型和实际字数。校验深度头条 3,000–4,500 字、快评 1,200–1,800 字、兼容长文 4,000–8,000 字。旧输入缺省档位时按兼容长文及其原有短稿例外处理。新稿在正文输入与素材清单同步 `article_tier`、`source_level`、`cover_playbook`、`headline_playbook`，保留原 Writer 和版式字段。

正文block kind：lead、paragraph、short_line、numbered_item、quote、highlight、conclusion；chapter默认禁止。

## 视觉数量与素材契约

按 08 档位校验实际正文图数。程序从清单中重算 `body_visual_count` 和 `gif_count`，并与 `visual_plan` 核对。默认实际正文 GIF 至少 1 张，且须有手机完整播放记录方可标记就绪。纯叙事稿仅在用户逐篇确认并填写 `gif_exception` 时可使用 0 张，报告单列豁免。封面独立登记并填写 2–8 字 `cover_short_title`。

每个正文素材必须包含asset_id、kind、source、reader_question、representation、use_conditions、license_status、acquired_at、status、is_placeholder、alt、story_beat、evidence_role和placement.anchor_block_id。

## 排版参数与阅读节奏

赛博墨拓默认正文16–17px、行高1.65–1.8、图注13–14px、白色背景、深色正文、松烟墨绿重点、少量暖砂金。保留原文短段落和独立短句，不首行缩进；重点句少量强调，不使用大面积彩色卡片、粗分割线和装饰模块。

图片按08的story_beat和placement插入，不机械地每隔固定段落插图。连续两张图前说明比较对象，图后解释差异；手机连续约两屏纯文字时检查是否缺少必要证据或动作，但不能为了密度破坏叙事节奏。

## 自动渲染与校验

运行render_wechat_article.py生成article.wechat.html、preview.mobile.html、layout-report.json和manifest副本；再运行validate_wechat_layout.py和scripts目录下全部test_*.py。

渲染器保留原有短段和素材锚点。品牌色只用于现有重点句及引用；速览和互动区由作者在定稿中选择。demo_fixture必须标记writer_gate_passed=false、wechat_ready=false。自动检查通过只代表结构、Writer Gate和素材映射通过，不代表微信端验收通过。

## 微信端验收与交接

在用户授权的公众号编辑环境中检查标题与正文分离、段落边界、独立短句、图片顺序、图注、GIF完整播放、图片压缩和手机窄屏效果。默认需要至少 1 张正文 GIF 的手机完整播放记录。获批豁免时该项标记豁免。未核验的其他微信端项目标记「待微信端验收」。

交付HTML、封面、正文素材、Writer Gate结果、manifest和layout-report给wechat-draft。草稿模块只在用户确认且授权通道可用时保存，不改写正文、不自动发布。
