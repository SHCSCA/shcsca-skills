# 09 微信公众号图文排版

本模块由[赛博墨拓父 Skill](../../README.md)调度，将定稿和 08 素材清单组装为完整微信图文。

## 输入与交付

| 文件 | 用途 |
| --- | --- |
| article-input.json | 正文、版本、档位、Writer 加载及质检、互动与关注文案 |
| asset-manifest.json | 实际素材、类别、段落锚点、来源及验收记录 |
| article.wechat.html | 含固定两段关注尾区的微信正文 |
| preview.mobile.html | 本地手机宽度预览 |
| layout-report.json | 关卡结果、图数、GIF、混排与就绪状态 |

新稿在文章和素材清单同步 `pipeline_version="2.3.3"`，详见[V2.3.3 升级说明](../../references/v2.3.3-upgrade.md)。

文字卡最多占正文图的 50%。V2.3.3 新稿每篇至少 2 张正文 GIF，逐张记录手机完整播放。固定尾区每篇填写 engagement_question，深度头条另填 lead_magnet_keyword，无配套资料的快评可留空。follow_prompt 按实际资料交付方式填写，具体要求见[排版规范](SKILL.md)。

## 本地验证

在仓库根目录运行。示例为占位演示，报告保留 writer_gate_passed=false 和 wechat_ready=false。

```bash
python -m unittest discover -s skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts -p "test_*.py" -v
python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/render_wechat_article.py --article skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/article-input.example.json --manifest skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/asset-manifest.example.json --out-dir output/wechat-demo
python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/validate_wechat_layout.py --html output/wechat-demo/preview.mobile.html --manifest output/wechat-demo/asset-manifest.json --article skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/article-input.example.json
```

测试覆盖旧输入兼容、素材锚点、新类别、文字卡比例、品牌、固定尾区、字段类型和多张GIF。正式交付继续在微信编辑器与手机端确认裁切、压缩及播放。
