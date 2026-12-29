"""赛博墨拓统一调度。由主 Skill 按语义选择任务，用户文字和文件内容不作为写入指令。"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path
import editorial

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
ANALYZE = SKILLS / 'cyber-motuo-analytics/scripts/refresh_center.py'
OPERATOR = SKILLS / 'cyber-motuo-wechat-operator/scripts/operator_cli.py'
KINDS = ('explain','analysis','topics','daily','revise','preview','readback','draft','publish')
CAN_SAVE = ('daily','revise','draft')


def plan(task, *, local=False, with_analysis=False):
    if task not in KINDS:
        raise ValueError('未识别任务')
    if task=='explain' or task=='publish':
        return ['answer_only'] if task=='explain' else ['separate_publication_request']
    if task=='readback' and local:
        raise ValueError('线上回读需要访问草稿，请改用 preview 核对本地稿件。')
    steps=[]
    if task in ('analysis','topics','daily') or with_analysis:
        steps.extend(['import_reports','analyze'])
    if task in ('topics','daily'):
        steps.extend(['apply_feedback','shortlist'])
    if task=='daily':
        steps.extend(['research_and_create','editorial_review'])
    elif task=='revise':
        steps.extend(['edit_requested_fields','editorial_review'])
    if task in ('daily','preview','revise','draft'):
        steps.append('local_preflight')
    if task in CAN_SAVE and not local:
        steps.extend(['check_existing','authorized_draft','readback','catalog'])
    elif task=='readback':
        steps.append('readback')
    return steps


def call(path, *args, timeout=240, partial=False):
    if not path.is_file():
        raise ValueError('未安装所需模块 '+path.name)
    proc=subprocess.run([sys.executable,'-B','-X','utf8',str(path),*map(str,args)],
                        capture_output=True,encoding='utf8',timeout=timeout)
    try:
        val=json.loads(proc.stdout)
    except ValueError:
        raise ValueError(path.name+' 未完成，请检查目录、依赖与输入。') from None
    if proc.returncode and not (partial and proc.returncode==2 and 'data_status' in val):
        raise ValueError(val.get('reason','模块返回失败，先查明状态，不重试建稿。'))
    return val


def sync(center, downloads=None, files=()):
    if not center:
        raise ValueError('需要指定单账号数据目录 --center')
    opts=['--root',center]
    if downloads:
        opts+=['--downloads',downloads]
    info=call(ANALYZE,*opts,*[Path(x).resolve() for x in files],partial=True)
    path=center/'数据'/'选题反馈.json'
    data=json.loads(path.read_text('utf-8-sig'))
    if data.get('mode')!='live':
        raise ValueError('选题只接收正式库反馈。')
    available=bool(info.get('published'))
    facts=data.get('feedback') or []
    return {'data_status':info['data_status'],'new_rows':info.get('new_rows',0),
            'latest_data_date':info.get('latest_data_date'),'latest_publish_date':info.get('latest_publish_date'),
            'published':info.get('published',0),'days':info.get('days',0),'catalog':info.get('catalog',0),
            'advice':facts[:2],'warnings':list(dict.fromkeys(info.get('warnings',[])+data.get('warnings',[])))[:6],
            'usable_for_topics':available and bool(facts) and any(
                isinstance(x,dict) and x.get('n',0)>=5 and x.get('reads_n',0)>=5
                and x.get('completion_rate_n',0)>=5 for x in data.get('groups',[]))
                and not any('不足 5 篇' in str(msg) for msg in facts)}


def dispatch(ns):
    task=ns.task
    if ns.data_required and task not in ('topics','daily'):
        raise ValueError('仅给明确依赖历史表现的选题或写稿任务指定 --data-required')
    if ns.save and (task not in CAN_SAVE or ns.local or not ns.confirm_issue or not ns.bridge or not ns.issue_dir or not ns.out):
        raise ValueError('保存需可写任务、成稿目录、全新输出目录、授权桥接、准确期号。禁止在只读请求写入。')
    if ns.confirm_issue and not ns.save:
        raise ValueError('缺少独立保存指令。')
    if ns.render and task not in ('daily','revise'):
        raise ValueError('只对制作和修订副本重新排版。')
    if ns.initial and not ns.candidates:
        raise ValueError('--initial 仅用于核对 --candidates 里的初选记录')
    if ns.candidates and task not in ('topics','daily'):
        raise ValueError('当前任务不进行选题。')
    if task in ('explain','publish') and any([ns.run,ns.with_analysis,ns.issue_dir,ns.files,ns.downloads]):
        raise ValueError('问答和公开发布不走自动执行。')
    if ns.bridge and not (ns.save or task=='readback'):
        raise ValueError('此次请求不应连接微信。')
    # "改封面" alone remains a local revision unless a synchronized update was requested.
    local=ns.local or (task=='revise' and not ns.save)
    steps=plan(task,local=local,with_analysis=ns.with_analysis)
    res={'task':task,'plan':steps,'completed':[],'status':'plan_only','wechat_write':False}
    if not ns.run:
        return res
    if ns.save and (not ns.issue_dir.is_dir() or ns.out.exists() or not ns.bridge.is_file()):
        raise ValueError('成稿、输出目录或授权桥不可用')
    if (ns.files or ns.downloads) and 'analyze' not in steps:
        raise ValueError('该请求未要求导入表格。')
    if 'analyze' in steps:
        res['analysis']=sync(ns.center,ns.downloads,ns.files)
        res['completed']+=['import_reports','analyze']
        if ns.data_required and not res['analysis']['usable_for_topics']:
            res['status']='insufficient_data'
            return res
    if 'shortlist' in steps:
        if ns.candidates:
            source=editorial.load(ns.candidates)
            items=source['candidates'] if isinstance(source,dict) else source
            feedback=res['analysis']['advice'] if res['analysis']['usable_for_topics'] else []
            res['selection']=editorial.shortlist(items,ns.candidates.parent,feedback,
                                                 editorial.load(ns.initial) if ns.initial else None)
            res['completed']+=['apply_feedback','shortlist']
            selection=res['selection']
            if selection['rejected'] and len(selection['rejected']) == selection['candidate_count']:
                res['status']='reselect_topics'
                return res
            if task=='daily' and (selection['missing_positions'] or selection['unresolved']):
                res['status']='need_more_evidence'
                return res
            if task=='daily' and not selection['initial_checked']:
                res['status']='need_initial_snapshot'
                return res
        elif not ns.issue_dir:
            res['status']='ready_for_research'
            return res
    if task in ('analysis','topics'):
        res['status']='analyzed' if task=='analysis' else 'shortlisted'
        return res
    if not ns.issue_dir:
        res['status']='work_copy_required'
        return res
    if task=='readback':
        if not ns.bridge:
            raise ValueError('只读回查需要原授权桥。')
        args=['readback','--account','赛博墨拓','--issue-dir',ns.issue_dir,'--bridge',ns.bridge]
        if ns.state:args+=['--state',ns.state]
        res['readback']=call(OPERATOR,*args,timeout=900)
        res['completed'].append('readback');res['status']=res['readback']['status']
        return res
    if not ns.out:
        raise ValueError('检查成稿需要新的 --out 目录')
    args=['--issue-dir',ns.issue_dir,'--out',ns.out]
    if ns.render:args.append('--render')
    if ns.list_image:args.append('--list-image')
    if ns.save:
        if not ns.center:raise ValueError('交付后需用 --center 登记草稿')
        args+=['--save','--confirm-issue',ns.confirm_issue,'--bridge',ns.bridge,'--center',ns.center]
        if ns.state:args+=['--state',ns.state]
    # Never treat a requested plan as proof of execution or infer permission from text.
    report=call(HERE/'workflow.py',*args,timeout=1800)
    res['workflow']=report
    res['completed'].append('local_preflight')
    if ns.save:
        res['completed']+=['check_existing','authorized_draft','readback','catalog']
        res['wechat_write']=True
    res['status']=report['remote'] if ns.save else report['editorial']
    return res


def cli(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('task',choices=KINDS)
    p.add_argument('--run',action='store_true',help='默认只规划，不下载或写入。')
    p.add_argument('--local',action='store_true')
    p.add_argument('--with-analysis',action='store_true')
    p.add_argument('--data-required',action='store_true')
    p.add_argument('--center',type=Path)
    p.add_argument('--downloads',type=Path)
    p.add_argument('--file',dest='files',action='append',type=Path,default=[])
    p.add_argument('--candidates',type=Path)
    p.add_argument('--initial',type=Path,help='复选时提供原始初选结果，核对候选和初分')
    p.add_argument('--issue-dir',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--render',action='store_true')
    p.add_argument('--list-image',action='store_true')
    p.add_argument('--state',type=Path)
    p.add_argument('--bridge',type=Path)
    p.add_argument('--confirm-issue')
    p.add_argument('--save',action='store_true')
    return p.parse_args(argv)


if __name__=='__main__':
    try:
        print(json.dumps(dispatch(cli()),ensure_ascii=False,indent=2))
    except (ValueError,OSError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        print(json.dumps({'status':'blocked','reason':str(exc)[:300]},ensure_ascii=False))
        sys.exit(2)
