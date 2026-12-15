"""Idempotent, issue-scoped draft changes over a user-configured transport."""
import base64
import hashlib
from zipfile import BadZipFile, ZipFile
import json
import os
import re
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from issue import Stop, canon, cdn_key, gif_info, load, public_url, require, sha, snapshot

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp=tempfile.mkstemp(dir=path.parent, prefix='.review-')
    try:
        with os.fdopen(fd, 'w', encoding='utf8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextmanager
def exclusive(path):
    """Only an online request or explicit evidence entry obtains a local account lock."""
    path.parent.mkdir(parents=True,exist_ok=True)
    with open(path,'a+b') as f:
        try:
            if os.name=='nt':
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            raise Stop('同账号正在处理，请稍后先回读') from None
        yield


def bridge_call(args, op, payload):
    require(args.bridge and Path(args.bridge).is_file(), '需要受信任的本机 Python 桥接脚本')
    if op not in ('draft/get','draft/batchget','gif/get'):
        require(args.command=='save' and args.confirm_issue==args.issue_id,'仅已授权的 save 可写草稿')
    request={'protocol':1,'account':args.account,'op':op,'mode':args.command,
             'issue_id':args.issue_id,'confirmed_issue':getattr(args,'confirm_issue',None),'payload':payload}
    try:
        proc=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(args.bridge).resolve())],
                            input=json.dumps(request,ensure_ascii=False).encode(),timeout=150,
                            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        require(proc.returncode==0,op+' 桥接未成功，请先回读')
        response=json.loads(proc.stdout)
    except (OSError,ValueError,subprocess.TimeoutExpired):
        raise Stop(op+' 响应不明，请先回读') from None
    if response.get('ok') is not True:
        code=response.get('wechat_code')
        if type(code) is int:
            raise Declined(op+' 微信返回错误 '+str(code))
        raise Stop(op+' 未取得可用响应，不重试写入')
    require(isinstance(response.get('result'),dict),'桥接响应格式错误')
    return response['result']


class Declined(Stop):
    """A definite official rejection is distinct from a timeout."""


def clean_id(value):
    require(isinstance(value,str) and re.fullmatch(r'[-.A-Za-z0-9_+/=]{1,512}',value), '无效的素材标识')
    return value


def comparable(article):
    return sha([article.get(k) for k in ('title','author','digest','thumb_media_id')]+[snapshot(article['content'])])


def media_key(asset):
    return ('cover:' if asset['kind'] in ('wide','square') else 'body:')+asset['hash']


def titles_match(api, titles):
    names={canon(t) for t in titles}
    total=None
    seen,matched=set(),set()
    while True:
        page=api('draft/batchget',{'offset':len(seen)})
        count=page['total']
        require(type(count) is int and count>=0 and (total is None or count==total),'查重期间草稿数量发生变化')
        total=count
        for row in page['items']:
            did=clean_id(row['id'])
            require(did not in seen and row['titles'],'草稿列表不完整，已停止')
            seen.add(did)
            if any(canon(t) in names for t in row['titles']):matched.add(did)
        if len(seen)==total:return matched
        require(page['items'] and len(seen)<total,'草稿列表异常，已停止')


def project(item, cache):
    m=item['meta']
    assets=item['assets']
    urls=iter(public_url(cache[media_key(assets[k])],True) for k in m['inline'])
    from html import escape
    raw=re.sub(r'\{\{IMAGE\}\}',lambda _:escape(next(urls),quote=True),item['template'])
    return dict(article_type='news',title=m['title'],author=m['author'],digest=m['digest'],content=raw,
                thumb_media_id=clean_id(cache[media_key(assets[m['selected']])]))


def prepare_media(issue, state, api, commit):
    cache=state['cache']
    for article in issue['articles']:
        m=article['meta']
        for key in [m['selected'],*m['inline']]:
            asset=article['assets'][key]
            entry=media_key(asset)
            if entry in cache:continue
            content=asset['path'].read_bytes()
            require(sha(content)==asset['hash'],'上传前文件已变化，请重新预览')
            obj={'blob':base64.b64encode(content).decode('ascii')}
            if key==m['selected']:
                cache[entry]=clean_id(api('upload/cover',obj)['id'])
            else:
                cache[entry]=public_url(api('upload/inline',obj)['url'],True)
            commit()


