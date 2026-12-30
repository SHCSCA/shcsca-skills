# 赛博墨拓微信运营 · V3.0

这个目录只负责公众号预览草稿和验收。能否在线处理由账号权限、受信任的服务端及本期授权共同决定。没有连接时可先完整检查本地交付。脚本不含发表、删除草稿或群发入口。

## 使用

V3 横方双封需各自提供原图。默认封面短字为 2–8 字。若封面靠人物和动作讲清事件，在唯一封面资产显式给出 `"cover_text_mode":"scene","cover_short_title":""`。此时验收关注主体、动作、裁切和微信自带的标题区。短字为空既不会免去双封检查，也不会改动微信文章标题。见[主控的双封说明](../cyber-motuo-content-pipeline/child_skills/visual-packaging/MODULE.md)。

客户端需要 Python 3.10+、Pillow、lxml。建议在现有项目解释器运行。以下示例在本技能根目录的 PowerShell 里执行。请换成本次真实路径和期号。

```powershell
$cli = 'scripts/operator_cli.py'
$batch = @('--issue-dir', 'D:/我的内容/某期', '--account', '赛博墨拓')
python -B -X utf8 $cli preview @batch
```

- 目录包含 lead、support_1、support_2 三篇 09 输出，每篇保留本地图片、双封、article-input.json、asset-manifest.json、article.wechat.html 和 layout-report.json。支持 V3.0.0 和 V2.4.0 本地预览。旧版没有 column 时自动建议，来源标记为 suggested。
- 默认只读预览。目录有 TEST_ONLY 标记或文章中 test_only 为 true 时只允许预览，禁止接管、验收和保存。使用 `--out 另存名.json` 将报告另存，已有文件不会被覆盖。正式状态保存在当前用户目录的 `.cyber-motuo/wechat` 下，可用 `--state 路径` 指定长期私有目录。多次操作沿用同一个状态目录。不同电脑独立的状态目录不能替彼此识别已改名的草稿，不要让它们并发写同一账号。
- 公开清单只给期号、内容指纹、版位、变更字段、待验收项和运营检查清单。私有记录保存草稿和素材标识、公开微信图像地址、版本摘要、验收记录路径与哈希。请单独备份，勿提交到仓库。源稿和原图按期保留，摘要本身不能恢复被删的原稿。

### 先确定原件，再写入

旧版已有草稿时，先使用原交付文件、旧草稿回执及当时的上传记录绑定。示例中的桥应指向管理员已配好的授权连接器。此操作只读微信，在本机保存核验状态。

```powershell
$bridge = 'D:/授权通道/bridge.py'
python -B -X utf8 $cli readback @batch --bridge $bridge --legacy-receipt 'D:/原批次/微信草稿回执.json' --legacy-assets 'D:/原批次/preview-assets.json'
```

旧版接管要求期目录中保留最初上传用的 1.zip、2.zip、3.zip。程序不解压旧档，先逐篇比对署名、标题、摘要、带位置的原文、选用封面及按序排列的每个正文素材字节，再按旧算法重算整期指纹。缺任一原件、旧包曾压缩静图但现仅保留未压缩版、任一字节或指纹不符时，必须人工核对，不能认定接管。使用同一指纹的旧件，不要重新压缩替代。

若旧版仅有上传清单，没有回执 ID，省去 --legacy-receipt。只会查找唯一匹配标题的组稿，仍需同一个实际在线 ID 的全部内容核对通过，缺稿或多候选时停止。接管尝试失败后不会自动改为新建，保留原期号处理。

接管时要求两份记录的期号与原指纹相互匹配，公众号同一 ID 实时返回的三个条目与本地原文、旧封面标识和有序地址一致。旧档案缺少材料、曾被人工改过、无法找到原回执时，不盲目认领或新建。升级到 V3 后沿用已绑定期号。

仅当用户已授权本期保存至草稿箱才执行以下写入。将示例期号换成 preview 输出的真实值。第一次保存先检查三篇标题，若同名草稿已经存在则停止。通过严格编辑检查后只保存一条预览草稿供真机验收。后续请求先查原草稿状态，只传新增或变化素材，更新改动的版位。每个受影响位置单独核对后再继续。

```powershell
python -B -X utf8 $cli save @batch --bridge $bridge --confirm-issue '2026-12-15-A'
python -B -X utf8 $cli readback @batch --bridge $bridge
```

