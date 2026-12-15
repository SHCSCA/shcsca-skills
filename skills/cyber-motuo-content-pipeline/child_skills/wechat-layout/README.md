# 09 排版 · V3.0

## 本地验证

在**工作副本**中从父 Skill 根目录调用。下面以 lead 为例。从稿依次使用 support_1、support_2。

```sh
python -B child_skills/wechat-layout/scripts/render_wechat_article.py --article issue/lead/article-input.json --manifest issue/lead/asset-manifest.json --out-dir issue/lead
python -B child_skills/wechat-layout/scripts/validate_wechat_layout.py --article issue/lead/article-input.json --manifest issue/lead/asset-manifest.json --html issue/lead/article.wechat.html
python -B scripts/editorial.py audit issue/lead --strict
```

每篇同时交付两种封面、逐图清单、本地素材、单文件预览、正式 HTML、编辑证据和排版报告。只用 article.wechat.html 做正文。校验器不自动审事实，最终结论看当前版本的严格编辑审核与运营核对。

写作依赖在主控列明的真实路径读取，writer_skill 记录实际加载情况并沿用稳定标识。各字段以[编辑规范](../../references/editorial-v3.md)为准。

- skills/khazix-writer/SKILL.md
- skills/khazix-writer/references/content_methodology.md
- skills/khazix-writer/references/style_examples.md
- skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md

目录内旧版 examples 只供排版回归。V3 本地例子用父目录 scripts/test_demo_issue.py 创建。check_issue.py 保持对历史完整素材包的兼容校验，正式交接状态按[运营流程](../../references/issue-contract.md)。
