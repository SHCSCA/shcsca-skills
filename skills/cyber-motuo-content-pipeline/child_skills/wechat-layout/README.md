# 09 微信公众号图文排版

本模块属于[赛博墨拓公众号内容生产](../../README.md)。它按已定稿的正文位置和 08 素材清单组装公众号 HTML，不调整作者的段落顺序。

## 输入与交付

| 文件 | 用途 |
| --- | --- |
| `article-input.json` | 已定稿的正文、段落 ID、文章档位与四层质检记录。 |
| `asset-manifest.json` | 封面、正文素材、段落锚点和手机验收记录。字段见[素材清单 Schema](references/asset-manifest.schema.json)。 |
| `article.wechat.html` 与 `preview.mobile.html` | 对应的公众号 HTML 和本地手机宽度预览。 |
| `layout-report.json` | Writer Gate、图片和 GIF 实计、就绪状态及获批豁免。 |

程序从正文素材重算图数。默认至少有一张正文 GIF 并记录手机完整播放。当篇纯叙事豁免见 [08 规范](../visual-packaging/SKILL.md)。完整执行约束见[排版 Skill](SKILL.md)。

## 本地验证

在仓库根目录运行以下命令。示例是占位演示，能生成预览，但报告应保持 `writer_gate_passed=false` 和 `wechat_ready=false`。

```bash
python -m unittest discover -s skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts -p "test_*.py" -v
python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/render_wechat_article.py --article skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/article-input.example.json --manifest skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/asset-manifest.example.json --out-dir output/wechat-demo
python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/validate_wechat_layout.py --html output/wechat-demo/preview.mobile.html --manifest output/wechat-demo/asset-manifest.json --article skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/article-input.example.json
```

正式交付另行检查微信编辑器和手机预览中的图片、裁切及播放效果。
