---
name: cyber-motuo-wechat-layout
description: >
  赛博墨拓09微信公众号图文排版。读取08素材登记表和正文锚点，生成微信HTML、移动端预览和排版质检报告；在保存草稿前触发。
---

# 09｜微信公众号图文排版

## 1. 目标与职责边界
把已通过内容质检的文章和08交付的封面、正文图片、GIF、数据图及asset-manifest.json组装成完整微信公众号图文稿。

09负责：读取文章结构与08素材登记表；校验block_id/anchor_block_id；按asset_id渲染图片/GIF；应用统一排版；生成公众号HTML、移动端预览、素材清单副本和检查报告。

09不负责重新选题、研究、改写事实、重新设计08素材、擅自删图或创建公众号草稿。正文默认锁定。

## 2. 输入契约
必需输入：
1. article-input.json：标题、栏目、作者、日期和带稳定block_id的正文块；
2. asset-manifest.json：08交付的逐图登记表；
3. manifest引用的素材文件或URL；
4. 内容质检、亚马逊隐私检查和08手机预览结果。

正文块字段：block_id、kind（lead/paragraph/chapter/highlight/quote/conclusion）、text；chapter可选subtitle。manifest的blocks必须与article-input正文block_id一一对应；anchor_text必须能在对应正文块中找到。

素材至少包含asset_id、kind、source、reader_question、representation、use_conditions、license_status、acquired_at、status、is_placeholder、alt。正文素材必须有placement.anchor_block_id和position。

封面默认embed_in_body=false，单独交给草稿模块作为封面资源。文内首图按08登记表放置；如与封面同场景/复用，必须有reuse_of_asset_id和reuse_mode，不得未经登记机械重复。

缺少manifest、素材来源、锚点或关键素材时，停止正式排版并输出缺失清单。

## 3. 两套视觉参数
### A. 赛博墨拓正式生产预设（默认）
依据08手册的手机阅读建议：正文16px、行高1.75；章节标题约20px；图注13px；图片保持原比例；图与图注4–8px，图组上下16–24px；白色背景、深色正文、单一强调色#FF6827；短段落，避免整段加粗。

### B. 新智元参考样式复刻预设
仅在明确要求复刻参考样本时使用：正文15px、行高1.75、字间距1px、左右8px、两端对齐；章节标题19px、加粗、居中；强调色#FF6827；辅助文字#888888；作者信息12px。

A是赛博墨拓默认生产参数；B是参考样本复刻参数。不能把两套参数混写成一个“精确样本值”。微信编辑器/真机测试后若调整，记录实际值和原因。

## 4. 编辑设计与阅读节奏
推荐顺序：微信标题字段（不重复写入正文，除非用户要求）→文内首图→品牌报道标签→导语→章节标题与短段落→图片/GIF/数据图→必要图注和来源→观点收束→作者信息与品牌引导。
- 图片呈现事件、证据、过程和对比；GIF展示一个动态变化；文字解释图片意义。
- 不机械地每隔固定段落插图。
- 连续两张图前说明比较对象、图后解释差异；三张以上表达同一件事时检查能否合并。
- 手机连续约两屏纯文字时，检查是否缺少读者需要的证据、动作或对比。
- 不做后台管理系统式卡片布局；不滥用彩色边框、引用框和装饰线。
- 不因排版方便改变图片顺序或删除08标记的必要图位。

## 5. 组件与模板
组件源文件位于templates/，覆盖品牌报道标签、导语、章节标题、正文段落、橙色重点、全宽图片、缩小居中图片、GIF、数据图、图注/来源、作者信息和结尾品牌引导。

公众号正文使用基础HTML和内联CSS；不依赖外部CSS/JS、远程字体、iframe或复杂脚本。移动预览外层CSS只用于本地模拟，不混入正文HTML。

## 6. 自动渲染
使用Python标准库脚本：
    python scripts/render_wechat_article.py --article article-input.json --manifest asset-manifest.json --out-dir output

输出：article.wechat.html、preview.mobile.html、layout-report.json、asset-manifest.json副本和本地素材副本。

正文素材按manifest的placement.position/order和block_id插入；分享封面不自动插入正文；占位素材只显示明确占位块，不得伪装成真实图片。本地文件路径不是微信公众号可访问地址，缺少微信可访问URL时报告必须标记wechat_ready=false。本地HTML生成不代表微信编辑器或手机端验收通过。

## 7. 自动校验
运行：
    python scripts/validate_wechat_layout.py --html output/preview.mobile.html --manifest output/asset-manifest.json --article article-input.json
    python -m unittest discover -s scripts -p "test_*.py" -v

检查block_id和anchor_text、asset_id唯一性、素材与HTML引用一一对应、封面不进入正文、重复文件复用声明、来源/日期/使用条件/授权、占位说明、本地文件存在、GIF MIME/文件签名、alt、尺寸比例和未替换模板变量。自动检查通过只代表结构和素材映射检查通过。

## 8. 微信端验收
必须在用户授权的公众号编辑环境中实际检查：导入/粘贴HTML并上传图片资源；检查标题、章节、段落、图注和图片顺序；检查GIF上传后仍动态播放，至少一张完整播放；检查图片压缩、清晰度、加载和窄屏裁切；在手机端从标题滑到结尾；记录通过/返工及具体图号。没有真实编辑器和手机预览证据时，状态必须写“待微信端验收”。

## 9. 交接给草稿模块
交付最终HTML、标题/摘要/作者、封面、正文素材、manifest和layout-report给wechat-draft。该模块只在用户确认且授权通道可用时保存草稿并回读确认，不重新排版、不改写正文、不自动发布。