def legacy_fingerprint(issue):
    """Check every original upload byte before attaching existing CDN IDs to local hashes."""
    digest=hashlib.sha256()
    for index,item in enumerate(issue['articles'],1):
        archive=issue['root']/f'{index}.zip'
        require(archive.is_file() and not archive.is_symlink() and archive.stat().st_size<=64*1024**2,
                f'缺少旧版 {index}.zip 原件或包无效，需人工核对，不能绑定')
        m=item['meta']
        count=iter(range(len(m['inline'])))
        body=re.sub(r'\{\{IMAGE\}\}',lambda _: '{{IMAGE_'+str(next(count))+'}}',item['template'])
        try:
            with ZipFile(archive) as z:
                files=z.namelist()
                require(len(files)==len(set(files)) and sum(x.file_size for x in z.infolist())<=64*1024**2
                        and z.getinfo('manifest.json').file_size<=256*1024,'旧版 ZIP 目录无效')
                old=json.loads(z.read('manifest.json'))
                require(old['title']==m['title'] and old['author']==m['author'] and old['digest']==m['digest']
                        and old['html']==body, f'旧版第 {index} 篇标题、作者、摘要或正文不符，需人工核对')
                article=dict(article_type='news',title=m['title'],author=m['author'],digest=m['digest'],content=body)
                digest.update(bytes.fromhex(sha(article)))
                names=[old['cover'],*old['images']]
                keys=[m['selected'],*m['inline']]
                require(len(names)==len(keys) and len(names)==len(set(names)) and
                        set(files)==set(names)|{'manifest.json'}, '旧版 ZIP 图片清单不符')
                for name,key in zip(names,keys):
                    recorded=hashlib.sha256(z.read(name))
                    local=item['assets'][key]
                    require(recorded.hexdigest()==local['hash']==sha(local['path'].read_bytes()),
                            f'旧版第 {index} 篇 {key} 原件字节不符，需人工核对，不能绑定')
                    digest.update(recorded.digest())
        except (BadZipFile,RuntimeError,ValueError,OSError,KeyError,TypeError,StopIteration):
            raise Stop(f'旧版 {index}.zip 不可核验，需人工核对，不能绑定') from None
    return digest.hexdigest()


def bind_legacy(issue, receipt, materials):
    assets=load(materials)
    require(assets['issue_id']==issue['issue_id'],'旧素材与当前期号有差异')
    require(assets.get('package')==legacy_fingerprint(issue),'旧版原始 ZIP 指纹与上传记录不符，不能绑定')
    old=load(receipt) if receipt else {}
    if old:
        require(old['issue_id']==issue['issue_id'] and old.get('fingerprint')
                and old['fingerprint']==assets.get('package'), '旧回执与素材的期号或指纹有差异')
        require(old['titles']==[a['meta']['title'] for a in issue['articles']], '请先使用旧版完整交付原件绑定，再换稿')
    cache={}
    for a,c,links in zip(issue['articles'],assets['covers'],assets['images'],strict=True):
        m=a['meta']
        cache[media_key(a['assets'][m['selected']])]=clean_id(c)
        for k,url in zip(m['inline'],links,strict=True):
            cache[media_key(a['assets'][k])]=public_url(url,True)
    return (clean_id(old['media_id']) if old.get('media_id') else None),cache


def check_gifs(issue, cache, api):
    results=[]
    for item in issue['articles']:
        for key in item['gifs']:
            asset=item['assets'][key]
            url=public_url(cache[media_key(asset)],True)
            data=base64.b64decode(api('gif/get',{'url':url})['blob'],validate=True)
            got=gif_info(data)
            require(all(asset[k]==got[k] for k in ('frames','durations_ms','loop')),
                    item['meta']['role']+':'+key+' 微信转码后的帧数、时长或循环有变化')
            results.append(dict(key=item['meta']['role']+':'+key,frames=got['frames'],
                                duration_ms=sum(got['durations_ms']),loop=got['loop'],cdn_sha256=sha(data)))
    return results


