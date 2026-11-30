---
name: cyber-motuo-aihot-intake
description: >
  AIHOT多路径资讯采集。先读取仓库随附的AIHOT Skill，再通过AIHOT官方只读接口获取真实资讯条目。
---

# AIHOT多路径资讯采集 V2.0

## 强制加载

开始G0前完整读取 `skills/aihot/SKILL.md`。仓库副本来自 `KKKKhazix/khazix-skills/aihot`，并随附原始MIT LICENSE及agents/openai.yaml。不得擅自改写上游Skill的API规则。

若文件不可读，G0阻断；不得只浏览AIHOT官网首页并声称Skill已加载。

## 官方API优先

先读取一次 `https://aihot.news/api/v1/agent`，以服务器实时返回的说明为准。常用端点：
- 最近24小时：`/api/v1/agent/latest`
- 最近7天：`/api/v1/agent/latest?window=7d`
- 当前热点：`/api/v1/agent/hot`
- AI日报：`/api/v1/agent/daily`
- 主题搜索：`/api/v1/agent/search?q=关键词`

只向 `https://aihot.news/` 发GET请求；不猜路由、不使用已停用接口、不索要API Key/cookie/账号。请求失败按AIHOT Skill中的429、5xx和超时规则处理。

## 多路径核对

至少尝试三条不同路径，不把同一API端点重复调用算成多条独立路径：
1. AIHOT Skill/API最新资讯；
2. AIHOT热点榜或日报；
3. AIHOT官网全部动态/主题页/RSS/MCP中的可用官方路径。

RSS和MCP必须先从AIHOT官方接入页读取真实地址与工具清单，不得猜测。没有可用连接时如实记录，不得声称已连接。

至少一条路径必须返回真实AIHOT资讯条目。只读取到Skill说明、API文档或官网介绍不算成功。真实条目不足时记录实际数量，不编造、不用普通Web新闻冒充AIHOT。

## 字段与时间

尽量记录AIHOT item ID、AIHOT URL、标题、AIHOT收录时间、原始发布时间、原始来源、原始来源URL、摘要/推荐理由和事件主题。默认Asia/Shanghai；优先过去24小时，不足时扩展到最近7天。合并同一事件的多条报道，不能把日报、热点榜和全部动态重复计数。

## 授权边界

AIHOT Skill文件的MIT License不代表AIHOT服务、数据或第三方文章可自由商业使用。AIHOT公开规则要求特定面向外部的商业用途事先取得书面授权。G0必须记录：
- usage_purpose：内部研究/非商业公开/商业公开；
- written_authorization：yes/no/pending/not_required；
- evidence_or_contact：授权凭证或待联系记录。

若用于外部商业分发且授权未确认，允许继续做内部选题研究，但G2/G5必须阻止把AIHOT输出或数据作为公开商业稿件依据；改用独立原始来源并重新核查其使用权，或先取得书面授权。不得把AIHOT摘要直接改写后对外发布。

## 失败处理

所有路径均失败则停止选题和写作，输出逐条失败记录。不得用训练记忆或普通Web新闻冒充AIHOT实时结果。
