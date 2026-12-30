---
name: cyber-motuo-wechat-layout
description: >
  赛博墨拓09微信公众号图文排版。读取08素材登记表和Khazix Writer正文结构，
  保留连续叙事与段落节奏，生成微信HTML、移动端预览和排版质检报告。
---

# 09 微信公众号图文排版 V3.0

09把已通过G5的长文和08交付的封面、正文图片、GIF、数据图及asset-manifest.json组装成完整微信公众号图文稿。它负责读取Writer加载证明和L1–L4报告、校验block_id/anchor_block_id、按08 manifest放置图片/GIF、保留文章段落节奏、应用手机排版并生成HTML/预览/报告。

09不负责重新选题、研究、改写事实、重新设计08素材、擅自删图或创建公众号草稿。正文默认锁定。

## 与Khazix Writer兼容

深度头条、快评和兼容长文均保留短段、长短句变化和自然转场。结构性小标题遵循下列例外条件。

- 默认不新增章节标题、分节卡片、目录、品牌横条或报告式分割组件。
- 不把正文自动切成固定长度段落，不合并原作者独立成段的短句。
- 不重复插入文章标题；微信标题字段与正文分离。
- 正文自身的编号条目保留为普通正文块，不转成独立大标题。
- 工具分享、产品体验和方法论稿使用 3–4 个两行叙事 `chapter` 标题。工具分享、产品体验和新品解读稿须有独立局限节。使用 `chapter` 时填写 `format_policy.allow_structural_headings=true` 与 `heading_exception_reason`；渲染器自动按暖砂金短横线＋松烟墨绿两行样式输出。纯故事稿默认不使用 `chapter`。
- 不因图片排版而改写、删减、调序正文段落。

## 输入契约

实际读取写作依赖、记录 L1–L4 结论、原型与字数。输入、清单同步 pipeline_version="3.0.0"、issue_id、batch_role、article_id、column、article_tier、format_type、evidence_mode、source_level、cover_playbook、headline_playbook。依[七种稿型](../../references/editorial-v3.md)确定篇幅和图位。无资料可留空关键词，能真实领取时附 redemption_evidence 和已验证的领取渠道。

正文block kind：lead、paragraph、short_line、numbered_item、quote、highlight、conclusion。chapter 按上面的稿型规则启用。

## 视觉数量与素材契约

按 08 档位校验实际正文图数。程序从清单中重算 `body_visual_count` 和 `gif_count`，并与 `visual_plan` 核对。V3.0 新稿强制至少 2 张实际嵌入的正文 GIF（不支持 0 GIF 豁免），并校验纯文字信息卡 `text_card` ≤ 50%、单段 ≤ 140 字、图间正文 ≤ 500 字、无参考信源块、无图片下灰色图注与固定两段关注尾区。旧版输入保持兼容。封面只登记一条，填写本地 file、square_file。默认 short 填 2–8 字 cover_short_title。V3 场景封面在该资产明确写 `"cover_text_mode":"scene","cover_short_title":""`，仍需双封。详见[08 的登记说明](../visual-packaging/MODULE.md)。实读横封比例约 2.35∶1、方封 1∶1，区分两项手机缩略图验收。实读本地 GIF 画面变化，排除单帧和重复文件。

每个正文素材必须包含asset_id、kind、source、reader_question、representation、use_conditions、license_status、acquired_at、status、is_placeholder、alt、story_beat、evidence_role和placement.anchor_block_id。

## 排版参数与阅读节奏

赛博墨拓默认正文16–17px、行高1.65–1.8、白色背景、深色正文、松烟墨绿重点、少量暖砂金；正文图片与GIF下方一律不渲染灰色图注文字（caption仅留存清单元数据）。保留原文短段落和独立短句，不首行缩进；重点句少量强调，不使用大面积彩色卡片、粗分割线和装饰模块。

图片按08的story_beat和placement插入，不机械地每隔固定段落插图。连续两张图前说明比较对象，图后解释差异；手机连续约两屏纯文字时检查是否缺少必要证据或动作，但不能为了密度破坏叙事节奏。

## 自动渲染与校验

运行render_wechat_article.py生成 article.wechat.html、preview.mobile.html、preview.standalone.html、layout-report.json、正文输入和清单副本；再运行validate_wechat_layout.py和scripts目录下全部test_*.py。

渲染器保留原有短段和素材锚点。品牌色只用于现有重点句及引用；速览按稿型处理，每篇必须有唯一互动区。demo_fixture必须标记writer_gate_passed=false、wechat_ready=false。自动检查通过只代表结构、Writer Gate和素材映射通过，不代表微信端验收通过。

## 微信端验收与交接

在用户授权的公众号编辑环境中检查标题与正文分离、段落边界、独立短句、图片顺序、图片下方无灰色图注、两段关注尾区、GIF完整播放、图片压缩和手机窄屏效果。正式验收须逐张核对正文 GIF 的手机完整播放记录。未核验的其他微信端项目标记「待微信端验收」。

交付HTML、封面、正文素材、Writer Gate结果、manifest和layout-report给wechat-draft。草稿模块只在用户确认且授权通道可用时保存，不改写正文、不自动发布。

## 唯一尾区规则

1. 原始 body 到正文结论结束。只读顶层 engagement_question、可选 engagement_title、follow_prompt、lead_magnet_keyword 与 lead_magnet_ready。follow_prompt 仅含一次关注引导，禁止手写领取话术。真实资料和渠道均已核实才填布尔值 true，并自动显示一次领取提示。否则不展示领取承诺。没有资料的稿件可留空，不造口令。
2. 每次均用原始结构化正文重建，唯一的 fixed-follow-hook 仅包裹一个 reader-engagement 和一个 brand-follow-card，按此顺序位于全文末尾。禁止导入外部作者签名、关注底图、旧模板或重复段落。疑似重复由报告指出位置，回到写作段修正并复审，不截断正文。
3. 校验 HTML，手机预览与单文件预览复用同一正文。合刊、上传、复制和归档不再增加任何结尾。标记被微信清理时逐篇核对末尾可见文案、顺序和次数，并肉眼查看改名的引导图、同义改写和实际展示。
4. 使用[运行说明](README.md)和[整期交接](../../references/issue-contract.md)。报告通过不代表已经创建草稿。
