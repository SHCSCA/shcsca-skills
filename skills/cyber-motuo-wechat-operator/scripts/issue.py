"""Read local 09 bundles without changing their bodies, manifests or review flags."""
import hashlib
import io
import json
import re
import unicodedata
from pathlib import Path
from lxml.etree import ParserError
from urllib.parse import parse_qsl, urlsplit

from lxml import html
from PIL import Image

ROLES = ('lead', 'support_1', 'support_2')
COLUMNS = ('AI 前沿解读', 'AI 深度实测', 'AI 工具与教程', 'AI 商业探索', 'AI 电商实战')
MIB = 1024 * 1024


class Stop(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Stop(message)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(value):
    if not isinstance(value, bytes):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(value).hexdigest()


def canon(value):
    return re.sub(r'[\s\u200b\ufeff]+', '', unicodedata.normalize('NFC', value or ''))


def public_url(value, cdn=False):
    u = urlsplit(value)
    require(u.scheme in ('http', 'https') and u.hostname and not u.username and not u.password
            and not u.fragment and not any(re.search(r'(?i)token|secret|signature|cookie|credential|api.?key|^sig$|^key$', k)
                                           for k, _ in parse_qsl(u.query)), '拒绝非公开地址或带凭据的链接')
    if cdn:
        require(u.hostname in ('mmbiz.qpic.cn', 'mmbiz.qlogo.cn') and not u.port, '图片不是微信 CDN 地址')
    return value


def cdn_key(value):
    return re.sub(r'/(?:0|[1-9]\d{1,3})$', '', urlsplit(public_url(value, True)).path.rstrip('/'))


def gif_info(blob):
    require(len(blob) <= 10 * MIB, 'GIF 超过 10 MiB，请在上传前优化')
    with Image.open(io.BytesIO(blob)) as im:
        require(im.format == 'GIF' and getattr(im, 'is_animated', False), '动图需要真实多帧 GIF')
        loop = im.info.get('loop')
        durations, changes = [], []
        for index in range(im.n_frames):
            im.seek(index)
            durations.append(im.info.get('duration', 0))
            changes.append(sha(im.convert('RGBA').tobytes()))
    require(len(set(changes)) > 1 and sum(durations) > 0 and loop == 0, 'GIF 需要不同画面、播放时长和无限循环')
    return {'frames': len(durations), 'durations_ms': durations, 'loop': loop, 'pixels': sha(changes)}


def local_file(folder, name):
    require(name and not Path(name).is_absolute() and not urlsplit(name).scheme, '请使用交付目录内的相对路径')
    path = (folder / name).resolve()
    require(path.is_relative_to(folder.resolve()) and path.is_file(), '缺少素材或路径离开交付目录')
    return path


def inspect(folder, name, kind):
    path = local_file(folder, name)
    content = path.read_bytes()
    asset = {'path': path, 'hash': sha(content), 'kind': kind}
    if kind == 'gif':
        asset.update(gif_info(content))
    else:
        with Image.open(io.BytesIO(content)) as im:
            im.load()
            require(im.format in ('JPEG', 'PNG', 'WEBP') and not getattr(im, 'is_animated', False), '静态图片格式异常')
            if kind in ('wide', 'square'):
                require(im.width == im.height if kind == 'square' else abs(im.width/im.height-2.35) <= .035,
                        '封面宽高比不符，横版需约 2.35:1，方版需 1:1')
    return asset


def root_for(raw):
    try:
        root = html.fragment_fromstring(raw, create_parent='div')
    except ParserError:
        raise Stop('HTML 为空或解析失败') from None
    for node in root.iter():
        require(node.tag not in ('script', 'iframe', 'form', 'object', 'embed', 'style', 'link', 'input', 'base'),
                '文章包含不兼容的活跃内容')
        require(not any(k.lower().startswith('on') for k in node.attrib), '文章包含交互脚本')
        if node.get('href'):
            public_url(node.get('href'))
    return root


def snapshot(raw):
    """Ignore attribute normalization. Keep image position relative to actual visible text."""
    root = root_for(raw)
    parts, images = [], []
    links=[(a.get('href'),canon(a.text_content())) for a in root.xpath('.//a[@href]')]
    for img in root.iter('img'):
        url = img.get('data-src') or img.get('src')
        images.append(cdn_key(url))
        img.tail = '\ufdd0' + (img.tail or '')
    parts = [canon(t) for t in root.text_content().split('\ufdd0')]
    return sha([parts, images, links])


def column_for(article):
    name = article.get('column')
    if name in COLUMNS:
        return name, 'assigned'
    require(article['pipeline_version'] == '2.4.0', 'V3 文章必须指定五个主专栏之一')
    if article.get('article_archetype') in ('tool_sharing', 'methodology_sharing'):
        return COLUMNS[2], 'suggested'
    if article.get('source_level') == 'L1':
        return COLUMNS[1], 'suggested'
    if '电商' in str(article.get('content_pillar', '')):
        return COLUMNS[4], 'suggested'
    if '商业' in str(article.get('content_pillar', '')):
        return COLUMNS[3], 'suggested'
    return COLUMNS[0], 'suggested'


def read_article(folder, role):
    a, m, r = [load(folder / name) for name in ('article-input.json','asset-manifest.json','layout-report.json')]
    raw = (folder/'article.wechat.html').read_text('utf-8-sig')
    version = a['pipeline_version']
    require(version in ('2.4.0', '3.0.0'), '仅支持 2.4.0 或 3.0.0')
    for field in ('issue_id','article_id','batch_role','pipeline_version'):
        require(a[field] and a[field] == m[field] == r[field], '输入、清单和报告不一致 '+field)
    require(a['batch_role']==role and a['article_tier']==m['article_tier']==('deep_feature' if role=='lead' else 'quick_take'), '版位或稿型不符')
    require(a['title']==r['article_title']==m['article_title'] and all(canon(a[k]) for k in ('title','author','summary','engagement_question','follow_prompt')), '标题、作者、摘要或尾区缺失')
    require(r.get('validation_errors')==[] and r.get('local_preview_ready') and r.get('footer_verified')
            and r.get('writer_gate_passed') and not r.get('placeholder_asset_ids')
            and a.get('production_status')!='demo_fixture', '09 尚未通过本地单篇检查')
    require(a['body'] and m['assets'] and not any(x.get('is_placeholder') is not False for x in m['assets']), '无正文或存在占位素材')
    root = root_for(raw)
    nodes = root.xpath('.//*[@data-block-id]')
    require([n.get('data-block-id') for n in nodes]==[b['block_id'] for b in a['body']], '段落顺序与正文不匹配')
    for node,b in zip(nodes,a['body']):
        text = b['text'].replace(' / ','') if b['kind']=='chapter' else b['text']
        require(canon(node.text_content()) == canon(text), '已排版文本与定稿不符 '+b['block_id'])
    foot = root.xpath('.//*[@data-component="fixed-follow-hook"]')
    require(len(foot)==1 and foot[0] is root[-1] and not canon(foot[0].tail), '文末尾区缺失或重复')
    require([x.get('data-component') for x in foot[0]]==['reader-engagement','brand-follow-card'],
            '互动和关注区数量或顺序不符')
    require(not canon(root.text) and all(not canon(x.tail) and
            (x is foot[0] or x.get('data-block-id') or x.get('data-asset-id')) for x in root),
            '发现清单以外的正文、图片或尾区')
    for typ,key in [('reader-engagement','engagement_question'),('brand-follow-card','follow_prompt')]:
        matches = root.xpath('.//*[@data-component=$kind]', kind=typ)
        expected = canon(a[key])
        require(len(matches)==1 and matches[0].getparent() is foot[0] and expected in canon(matches[0].text_content())
                and canon(root.text_content()).count(expected)==1,'尾区文案重复或不一致 '+typ)
    covers=[x for x in m['assets'] if x['kind']=='cover']
    require(len(covers)==1 and covers[0].get('embed_in_body') is False, '每篇需一个双封记录')
    c=covers[0]
    mode, short = c.get('cover_text_mode', 'short'), c.get('cover_short_title')
    require(mode in ('short', 'scene') and mode == a.get('cover_text_mode', mode) == m.get('cover_text_mode', mode),
            '封面用字模式无效或不匹配')
    if mode == 'scene':
        require(version == '3.0.0' and short == '', '场景封面需明确填写空字符串')
    else:
        require(isinstance(short, str) and 2 <= len(canon(short)) <= 8, '封面短字需 2–8 字')
    require(a.get('cover_short_title', short) == short, '短字与文章不一致')
    assets={k:inspect(folder,c[v],k) for k,v in [('wide','file'),('square','square_file')]}
    require(assets['wide']['hash']!=assets['square']['hash'],'双封不得使用同一文件')
    media=[x for x in m['assets'] if x.get('embed_in_body')]
    indexed={v['asset_id']:v for v in media}
    images=root.xpath('.//img')
    require(len(media)==len(indexed)==len(images)==r['embedded_asset_count'], '实际图数与清单不匹配')
    inline=[]
    for img in images:
        parent=img.getparent()
        key=parent.get('data-asset-id')
        require(key in indexed,'图位缺失或重复')
        entry=indexed.pop(key)
        require(parent.get('data-anchor-block-id')==entry['placement']['anchor_block_id'], '图锚点被修改')
        src=img.get('src')
        require(src and src in (entry['file'],entry.get('url')) and not img.get('data-src'), '正文图片来源不一致')
        if urlsplit(src).scheme:
            public_url(src, True)
        if entry.get('url'):
            public_url(entry['url'])
        asset=inspect(folder,entry['file'],'gif' if entry['kind']=='gif' else 'still')
        require(key not in assets and ':' not in key,'重复或无效的素材编号')
        assets[key]=asset
        inline.append(key)
    gifs=[k for k in inline if assets[k]['kind']=='gif']
    require(len(gifs)>=2 and set(gifs)==set(r['gif_asset_ids']), '每篇至少两段独立 GIF，且与报告一致')
    require(not ({assets['wide']['hash'], assets['square']['hash']} & {assets[k]['hash'] for k in inline}), '封面不可作为正文图重复嵌入')
    template=re.sub(r'(<img\b[^>]*?\bsrc=")[^"]+(")',r'\1{{IMAGE}}\2',raw,flags=re.I)
    require(template.count('{{IMAGE}}')==len(inline),'图位模板无法安全映射')
    col,source=column_for(a)
    meta=dict(article_id=a['article_id'],role=role,title=a['title'],author=a['author'],digest=a['summary'],
              column=col,column_source=source,cover_short_title=c['cover_short_title'],selected='wide' if role=='lead' else 'square',
              body_sha256=sha(template.encode()),inline=inline,assets={k:v['hash'] for k,v in assets.items()})
    if mode == 'scene':
        meta['cover_text_mode'] = mode
    return dict(issue=a['issue_id'],version=version,meta=meta,question=canon(a['engagement_question']).rstrip('？?！!。'),
                assets=assets,template=template,gifs=gifs,folder=folder,body_text=canon(''.join(b['text'] for b in a['body'])),
                test_only=any(x.get('test_only') for x in (a,m,r)) or (folder/'TEST_ONLY').exists())


def read_issue(directory):
    directory=Path(directory).resolve()
    articles=[]
    for role in ROLES:
        try:
            articles.append(read_article(directory/role, role))
        except Stop as exc:
            raise Stop(role+' · '+str(exc)) from None
    require(len({i['issue'] for i in articles})==len({i['version'] for i in articles})==1,'三篇期号或版本不一致')
    for key in ('article_id','title','body_sha256'):
        require(len({canon(item['meta'][key]) for item in articles})==3,'三篇重复 '+key)
    require(len({a['body_text'] for a in articles})==3,'三篇正文重复')
    require(len({a['question'] for a in articles})==3,'互动问题重复')
    all_media=[a['assets'][k] for a in articles for k in ['wide','square',*a['gifs']]]
    require(len({item.get('pixels',item['hash']) for item in all_media})==len(all_media),'跨篇重复使用封面或 GIF')
    issue_id=articles[0]['issue']
    version=articles[0]['version']
    fingerprint=sha([issue_id,version,[a['meta'] for a in articles]])
    test_only=bool((directory/'TEST_ONLY').exists() or any(a['test_only'] for a in articles))
    return dict(articles=articles,issue_id=issue_id,version=version,fingerprint=fingerprint,root=directory,test_only=test_only)
