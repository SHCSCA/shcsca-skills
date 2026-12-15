---
name: cyber-motuo-analytics
description: 赛博墨拓公众号运营数据分析。导入微信导出的文章、账号趋势和用户增长表，关联五个专栏与一主两从，生成日报、周报、近 30 天报告和下一批选题建议。适用于个人主体公众号，无需统计 API 或逐篇截图。
---

# 赛博墨拓数据分析 V3.0

由[赛博墨拓主控](../cyber-motuo-content-pipeline/SKILL.md)按需调用。无需公众号登录、AppSecret、Cookie 或外部数据服务。只读取指定报表和稿件目录，原始文件保持原样。不同账号使用不同数据库。不要把运营库、未脱敏报表、含真实数据的快照和报告提交到 Git 或发给第三方。

## 刷新运营中心

优先运行下方命令。将 CENTER 换成当前微信工作区下赛博墨拓-V3.0/运营中心，或用户指定的单账号目录。若本机已有配套启动器，也可以从启动器刷新。脚本会保留成功导入表的本地副本，更新同一数据库、正式统计快照、日报、周报、月报和选题反馈。首次运行没有实表时仅登记稿件，返回无数据状态。

```sh
python -B -X utf8 scripts/refresh_center.py --root CENTER
```

--issue 可登记成稿目录。--downloads 可指定一个仅按微信报表名筛选的下载目录。--watch 在前台监测变化，退出时停止。仅在用户要求持续监测时启动。保留旧命令 --open 作为无操作参数。只在测试时另建隔离的 demo 库，正式流程不会调用。业务字段不完整时核对警告。

### 返回给主控

每次刷新向标准输出写一行 JSON。详见[输出字段约定](schemas/refresh.schema.json)。

- data_status 分为 no_data、daily_only、article_only、available。无数据时明确说明暂无可用统计。仅有账号趋势时不能评价单篇。仅有单篇表现时不能估算账号净增。
- catalog 是已登记稿件数，published 是已获得有效统计的独立文章数，days 是账号日表覆盖天数，new_rows 是本轮新入库的统计行数。重复扫描可以新增零行，历史数据仍保留。
- latest_data_date 只取账号日表日期或文章明确的统计截止日。latest_publish_date 单列实际发表日期。无依据时分别返回 null。
- warnings 汇总导入异常和数据口径提醒。feedback 给出可验证动作或样本不足说明。向用户报告要点即可，不附上账户、文章明细、个人信息或敏感路径。正式统计不与测试夹具混合。

## 执行

使用 Python 3.10+，优先使用已安装的本机运行时。读取 xlsx 需要 openpyxl。原生二进制 xls 需要 xlrd，也可以另存为 xlsx。所有命令从本 Skill 根目录执行，数据库放在安装目录之外的个人工作区中。安装目录更新不能影响历史数据。

1. 登记稿件。用 catalog 读取一期中的 lead、support_1、support_2，每篇只读标题、稿件标识、专栏、版位、档位相关元数据、图数和 GIF 数。兼容有 column-map.json 的旧期次。登记只写草稿目录索引，不产生发布或阅读记录。
2. 扫描或导入。优先用 scan 指定单账号目录。无目录参数时，扫描当前用户 Downloads 的第一层，限符合微信报表文件名与表头的表格。文件名不符合时用 import 指定文件或专用目录。每次执行扫描一次，可以反复运行。同内容的重复下载按文件指纹去重。首批真实文件应对照原表核准字段；异常值或歧义不能猜填。无真实数据如实显示空状态。
3. 核对。查看 status、导入输出及 export 的 warnings，核对每类表的首行、末行、零值、缺值、百分比、来源和日期。需要复查时用 history 查看导入批次、行号和历次快照。
4. 生成报告。使用 export 生成本机统计快照，使用 report 输出日、周或近 30 天报告。查看正式快照 time_windows 与选题反馈。同栏目、同版位、同日龄，每个时段至少五个不同日期且有两个可比时段才建议轮换试验，排除纯标题关联、歧义、缺少阅读人数或阅读完成率、缺失实际时间的样本。用 feedback 给下次选题提供有依据的建议，只把 mode=live 的记录用于决策。重新导入后需重新生成这些文件。
5. 分组时按同版位、同专栏、相同统计日龄比较。没有实际发文记录不得用稿件日期或草稿回执代替。自然日累计不能说成精确到小时的 48 小时指标。报告不自动发到任何平台。

## 命令

将下面路径换成当前工作区的真实位置。路径含空格时使用引号。目录示例均位于个人数据区。

~~~powershell
$homeData = Join-Path $env:LOCALAPPDATA 'CyberMotuo/Analytics'
$db = Join-Path $homeData 'live.sqlite3'
python -B -X utf8 scripts/analytics.py --db $db catalog 'D:/文章/本期'
python -B -X utf8 scripts/analytics.py --db $db scan
python -B -X utf8 scripts/analytics.py --db $db import 'D:/微信导出/已通知内容.xlsx'
python -B -X utf8 scripts/analytics.py --db $db status
python -B -X utf8 scripts/analytics.py --db $db export --out "$homeData/live.json"
python -B -X utf8 scripts/analytics.py --db $db feedback --out "$homeData/feedback.json"
python -B -X utf8 scripts/analytics.py --db $db history --out "$homeData/history.json"
python -B -X utf8 scripts/analytics.py --db $db report --period week --out "$homeData/周报.md"
~~~

桌面端不应要求用户逐条执行这些命令。有可用表格时由助手直接跑完、复核和交付。没有数据时先登记稿件，告诉主控目前缺少哪些统计。禁止拿模拟数据替代真实表现。

具体字段、去重边界、演示和故障处理见 [导入与复盘手册](references/import.md)。
