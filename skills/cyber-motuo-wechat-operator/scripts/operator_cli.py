"""Process an ordered WeChat draft issue. Default mode: no network, no writes."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from delivery import atomic, bridge_call, exclusive, now, run_draft
from issue import Stop, load, read_issue, require, sha

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_STATE=Path.home()/'.cyber-motuo'/'wechat'


def parse(argv):
    p=argparse.ArgumentParser(description='赛博墨拓 · 公众号草稿及手机验收，不包括发布')
    p.add_argument('command',nargs='?',choices=('preview','save','readback','verify','accept'),default='preview')
    p.add_argument('--issue-dir',type=Path,required=True,help='含 lead、support_1、support_2 的交付目录')
    p.add_argument('--account',required=True,help='授权服务使用的账号名称')
    p.add_argument('--state',type=Path,default=DEFAULT_STATE,help='私有状态目录，不随交付包共享')
    p.add_argument('--out',type=Path,help='另存公开核验 JSON，避免覆盖历史')
    p.add_argument('--bridge',type=Path,help='经用户授权的本机 Python 桥接脚本')
    p.add_argument('--confirm-issue',help='save 使用，本次授权期号须一致')
    p.add_argument('--legacy-receipt',type=Path,help='readback 接管旧版的草稿回执')
    p.add_argument('--legacy-assets',type=Path,help='配套素材上传记录')
    p.add_argument('--key',help='verify 单项验收 key')
    p.add_argument('--sha256',help='verify 对照计划中素材原件哈希')
    p.add_argument('--evidence',type=Path,help='真实验收截图、录屏或逐项检查记录')
    p.add_argument('--device',help='手机型号、系统与微信版本')
    p.add_argument('--reviewer',help='检查人员或审阅代号')
    return p.parse_args(argv)


def validate_editorial(issue):
    require(issue['version']=='3.0.0','旧版仅供预览和回读接管，需按 V3 复核后再保存')
    checker=ROOT.parent/'cyber-motuo-content-pipeline'/'scripts'/'editorial.py'
    require(checker.is_file(),'缺少内容生产 Skill 的 editorial.py，不能提交')
    layout=checker.parents[1]/'child_skills'/'wechat-layout'/'scripts'/'validate_wechat_layout.py'
    require(layout.is_file(),'缺少 09 排版校验器')
    for article in issue['articles']:
        folder=article['folder']
        check=subprocess.run([sys.executable,'-B','-X','utf8',str(layout),
                              '--html',str(folder/'article.wechat.html'),'--manifest',str(folder/'asset-manifest.json'),
                              '--article',str(folder/'article-input.json')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=120)
        require(check.returncode==0,article['meta']['role']+' 09 重新校验未通过')
        r=subprocess.run([sys.executable,'-B','-X','utf8',str(checker),'audit',str(article['folder']),'--strict'],
                         stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=120)
        require(r.returncode==0 and json.loads(r.stdout).get('status')=='pass',
                article['meta']['role']+' 编辑审核未通过，运行 editorial.py audit 文章目录 --strict 查看')


def mobile_plan(issue,state):
    marks=state['phone']
    returned={g['key']:g['cdn_sha256'] for g in (state.get('readback') or {}).get('gifs',[])}
    rows=[]
    for a in issue['articles']:
        m=a['meta']
        for key in ['wide','square',*a['gifs']]:
            v=a['assets'][key]
            ident=m['role']+':'+key
            stamp=[state.get('draft_id'),m['article_id'],ident,v['hash']]
            if v['kind']=='gif':
                stamp+=[returned.get(ident)]
            else:
                stamp+=[m['title'],m['cover_short_title']]
            binding=sha(stamp)
            proof=marks.get(ident,{})
            proof_path=Path(proof.get('path',''))
            ok=bool(proof.get('binding')==binding and proof_path.is_file()
                    and sha(proof_path.read_bytes())==proof.get('evidence_sha'))
            rows.append(dict(key=ident,role=m['role'],kind=v['kind'],sha256=v['hash'],binding=binding,verified=ok))
    return rows


def verify_item(args,issue,state):
    require((state.get('readback') or {}).get('fingerprint')==issue['fingerprint'] and not state.get('pending'),
            '请先真实回读当前草稿版本')
    row=next((r for r in mobile_plan(issue,state) if r['key']==args.key),None)
    require(row and args.sha256==row['sha256'],'需要计划中的 --key 及当前素材的 --sha256')
    path=args.evidence
    if row['kind']=='gif':
        require(path and path.suffix.lower() in ('.mov','.mp4','.md','.txt','.pdf'),'GIF 验收需录屏或明确的实播检查记录，静态截屏不够')
    require(path and path.is_file() and path.stat().st_size>0 and path.suffix.lower() in
            ('.png','.jpg','.jpeg','.webp','.heic','.mp4','.mov','.md','.txt','.pdf'),'需要有效真机验收材料')
    require(args.device and args.device.strip() and args.reviewer and args.reviewer.strip(),'请填写真机及验收人')
    state['phone'][args.key]=dict(at=now(),binding=row['binding'],device=args.device,reviewer=args.reviewer,
                                  path=str(path.resolve()),evidence_sha=sha(path.read_bytes()))


def summarize(args,issue,state):
    rows=mobile_plan(issue,state)
    read=(state.get('readback') or {}).get('fingerprint')==issue['fingerprint'] and not state.get('pending')
    todo=[x for x in rows if not x['verified']]
    formal=bool(not issue.get('test_only') and read and not todo and state.get('accepted')==issue['fingerprint'])
    status=('accepted' if formal else 'pending_readback' if state.get('pending') else
            'draft_readback_pending_phone' if read and todo else 'pending_acceptance' if read else 'local_preview_ready')
    items=[]
    for i,item in enumerate(issue['articles']):
        m=item['meta']
        changes=['not_bound']
        if state.get('delivered'):
            old=state['delivered'][i]
            changes=[k for k in m if m[k]!=old.get(k)]
        items.append(dict(role=m['role'],article_id=m['article_id'],title=m['title'],column=m['column'],
                          column_source=m['column_source'],images=len(m['inline']),gifs=len(item['gifs']),
                          selected_cover=m['selected'],changes=changes))
    tips=[{'role':a['role'],'collection':a['column'],'status':'manual_check',
           'checks':['确认主合集与连续阅读','核对真实作者和转载权利，有资格才声明原创','按实际账号能力确认赞赏设置','核对主从位置、封面裁切及动图实播']} for a in items]
    return dict(status=status,test_only=issue.get('test_only',False),account=args.account,issue_id=issue['issue_id'],version=issue['version'],
                fingerprint=issue['fingerprint'],draft_readback=bool(read),formal_ready=formal,
                readback_at=(state.get('readback') or {}).get('at') if read else None,
                draft_bound=bool(state.get('draft_id')),published=False,actions=state.get('actions',[]) if read else [],
                published_by_operator=False,articles=items,checklist=tips,pending_mobile=todo,
                verified_mobile_count=len(rows)-len(todo),revision_count=len(state['history']),
                legacy_receipt_present=(issue['root']/'微信草稿回执.json').exists(),
                next_step='请先回读，不要重建' if state.get('pending') else '待逐项真机检查' if read and todo else
                          '待编辑确认，无自动发布动作' if formal else '等待 accept' if read else '本地预览，不代表已提交')


def process(args):
    require(args.account.strip() and len(args.account)<128,'请输入有效账号名称')
    require(not args.out or not args.out.exists(),'输出文件已存在，请换文件名')
    issue=read_issue(args.issue_dir)
    args.issue_id=issue['issue_id']
    require(args.command=='preview' or not issue.get('test_only'), 'TEST_ONLY 仅供本地测试，禁止写入或绑定真实草稿')
    if args.command=='save':
        require(args.confirm_issue==args.issue_id,'需按本批明确授权提供 --confirm-issue')
        validate_editorial(issue)
    legacy=None
    if args.legacy_receipt or args.legacy_assets:
        require(args.command=='readback' and args.legacy_assets,'接管需 readback 指定上传记录；没有 ID 时须唯一候选及实际素材核对')
        legacy=(args.legacy_receipt,args.legacy_assets)
    private=args.state.expanduser()/sha(args.account)
    path=private/(sha(args.issue_id)+'.json')
    def get_state():
        state=load(path) if path.exists() else dict(schema=1,account=args.account,issue_id=args.issue_id,
                                                   history=[],phone={},cache={})
        require(state['account']==args.account and state['issue_id']==args.issue_id and state['schema']==1,'本地状态不匹配')
        return state
    if args.command=='preview':
        return summarize(args,issue,get_state())
    if args.command in ('save','readback'):
        require(args.bridge and args.bridge.is_file(),'没有授权桥接，尚未访问微信')
    with exclusive(private/'.lock'):
        state=get_state()
        def commit():atomic(path,state)
        if args.command in ('save','readback'):
            run_draft(issue,state,lambda op,payload:bridge_call(args,op,payload),commit,args.command=='save',legacy)
        elif args.command=='verify':
            verify_item(args,issue,state)
            state['accepted']=None
            commit()
        elif args.command=='accept':
            status=summarize(args,issue,state)
            if status['draft_readback'] and not status['pending_mobile'] and issue['version']=='3.0.0':
                validate_editorial(issue)
                state['accepted']=issue['fingerprint']
                state['accepted_at']=now()
                commit()
            else:
                status['status']='acceptance_blocked'
                status['next_step']='须 V3 编辑审核、同一版本草稿回读及所有真机项通过'
                return status
        return summarize(args,issue,state)


def main():
    args=parse(sys.argv[1:])
    try:
        result=process(args)
        if args.out:atomic(args.out,result)
        code=2 if result['status']=='acceptance_blocked' else 0
    except (Stop,OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,subprocess.TimeoutExpired) as exc:
        result={'status':'blocked','published_by_operator':False,'reason':str(exc) if isinstance(exc,Stop) else '输入或依赖异常，请核对文件及版本（'+type(exc).__name__+'）'}
        code=2
    sys.stdout.buffer.write((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode())
    return code

if __name__=='__main__':
    sys.exit(main())