def run_draft(issue, state, api, commit, save=False, legacy=None):
    """Validate all unrelated slots before changing any, including after recovery."""
    require(not issue.get('test_only'),'测试批次禁止联网')
    require(not state.get('pending') or issue['fingerprint']==state['pending']['fingerprint'],
            '存在结果不明的旧版本，先使用相同版本 readback')
    fingerprint=issue['fingerprint']
    items=issue['articles']
    metas=[a['meta'] for a in items]
    titles=[m['title'] for m in metas]
    draft_id=state.get('draft_id')
    pending=state.get('pending')
    state['readback']=None
    commit()
    if legacy:
        require(not save and not draft_id and not pending,'已绑定期号不能重新接管')
        state['legacy_required']=True
        commit()
        draft_id,state['cache']=bind_legacy(issue,*legacy)
        if not draft_id:
            candidates=titles_match(api,titles)
            require(len(candidates)==1,'没有唯一的同标题旧稿，需要核对原稿，不自动新建')
            draft_id=next(iter(candidates))
    if not draft_id and not legacy:
        require(not state.get('legacy_required') and not (issue['root']/'微信草稿回执.json').exists(),'发现历史回执，请先用 readback 绑定')
    if save or (pending and pending['action']=='create'):
        matches=titles_match(api,titles)
        if not draft_id and pending:
            require(len(matches)==1, '前次建稿结果未确认，禁止再次建稿；请核查后台')
            draft_id=next(iter(matches))
        require(not (matches-{draft_id}), '有同标题草稿，禁止新建或覆盖，请先核实并绑定原件')
    actions=[]
    def fetch():
        rows=api('draft/get',{'media_id':draft_id})['articles']
        require(isinstance(rows,list) and len(rows)==3, '未读到同一草稿的三个独立条目')
        return rows
    slots=fetch() if draft_id else []
    if slots and state.get('live'):
        now_hashes=[sha(x) for x in slots]
        for i,old in enumerate(state['live']):
            if old==now_hashes[i]:continue
            if pending and pending.get('index')==i and comparable(slots[i])==pending['target']:
                continue
            raise Stop('后台第 '+str(i+1)+' 篇有人工改动，不覆盖，请核对本地版本')
    if save:
        require(not (issue['root']/'TEST_ONLY').exists() and not any(
            (a['folder']/'TEST_ONLY').exists() or load(a['folder']/'article-input.json').get('test_only')
            for a in items),'TEST_ONLY 测试批次禁止写入')
        for article in items:
            for k in [article['meta']['selected'],*article['meta']['inline']]:
                entry=article['assets'][k]
                if entry['kind']=='gif':continue
                path=entry['path']
                with path.open('rb') as f:
                    require(f.read(8).startswith((b'\xff\xd8\xff',b'\x89PNG\r\n\x1a\n')),'微信写入前请将静态素材另存为 JPEG 或 PNG')
                if entry['kind']=='still':
                    require(path.stat().st_size<1024*1024,'静态正文图超过上传大小，请先压缩再校验')
        prepare_media(issue,state,api,commit)
    try:desired=[project(a,state['cache']) for a in items]
    except KeyError:raise Stop('缺少对应版本的上传记录，无法核实回读') from None
    target=[comparable(a) for a in desired]
    if pending:
        if pending['action']=='update':
            i=pending['index']
            require(comparable(slots[i])==pending['target'], '前次更新未确认，禁止盲重写，请核查后台')
        else:
            require([comparable(x) for x in slots]==target,'前次建稿与回读不一致')
        state.update(draft_id=draft_id,live=[sha(x) for x in slots],pending=None)
        commit()
    if not draft_id:
        require(save,'未绑定草稿，先预览或使用旧回执接管')
        require(not titles_match(api,titles),'上传期间出现同标题草稿，请核实后再操作')
        state['pending']=dict(action='create',fingerprint=fingerprint)
        commit()
        try:
            draft_id=clean_id(api('draft/add',{'articles':desired})['id'])
        except Declined:
            state['pending']=None
            commit()
            raise
        state['draft_id']=draft_id
        commit()
        slots=fetch()
        actions.append('create')
    elif save:
        require(state.get('live'),'无已核对的历史版本，不覆盖')
        for i,expected in enumerate(target):
            content_changed=state.get('delivered') and state['delivered'][i]['body_sha256']!=metas[i]['body_sha256']
            if comparable(slots[i])==expected and not content_changed:continue
            fresh=fetch()
            require([sha(x) for x in fresh]==[sha(x) for x in slots], '更新期间检测到人工改动')
            old=slots[i]
            require(not old.get('content_source_url') and not (old.get('product_info') or {}).get('product_list'),
                    '存在已关联的原文链接或商品，请在编辑器中保留并手动核对')
            article=dict(desired[i])
            for flag in ('need_open_comment','only_fans_can_comment'):
                if old.get(flag) is not None:article[flag]=old[flag]
            state['pending']=dict(action='update',fingerprint=fingerprint,index=i,target=expected)
            commit()
            try:
                answer=api('draft/update',dict(media_id=draft_id,index=i,articles=article))
                require(answer.get('updated') is True,'更新响应不明，请先回读')
            except Declined:
                state['pending']=None
                commit()
                raise
            current=fetch()
            require(comparable(current[i])==expected and all(sha(x)==sha(slots[j]) for j,x in enumerate(current) if j!=i),
                    '更新后对应条目或其他版位变化，请核对原草稿')
            state.update(live=[sha(x) for x in current],pending=None)
            commit()
            slots=current
            actions.append('update:'+metas[i]['role'])
    require([comparable(x) for x in slots]==target, '回读的标题、作者、摘要、正文、图位或封面不符，不得另建')
    require(len({x['thumb_media_id'] for x in slots})==3,'三个版位不能共用封面')
    links=[cdn_key(state['cache'][media_key(a['assets'][key])]) for a in items for key in a['gifs']]
    require(len(set(links))==len(links),'不同 GIF 不能映射为同一微信资源')
    state.update(draft_id=draft_id,pending=None,live=[sha(x) for x in slots])
    commit()
    gif_results=check_gifs(issue,state['cache'],api)
    state.update(readback=dict(at=now(),fingerprint=fingerprint,gifs=gif_results),
                 delivered=metas,actions=actions or ['adopt' if legacy else 'readback'])
    if not state['history'] or state['history'][-1]['fingerprint']!=fingerprint:
        state['history'].append(dict(at=now(),fingerprint=fingerprint,actions=state['actions'],
                                     titles=titles,article_hashes=[sha(m) for m in metas]))
    commit()