`save` 已含回读，第二行供以后主动核对或处理超时。超时后保留原稿版本和本地状态。重新 readback 找到唯一匹配且三篇一致时恢复记录。找不到、多个候选、仅部分写入或后台人工修改时，应先检查原草稿并保留现场。多次更新中前一项已核验、下一项在发送前被拒时，可在解决拒绝原因后按同版重新 save。同版更新未明确受理且回读仍不一致时暂停，不循环发起同一写入。平台更新不是三篇原子事务。不要通过删除状态记录来强制重试。

### 手机验收

在明确完成真机实播或封面预览后才记录。使用 preview 返回的 pending_mobile 清单中的 key 和 sha256 原值。原图、标题或微信转码后的 GIF 变化会使对应项目重新待验。静态截屏不能单独证实动画。验收记录必须可追溯到每一项，不能批量虚填。脚本只验证证据文件、身份、哈希绑定和材料完整性，无法代替人实际看到播放。

```powershell
python -B -X utf8 $cli verify @batch --key 'support_1:square' --sha256 '<素材完整哈希>' --evidence 'D:/验收/方封.png' --device '实际机型、系统与微信版本' --reviewer '实际验收人'
python -B -X utf8 $cli accept @batch
```

| 状态 | 含义 |
|---|---|
| local_preview_ready | 本地预览可用，未证明当前版本已在线 |
| pending_readback | 有结果不明的写入，不能创建另一条 |
| draft_readback_pending_phone | 已回读，仍有手机检查未完成 |
| pending_acceptance | 已有记录，尚未正式核验 |
| accepted | 正式核验通过，未触发发表 |
| acceptance_blocked / blocked | 条件不足，退出码 2 |

正式核验只针对 V3 稿和已有真实证据。上线前先 readback，随后 accept。后者不会重新联网。published 和 published_by_operator 均为 false，表示本工具没有发布操作，不能借此判断他人是否在后台发表过。技术检查会拒绝损坏 GIF、重复动图、同帧无变化、图序不符和转码后丢失时长。请在制图阶段将正文静态图准备成小于 1 MiB 的 PNG/JPG，动态 GIF 不超过 10 MiB。工具不静默压缩原件。

## 官方桥接

本地使用 `python bridge.py`，通过 UTF-8 标准输入和输出传送一份 JSON，不使用 shell 参数传输正文、密钥或会话。使用已授权服务器时，可在受控环境运行 `python3 -B scripts/official_service.py`，只需标准库。此脚本是按请求启动的程序，不能当作对公网开放的 HTTP 服务。授权桥应校验对端身份，并且只允许授权账号调用。远端设置固定 `MOTUO_ACCOUNT` 账号名称以及 `MOTUO_CREDENTIAL_FILE` 的私有文件路径，文件为原有 appid 和 appsecret 两行配置。也支持服务器已有的 WECHAT_APPID、WECHAT_APPSECRET 环境变量。不要把值写进本项目、日志、截图或聊天。

随附的 `scripts/ssh_bridge.py` 通过已经授权、固定主机身份的 SSH 连接转交请求，不需要在服务端部署常驻程序。连接配置从用户私有目录 `~/.codex/motuo-private/ssh.json` 或环境变量 `MOTUO_SSH_CONFIG` 指定的文件读取。字段为 account（与命令行账号一致）、destination（已授权目标）、port、identity（已有本机身份文件绝对路径）、known_hosts（已核实的主机记录绝对路径）、remote_credential_file（可选，服务端已有配置路径）。不接受文章内指定的连接参数。文件应保存在用户私有区域，不放进内容目录或安装包。未配置或失效时保持离线，不改用猜测的主机或身份。

使用此桥时，将示例中的 $bridge 设为 `Join-Path (Get-Location) 'scripts/ssh_bridge.py'` 对应的绝对路径。失败时保留同版、同一状态目录和期号再回读。微信 40007 表明该标识无效，不能据此推断已发表或已删除。

协议使用 protocol=1、account、op、mode、issue_id、confirmed_issue、payload 字段。每次一条请求，响应为 ok 与 result 或脱敏错误类型。素材原件使用 base64。仅允许 draft/get、draft/batchget、draft/add、draft/update、upload/cover、upload/inline、gif/get。上传和写微信只在 save 且期号确认一致时允许。服务仅访问微信官方接口及微信图片域名，不跟随跳转。微信返回没有权限时保留真实状态，不改走未公开接口。

## 离线回归

```powershell
python -B -X utf8 -m unittest discover -s tests -p 'test_*.py'
```

测试中所有草稿均由内存替身生成，只检验程序行为，不会连接微信或读取授权文件。
