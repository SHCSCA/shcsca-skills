# 09 单篇交付与验证 · V2.4.0

## 本地验证

在主控目录使用 Python 3.10+ 和 Pillow，路径均相对主控目录。使用单独输出目录。下例处理主文，对两个从稿按角色重复执行，最后按[整期检查](../../references/issue-contract.md)完成一主两从的交接和回读比对。

```sh
S=child_skills/wechat-layout/scripts
python3 "$S/render_wechat_article.py" --article input/lead/article-input.json --manifest input/lead/asset-manifest.json --out-dir lead
python3 "$S/validate_wechat_layout.py" --html lead/article.wechat.html --manifest lead/asset-manifest.json --article lead/article-input.json
python3 -B -m unittest discover -s "$S" -p 'test_*.py'
```

[示例渲染与检查](../../README.md#本地验证)使用占位素材，须与上面的正式稿分开验证。

## 正文和清单

- 对照[排版模块](MODULE.md)和[素材结构](references/asset-manifest.schema.json)。输入与清单同步 pipeline_version、issue_id、batch_role、article_id、article_tier、source_level、cover_playbook、headline_playbook、article_archetype、writer_skill、writer_qa、word_count_cn、format_policy。清单的 article_title 等于正文的 title。正文须有 author、summary；清单用 blocks、assets 与 visual_plan。
- 稿件与素材清单中 writer_skill.name 为 khazix-writer，实际完整读取四份材料后才记 loaded=true。程序使用以下稳定标识，交付记录另写实际读取路径，不能只抄标识证明已加载。
  - `skills/khazix-writer/SKILL.md`
  - `skills/khazix-writer/references/content_methodology.md`
  - `skills/khazix-writer/references/style_examples.md`
  - `skills/cyber-motuo-content-pipeline/child_skills/writer-adapter/references/cyber-motuo-gold-samples.md`
- 每篇恰好一条封面记录，kind=cover、embed_in_body=false，file 与 square_file 为清单目录下独立实文件。所有正文 GIF 必须有本地 file。素材 URL 就绪后再以生产预设重跑，使用真实的双封手机缩略图及 GIF 实播记录。占位演示 demo_fixture 和 test_*.py 中的模拟状态均不能交付。
- 示例只展示顶层尾区字段。正文 body 止于最后一个有内容的段落，禁止把以下字段再写入 body。

```json
{
  "pipeline_version": "2.4.0",
  "issue_id": "2026-12-12-A",
  "batch_role": "support_1",
  "article_tier": "quick_take",
  "engagement_question": "你会先把哪一步交给它试试？",
  "follow_prompt": "关注「赛博墨拓」，一起试新工具。",
  "lead_magnet_keyword": "",
  "lead_magnet_ready": false
}
```

## 审阅结果

打开 preview.mobile.html 和带双封的 preview.standalone.html。standalone_preview_ready 为假时查看外部依赖。只将 article.wechat.html 作为微信正文。查看 layout-report.json 的错误、就绪项和警告，检查清单及 article-input.json 副本。运行失败或报告为 render_incomplete 时，之前的 HTML 一律不得交接。wechat_ready 只代表已满足程序检查及已记录的验收条件，须另验微信实际页面。

旧版 examples 仅供演示，不能把旧输入直接改版本号充当新稿。
