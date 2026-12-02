---
name: cyber-motuo-wechat-layout
description: 赛博墨拓09微信公众号图文排版。V2.3.1校验混排、阅读节奏、局限节与固定关注尾区，保留正文、锚点和GIF。
---

# 09 微信图文排版 V2.3.1

接收已通过 G5 的定稿和 08 实际素材，按稳定段落锚点生成微信 HTML、手机宽度预览、素材清单和校验报告。

## 输入与版本

新稿在 article-input.json 和 asset-manifest.json 中同步 `pipeline_version="2.3.1"`。文章保留档位、来源、C/H套系、正文块及 Writer 加载和 L1–L4 记录。加载清单包括 Khazix 三文件与赛博墨拓标杆范例。

深度头条 3,000–4,500 字，快评 1,200–1,800 字，兼容长文 4,000–8,000 字。旧输入的兼容行为由原有测试保留。

## 正文结构与图片

工具、体验和方法论稿按 V2.3.1 写作模块准备速览与 3–4 个居中两行标题。用 chapter 块记录标题，同时填写 format_policy.allow_structural_headings=true 和对应的 heading_exception_reason。故事和调查稿按悬念决定结构。

按 08 清单和 placement.anchor_block_id 嵌图，保留原段落、独立短句和图片次序。正文图支持 text_card、photo、screenshot、data_chart、gif，兼容旧 image、chart。

实际正文文字卡占比最多 50%。从已嵌入、已制作的清单核算，封面、占位、装饰和备用静态图另计。每篇正文至少 1 张 GIF，有多个独立动态问题时分别制作，超出建议数量时说明理由。每张 GIF 登记实际文件、帧数、时长、出处、静态备选及播放记录。

单段超过 140 字、相邻正文图之间超过 500 字时报告告警，作者按问题修订。信息卡和数据图把标题与口径放在图内，场景、截图和 GIF 使用就近的浅灰图注。

## 固定结尾与信源

新稿必须提供非空文本 engagement_question 和 lead_magnet_keyword。渲染器从模板生成 reader-engagement 与 brand-follow-card 两段，成稿缺失 fixed-follow-hook 时校验失败。

follow_prompt 填写已确认的关注与资料交付文案。真实资料已备齐、回复通道已确认时才承诺关键词领取。通道尚未配置时采用关注文案或随文资料方式，并在文章记录中交代。

来源 URL、数字口径、素材权利与限制记录在研究记录和清单。正文用自然归因、图内来源和必要的就近说明交代依据，文末直接连接互动与关注卡。

## 渲染与校验

运行 render_wechat_article.py，再运行 validate_wechat_layout.py 及 scripts 下全部 test_*.py。V2.3.1 检查器接入 Writer Gate 和 HTML 终稿校验，文字卡超比例按失败处理。

使用[本地验证指南](README.md#本地验证)。demo_fixture 保持 writer_gate_passed=false 和 wechat_ready=false。

## 微信端交接

另行核对标题与正文分离、段落、图序、图片清晰度及 GIF 完整播放。使用 08 交付的独立横封及方封，在对应列表位置核对短字和主体，按平台实际选图或自动裁切复核。代码检查、本地观察与微信真机分别记录。未验收项目如实标记，交由已获授权的草稿模块处理。
