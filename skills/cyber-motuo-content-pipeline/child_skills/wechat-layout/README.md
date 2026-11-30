# 09 本地预览示例

- `demo-article.html`：移动端视口预览样例，所有内容均为虚构示例。
- `asset-manifest.example.json`：对应的08素材清单示例。
- `assets/`：仅供预览的SVG占位素材。
- `../scripts/validate_wechat_layout.py`：结构与素材映射检查脚本。

在仓库根目录执行：

```bash
python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/validate_wechat_layout.py \
  --html skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/demo-article.html \
  --manifest skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/asset-manifest.example.json
```

此示例用于检查组件和映射逻辑，不代表真实微信编辑器或手机端兼容性已通过。示例素材全部是占位图，正式文章必须替换为08交付的真实素材。
