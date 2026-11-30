# 09｜微信公众号图文排版

本模块读取定稿文章与08的asset-manifest.json，按block_id/anchor_block_id组装公众号正文，生成本地手机预览和检查报告。不会自动创建公众号草稿或发布。

在仓库根目录运行：

    python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/render_wechat_article.py --article skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/article-input.example.json --manifest skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/asset-manifest.example.json --out-dir output/wechat-demo

    python skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts/validate_wechat_layout.py --html output/wechat-demo/preview.mobile.html --manifest output/wechat-demo/asset-manifest.json --article skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/examples/article-input.example.json

    python -m unittest discover -s skills/cyber-motuo-content-pipeline/child_skills/wechat-layout/scripts -p "test_*.py" -v

输出：article.wechat.html、preview.mobile.html、layout-report.json、asset-manifest.json和本地素材副本。

示例内容与素材均为虚构占位，不是已核验文章。占位素材、只有本地路径或未确认GIF手机播放时，不能标记wechat_ready。真实微信编辑器/手机验收必须单独完成。
