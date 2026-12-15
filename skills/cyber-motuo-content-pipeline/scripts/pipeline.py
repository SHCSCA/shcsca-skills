"""Offline editorial assembly and explicit handoff. This command never calls a network endpoint."""
from __future__ import annotations
import argparse, json, subprocess, sys, os, tempfile, hashlib, shutil, zipfile
from pathlib import Path
import editorial, reader

HERE=Path(__file__).resolve().parent
SKILLS=HERE.parents[1]
LAYOUT=HERE.parent/'child_skills/wechat-layout/scripts'
OP=SKILLS/'cyber-motuo-wechat-operator/scripts/operator_cli.py'
AN=SKILLS/'cyber-motuo-analytics/scripts/refresh_center.py'

def command(*args):
    r=subprocess.run([sys.executable,'-B','-X','utf8',*map(str,args)],capture_output=True,encoding='utf8')
    if r.returncode:raise ValueError((r.stderr or r.stdout)[-600:])
    return r.stdout

def dump(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n','utf8')

def assemble(root,dest,render=False,images=False):
    root,dest=root.resolve(),dest.resolve()
    if not root.is_dir() or root==dest or dest.exists():
        raise ValueError("指定现有期目录与全新的验收目录，保留上一版。")
    if any((root/k).resolve()==dest or (root/k).resolve() in dest.parents for k in reader.ROLES):
        raise ValueError("请将输出放在稿件子目录之外。")
    folders=[root/name for name in reader.ROLES]
    articles=[editorial.load(f/'article-input.json') for f in folders]
    if len({a['issue_id'] for a in articles})!=1 or [a['batch_role'] for a in articles]!=list(reader.ROLES):
        raise ValueError("需要同一期三篇，按 lead、support_1、support_2 排列")
    test=(root/'TEST_ONLY').exists() or any(a.get('test_only') for a in articles)
    version=articles[0]['pipeline_version']
    if version not in ('3.0.0','2.4.0') or any(a['pipeline_version']!=version for a in articles):
        raise ValueError("不允许混合交接不同版本。")
    if render and version!='3.0.0':raise ValueError("历史成稿只读，请省略 --render。")
    audits=[]
    for f,a in zip(folders,articles):
        meta=('--article',f/'article-input.json','--manifest',f/'asset-manifest.json')
        if render:
            command(LAYOUT/'render_wechat_article.py',*meta,'--out-dir',f)
        command(LAYOUT/'validate_wechat_layout.py',*meta,'--html',f/'article.wechat.html')
        report=editorial.audit(f,strict=version=='3.0.0')
        audits.append(report)
    plan=json.loads(command(OP,'preview','--issue-dir',root,'--account','赛博墨拓'))
    test = test or bool(plan.get("test_only"))
    approved=all(r.get('status')=='pass' for r in audits)
    state='test_only' if test else 'legacy_review' if version=='2.4.0' else 'editorial_approved' if approved else 'needs_review'
    stage={'issue_id':articles[0]['issue_id'],'version':version,'status':state,'test_only':test,
           'eligible_for_preview_save':approved and not test and version=='3.0.0',
           'offline_only':True,'editorial':audits,'preflight':plan}
    reader.BASE=root
    stories=[reader.load_story(k) for k in reader.ROLES]
    page=reader.build(stories)
    if test:page=page.replace('赛博墨拓','模拟样例')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        t=Path(temp)/'review';t.mkdir()
        (t/'今日三篇.html').write_text(page,'utf8')
        if images:(t/'列表验收.png').write_bytes(reader.preview(page,stories))
        lines=['# '+stage['issue_id']+' · 图文交接','', '版本 '+version+'　状态 '+state+'　仅离线检查。手机结果以运营模块记录为准。','']
        for i,(f,a,entry,q) in enumerate(zip(folders,articles,plan['articles'],audits),1):
            lines+=['## '+str(i)+'　'+a['title'],'',entry['column']+'　/　'+str(a['word_count_cn'])+' 字　/　'+str(entry['images'])+' 图，含 '+str(entry['gifs'])+' GIF','',a['summary'],'']
            for msg in q.get('warnings',[])+q.get('errors',[]):lines.append('- '+msg)
            lines.append('')
        lines+=['## 尚需处理','','按实际进度完成双封裁切及逐张真机实播。合集、原创、赞赏按后台可用性逐篇核对。本命令不发布，不群发。']
        (t/'交接记录.md').write_text('\n'.join(lines)+'\n','utf8')
        dump(t/'验收.json',stage)
        if test:(t/'TEST_ONLY').write_text('仅本地测试','utf8')
        with zipfile.ZipFile(t/'图文预览.zip','x',zipfile.ZIP_DEFLATED) as z:
            for file in t.iterdir():
                if file.suffix!='.zip':z.write(file,file.name)
            for f in folders:
                for name in ('preview.standalone.html','article.wechat.html'):
                    if (f/name).is_file():z.write(f/name,f.name+'/'+name)
                m=editorial.load(f/'asset-manifest.json')
                for asset in m['assets']:
                    if asset['kind']!='cover' and not asset.get('embed_in_body',True):continue
                    for key in ('file','square_file'):
                        if not asset.get(key):continue
                        pic=(f/asset[key]).resolve()
                        if not pic.is_relative_to(f.resolve()) or not pic.is_file():raise ValueError('素材路径异常')
                        arc=f.name+'/'+pic.relative_to(f.resolve()).as_posix()
                        if arc not in z.namelist():z.write(pic,arc)
        with zipfile.ZipFile(t/'图文预览.zip') as z:
            if z.testzip():raise ValueError('预览包检查失败')
        t.rename(dest)
    return stage

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--issue-dir',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--render',action='store_true',help='只对工作副本运行，在原目录重新渲染三篇')
    p.add_argument('--list-image',action='store_true',help='用本地浏览器测试宽度并保存缩略图对照')
    p.add_argument('--register',type=Path,metavar='CENTER',help='把通过审核的正式候选登记为本地稿件，不计为发表')
    a=p.parse_args()
    result=assemble(a.issue_dir,a.out,a.render,a.list_image)
    if a.register:
        if not result['eligible_for_preview_save']:raise ValueError('只有已审核的非模拟 V3 成稿可自动登记。')
        command(AN,'--root',a.register,'--issue',a.issue_dir)
    print(json.dumps({k:result[k] for k in ('issue_id','status','eligible_for_preview_save','offline_only')},ensure_ascii=False))
    return 2 if result['status']=='needs_review' else 0

if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as e:
        print('离线交接未完成。'+str(e)[:620],file=sys.stderr)
        sys.exit(2)
