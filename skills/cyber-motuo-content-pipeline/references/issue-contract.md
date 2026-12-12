# V2.4.0 一主两从的本地交接与草稿回读

在主控目录执行下列命令。三个目录按主文、从文一、从文二传入。脚本离线运行，不连接微信、不上传、不发布。单篇改稿可独立预览，不能充当整期。

## 合刊前

每个目录含同版 `article-input.json`、`asset-manifest.json`、`article.wechat.html`、`layout-report.json` 与实际素材。正文输入、素材清单同步 `pipeline_version="2.4.0"`、同一 `issue_id`、不同的 `article_id`。按下表顺序填写。

| 位置 | batch_role | article_tier |
|---|---|---|
| 主文 | lead | deep_feature |
| 从文一 | support_1 | quick_take |
| 从文二 | support_2 | quick_take |

正式稿均有标题、摘要、署名和来源记录。分别完成单篇校验、双封和逐张 GIF 手机实播。经授权准备公开素材地址后，用最终 URL 重新排版。每篇唯一的 cover 记录保留横封 file、方封 square_file 和 url。有已核实的封面素材 ID 时可填 thumb_media_id。三篇标题、正文、互动问题及各自双封都需有区别。每篇至少两张不同的动态演示，三篇不共用同一 GIF 文件或地址。

```sh
python3 child_skills/wechat-layout/scripts/check_issue.py lead support_1 support_2 --out issue.json
```

仅在退出码为 0 且本次结果为 `ready_for_draft` 时交接。未通过先修复缺项。文件名不得覆盖既有记录。输出含本期指纹 fingerprint 和有序 articles。每项的 title、digest、author、content 是最终标题、摘要、署名和微信正文，另有封面地址、相对输出文件的双封路径及文件哈希。此清单供授权通道按配置适配，不能直接当官方接口请求。内容已含唯一尾区，禁止拼接三篇正文、二次排版或再附加关注卡。

## 创建与回读

确认账号及本期授权。按账号、issue_id、fingerprint 查询既有记录。超时先查同批写入情况。稿件有变更时核对新旧版本，避免重复创建。一次保存有序三篇至同一条多图文草稿，保留创建返回的一个草稿 ID。用该 ID 正式读取，按原序把真实结果脱敏整理为如下结构。示意仅展示一项，实际需有三项。

```json
{
  "issue_id": "由本批授权请求关联的期号",
  "draft_id": "实际查询的草稿 ID",
  "articles": [
    {"title":"回读标题","digest":"回读摘要","author":"回读署名","content":"完整回读正文 HTML","cover_url":"回读封面 URL"}
  ]
}
```

可将原交接指纹原样带入回读记录的 fingerprint 字段，自动识别交接后本地稿被改动的情况。回读只返回封面素材 ID 时，用 thumb_media_id 对照合刊前登记的同一 ID。禁止以本地文章代填缺失的线上证据。不得保存授权头、密钥、Cookie、签名 URL 或登录信息。

```sh
python3 child_skills/wechat-layout/scripts/check_issue.py lead support_1 support_2 \
  --readback readback.json --draft-id "$DRAFT_ID" --out receipt.json
```

- `readback_match` 仅说明提供的记录匹配。再确认与交接时指纹相同、有真实创建与回读凭证、账号匹配、手机端 GIF 仍可播放，才记录「已保存并核验」。
- `pending_verification` 表示缺少 ID、字段或可比较的封面证据。保留待核验状态。
- `mismatch` 表示数量、顺序、内容、尾区、图片或封面存在差异。微信可能重写资源地址，需按原上传记录核对实际素材，不能凭猜测放行或再次新建。后两种状态均返回非零。

回读允许标签样式变化、去掉组件标记及使用 data-src，按各篇正文文字、图位、图片地址和唯一文末互动及关注内容比较。地址一致仍须实看图片、裁切和动画。归档记录检查结果、指纹和真实状态，不存任何凭据。
