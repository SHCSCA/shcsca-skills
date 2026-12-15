"""One issue command. Defaults to local-only. Online work always uses the operator."""
from __future__ import annotations
import argparse, json, subprocess, sys
from pathlib import Path
from pipeline import assemble, OP, AN, dump

def invoke(script, args, target):
    r=subprocess.run([sys.executable,'-B','-X','utf8',str(script),*map(str,args)],
                     capture_output=True, encoding='utf8')
    try:val=json.loads(r.stdout)
    except (ValueError,TypeError):val={'status':'error','reason':'子命令执行失败。请查看本机依赖或输入格式。'}
    dump(target,val)
    if r.returncode:raise ValueError(str(val.get('reason','未完成，请查看 '+target.name))[:180])
    return val

def process(opt):
    stage=assemble(opt.issue_dir,opt.out,opt.render,opt.list_image)
    report={'issue_id':stage['issue_id'],'editorial':stage['status'],'remote':'not_requested',
            'published':False,'registered':False,'pending_mobile':len(stage['preflight']['pending_mobile'])}
    if opt.save or opt.center:
        if not stage['eligible_for_preview_save']:
            raise ValueError('未获有效的正式稿件审核记录。参见验收.json。无线上写入或数据登记。')
    if opt.save:
        if opt.confirm_issue!=stage['issue_id'] or not opt.bridge or not opt.bridge.is_file():
            raise ValueError('保存预览需要同一期号的授权及可用桥接。尚未调用微信。')
        args=['save','--issue-dir',opt.issue_dir,'--account','赛博墨拓','--confirm-issue',opt.confirm_issue,'--bridge',opt.bridge]
        if opt.state:args+=['--state',opt.state]
        op=invoke(OP,args,opt.out/'运营结果.json')
        report['remote']=op['status']
        report['pending_mobile']=len(op['pending_mobile'])
        if not op.get('draft_readback'):
            raise ValueError('写入状态待回读，沿用原期号读取，不要新建。')
        dump(opt.out/'本期进度.json',report)
    if opt.center:
        invoke(AN,['--root',opt.center,'--issue',opt.issue_dir],opt.out/'登记结果.json')
        report['registered']=True
    dump(opt.out/'本期进度.json',report)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--issue-dir',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--render',action='store_true')
    p.add_argument('--list-image',action='store_true')
    p.add_argument('--save',action='store_true',help='已获授权时保存同一期的预览草稿')
    p.add_argument('--confirm-issue')
    p.add_argument('--state',type=Path)
    p.add_argument('--bridge',type=Path)
    p.add_argument('--center',type=Path,help='本机运营中心目录，登记稿件与刷新反馈')
    a=p.parse_args()
    if not a.save and (a.bridge or a.confirm_issue or a.state):p.error('请勿在离线检查中指定线上参数。')
    try:r=process(a)
    except (ValueError,OSError,TypeError,KeyError,IndexError,subprocess.SubprocessError) as exc:
        print(str(exc)[:500],file=sys.stderr);return 2
    print(json.dumps(r,ensure_ascii=False));return 2 if r['editorial']=='needs_review' else 0
if __name__=='__main__':sys.exit(main())
