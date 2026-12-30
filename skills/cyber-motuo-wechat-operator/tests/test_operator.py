"""Offline fixtures only. No user account, internet, credentials or remote changes."""
import base64
import hashlib
from zipfile import ZipFile
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

SKILL=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SKILL/'scripts'))
from issue import ROLES,COLUMNS,Stop,read_issue,sha,snapshot
import operator_cli as cli
import official_service
from delivery import run_draft,Declined,legacy_fingerprint

def fixture(root):
    for n,role in enumerate(ROLES):
        folder=root/role
        folder.mkdir()
        issue=dict(pipeline_version='3.0.0',issue_id='unit-test',batch_role=role,article_id='id'+str(n),
                   article_tier='deep_feature' if n==0 else 'quick_take')
        p='第'+str(n)+'条模拟内容'
        q='第'+str(n)+'问？'
        text='品牌关注'
        title='测试文章'+str(n)
        a=dict(issue,title=title,author='测试',summary='摘要',column=COLUMNS[n],body=[{'block_id':'p1','kind':'paragraph','text':p}],engagement_question=q,follow_prompt=text)
        c=dict(kind='cover',file='wide.png',square_file='square.png',cover_short_title='演示',embed_in_body=False,is_placeholder=False)
        m=dict(issue,article_title=title,assets=[c])
        r=dict(issue,article_title=title,validation_errors=[],writer_gate_passed=True,local_preview_ready=True,
               footer_verified=True,embedded_asset_count=2,gif_asset_ids=['g1','g2'])
        raw=f'<p data-block-id="p1">{p}</p>'
        Image.new('RGB',(235,100),(10*n,150,221)).save(folder/'wide.png')
        Image.new('RGB',(100,100),(10*n,90,121)).save(folder/'square.png')
        for j in (1,2):
            name=f'g{j}.gif'
            Image.new('RGB',(40,40),(100,35*n,40*j)).save(folder/name,save_all=True,append_images=[Image.new('RGB',(40,40),'white')],duration=100,loop=0)
            raw+=f'<section data-asset-id="g{j}" data-anchor-block-id="p1"><img src="{name}"/></section>'
            m['assets'].append(dict(kind='gif',embed_in_body=True,is_placeholder=False,asset_id='g'+str(j),file=name,placement={'anchor_block_id':'p1'}))
        raw+=f'<section data-component="fixed-follow-hook"><section data-component="reader-engagement">{q}</section><section data-component="brand-follow-card">{text}</section></section>'
        for f,v in [('article-input.json',a),('asset-manifest.json',m),('layout-report.json',r)]:
            (folder/f).write_text(json.dumps(v,ensure_ascii=False),'utf8')
        (folder/'article.wechat.html').write_text(raw,'utf8')


def legacy_files(issue):
    digest=hashlib.sha256()
    for index,item in enumerate(issue['articles'],1):
        meta=item['meta']
        body=item['template']
        for j in range(len(meta['inline'])):
            body=body.replace('{{IMAGE}}','{{IMAGE_'+str(j)+'}}',1)
        doc=dict(article_type='news',title=meta['title'],author=meta['author'],digest=meta['digest'],content=body)
        digest.update(hashlib.sha256(json.dumps(doc,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).digest())
        files=['cover.png',*[f'inline/{j}.bin' for j in range(len(meta['inline']))]]
        with ZipFile(issue['root']/f'{index}.zip','w') as z:
            z.writestr('manifest.json',json.dumps(dict(title=meta['title'],author=meta['author'],digest=meta['digest'],html=body,cover=files[0],images=files[1:])))
            for name,k in zip(files,[meta['selected'],*meta['inline']]):
                raw=item['assets'][k]['path'].read_bytes()
                z.writestr(name,raw)
                digest.update(hashlib.sha256(raw).digest())
    return digest.hexdigest()


class Fake:
    def __init__(self):
        self.rows=[]
        self.ops=[]
        self.data={}
        self.timeout=False
        self.denied=False
    def __call__(self,op,payload):
        self.ops.append(op)
        if op=='draft/batchget':
            return {'total':int(bool(self.rows)),'items':[{'id':'draft_one','titles':[a['title'] for a in self.rows]}] if self.rows else []}
        if op=='upload/cover':return {'id':'cover'+sha(payload)[:12]}
        if op=='upload/inline':
            url='https://mmbiz.qpic.cn/'+sha(payload)+'/0?wx_fmt=gif'
            self.data[url]=payload['blob']
            return {'url':url}
        if op=='draft/add':
            if self.denied:raise Declined('48001')
            self.rows=deepcopy(payload['articles'])
            for row in self.rows:row['content']=row['content'].replace(' src=', ' data-src=')
            if self.timeout:raise Stop('timeout')
            return {'id':'draft_one'}
        if op=='draft/get':
            self.last=payload['media_id']
            return {'articles':deepcopy(self.rows)}
        if op=='draft/update':
            self.rows[payload['index']]=deepcopy(payload['articles'])
            if self.timeout:raise Stop('timeout')
            return {'updated':True}
        if op=='gif/get':return {'blob':self.data[payload['url']]}
        raise AssertionError(op)


class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.root=self.base/'edition'
        self.root.mkdir()
        fixture(self.root)
        self.state=dict(cache={},history=[],phone={})
        self.api=Fake()
        self.issue=read_issue(self.root)
        self.original=legacy_files(self.issue)

    def deliver(self,save=True,legacy=None):
        return run_draft(self.issue,self.state,self.api,lambda:None,save,legacy)

    def retitle(self):
        f=self.root/'support_1'
        for path in f.glob('*.json'):
            path.write_text(path.read_text('utf8').replace('测试文章1','新标题'),'utf8')
        self.issue=read_issue(self.root)

    def test_scene_cover_mixed_with_short_titles(self):
        m=self.root/'lead'/'asset-manifest.json'
        x=json.loads(m.read_text('utf8'))
        c=x['assets'][0]
        for mode,value in [('scene','有字'),('short',''),('unknown',''),('scene',None)]:
            c.update(cover_short_title=value,cover_text_mode=mode)
            m.write_text(json.dumps(x),'utf8')
            with self.assertRaises(Stop):read_issue(self.root)
        c.update(cover_short_title='',cover_text_mode='scene')
        m.write_text(json.dumps(x),'utf8')
        self.issue=read_issue(self.root)
        self.assertEqual(self.issue['articles'][0]['meta']['cover_text_mode'],'scene')
        self.deliver()
        self.assertEqual(len(self.api.rows),3)
        self.assertEqual(self.state['readback']['fingerprint'],self.issue['fingerprint'])

    def test_preview_does_not_write(self):
        state=self.base/'state'
        args=cli.parse(['--issue-dir',str(self.root),'--account','示例','--state',str(state)])
        out=cli.process(args)
        self.assertFalse(state.exists())
        self.assertEqual(len(out['pending_mobile']),12)
        self.assertFalse(out['formal_ready'])
        self.assertFalse(out['draft_readback'])
        args.command='accept'
        self.assertEqual(cli.process(args)['status'],'acceptance_blocked')

    def test_no_unconfirmed_save(self):
        args=cli.parse(['save','--issue-dir',str(self.root),'--account','示例'])
        with self.assertRaises(Stop):cli.process(args)

    def test_service_no_implicit_writes_or_publish(self):
        with patch.dict('os.environ',{'MOTUO_ACCOUNT':'本地测试'}):
            for op in ('draft/add','draft/update','upload/inline','upload/cover','freepublish/submit','message/mass/sendall'):
                with self.assertRaises(ValueError):official_service.handle(dict(protocol=1,account='本地测试',op=op,mode='readback'))

    def test_dedup_and_retitle(self):
        self.deliver()
        self.deliver()
        self.assertEqual(self.api.ops.count('draft/add'),1)
        self.assertNotIn('draft/update',self.api.ops)
        self.assertEqual(len(self.state['history']),1)
        self.retitle()
        self.deliver()
        self.assertEqual(self.api.ops.count('upload/inline'),6)
        self.assertEqual(self.api.ops.count('upload/cover'),3)
        self.assertEqual(self.api.ops.count('draft/update'),1)
        self.assertEqual(len(self.state['history']),2)
        self.assertEqual(self.state['actions'],['update:support_1'])

    def test_prevents_stale_overwrite(self):
        self.deliver()
        self.api.rows[2]['digest']='手动修改'
        self.retitle()
        with self.assertRaises(Stop):self.deliver()
        self.assertNotIn('draft/update',self.api.ops)
        self.assertFalse(self.state['readback'])

    def test_recover_timed_out_add(self):
        self.api.timeout=True
        with self.assertRaises(Stop):self.deliver()
        self.assertEqual(self.state['pending']['action'],'create')
        self.api.timeout=False
        self.deliver(False)
        self.assertEqual(self.api.ops.count('draft/add'),1)
        self.assertEqual(self.state['draft_id'],'draft_one')

    def test_unknown_create_does_not_retry(self):
        self.api.timeout=True
        with self.assertRaises(Stop):self.deliver()
        self.api.rows=[]
        with self.assertRaises(Stop):self.deliver()
        self.assertEqual(self.api.ops.count('draft/add'),1)

    def test_update_timeout_reconcile(self):
        self.deliver()
        self.retitle()
        self.api.timeout=True
        with self.assertRaises(Stop):self.deliver()
        self.api.timeout=False
        self.deliver(False)
        self.assertEqual(self.api.ops.count('draft/update'),1)

    def test_rejection_does_not_confirm(self):
        self.api.denied=True
        with self.assertRaises(Declined):self.deliver()
        self.assertFalse(self.state.get('readback'))
        self.assertFalse(self.state.get('draft_id'))

    def test_unknown_existing_draft_stops(self):
        self.deliver()
        self.state=dict(cache={},history=[],phone={})
        with self.assertRaises(Stop):self.deliver()
        self.assertEqual(self.api.ops.count('draft/add'),1)

    def test_bind_old_receipt_and_prevent_recreate(self):
        self.deliver()
        self.api.ops.clear()
        receipt=self.root/'微信草稿回执.json'
        assets=self.root/'preview-assets.json'
        receipt.write_text(json.dumps(dict(issue_id='unit-test',titles=[x['title'] for x in self.api.rows],media_id='draft_one',fingerprint=self.original)),'utf8')
        links=list(self.api.data)
        assets.write_text(json.dumps(dict(issue_id='unit-test',package=self.original,images=[links[:2],links[2:4],links[4:]],covers=[a['thumb_media_id'] for a in self.api.rows])),'utf8')
        self.state=dict(cache={},history=[],phone={})
        with self.assertRaises(Stop):self.deliver()
        self.deliver(False,(receipt,assets))
        self.assertEqual(self.state['actions'],['adopt'])
        self.assertNotIn('draft/add',self.api.ops)

    def test_test_only_root_never_saved(self):
        (self.root/'TEST_ONLY').touch()
        self.issue=read_issue(self.root)
        self.assertTrue(self.issue['test_only'])
        with self.assertRaises(Stop):self.deliver()
        self.assertEqual(self.api.ops,[])

    def test_test_only_single_article_never_saved(self):
        file=self.root/'support_2'/'article-input.json'
        file.write_text(json.dumps(dict(json.loads(file.read_text('utf8')),test_only=True)),'utf8')
        self.issue=read_issue(self.root)
        self.assertTrue(self.issue['test_only'])
        with self.assertRaises(Stop):self.deliver()
        self.assertEqual(self.api.ops,[])

    def test_no_legacy_id_uses_exact_group(self):
        self.deliver()
        self.api.ops.clear()
        links=list(self.api.data)
        assets=self.root/'uploaded.json'
        assets.write_text(json.dumps(dict(issue_id='unit-test',package=self.original,ignored='unexpected field',images=[links[:2],links[2:4],links[4:]],
                                          covers=[a['thumb_media_id'] for a in self.api.rows])),'utf8')
        self.state=dict(cache={},history=[],phone={})
        self.deliver(False,(None,assets))
        self.assertEqual(self.state['draft_id'],'draft_one')
        self.assertEqual(self.state['actions'],['adopt'])
        self.assertNotIn('draft/update',self.api.ops)
        self.assertNotIn('draft/add',self.api.ops)
        self.assertNotIn('unexpected field',json.dumps(self.state))

    def test_no_recreate_after_legacy_missing(self):
        self.deliver()
        self.api.ops.clear()
        links=list(self.api.data)
        assets=self.root/'uploaded.json'
        assets.write_text(json.dumps(dict(issue_id='unit-test',package=self.original,images=[links[:2],links[2:4],links[4:]],
                                          covers=[a['thumb_media_id'] for a in self.api.rows])),'utf8')
        self.api.rows=[]
        self.state=dict(cache={},history=[],phone={})
        with self.assertRaises(Stop):self.deliver(False,(None,assets))
        with self.assertRaises(Stop):self.deliver()
        self.assertNotIn('draft/add',self.api.ops)

    def test_old_id_40007_never_recreates(self):
        self.deliver()
        self.api.ops.clear()
        original=self.api
        def missing(op,payload):
            if op=='draft/get':raise Declined('40007')
            return original(op,payload)
        self.api=missing
        with self.assertRaises(Declined):self.deliver(False)
        with self.assertRaises(Declined):self.deliver()
        self.assertNotIn('draft/add',original.ops)

    def assert_refused_before_contact(self):
        self.issue=read_issue(self.root)
        assets=self.root/'upload.json'
        assets.write_text(json.dumps(dict(issue_id='unit-test',package=self.original)),'utf8')
        with self.assertRaises(Stop):self.deliver(False,(None,assets))
        self.assertFalse(self.api.ops)
        self.assertFalse(self.state.get('draft_id'))
        self.assertFalse(self.state['cache'])

    def test_legacy_replaced_static_image_refused(self):
        f=self.root/'support_2'
        Image.new('RGB',(100,56),'blue').save(f/'still.png')
        man=f/'asset-manifest.json'
        m=json.loads(man.read_text('utf8'))
        m['assets'].append(dict(kind='photo',file='still.png',asset_id='s1',is_placeholder=False,embed_in_body=True,placement={'anchor_block_id':'p1'}))
        man.write_text(json.dumps(m),'utf8')
        report=f/'layout-report.json'
        report.write_text(json.dumps(dict(json.loads(report.read_text('utf8')),embedded_asset_count=3)),'utf8')
        article=f/'article.wechat.html'
        article.write_text(article.read_text('utf8').replace('<section data-component="fixed-follow-hook"','<section data-asset-id="s1" data-anchor-block-id="p1"><img src="still.png"/></section><section data-component="fixed-follow-hook"'),'utf8')
        self.issue=read_issue(self.root)
        self.original=legacy_files(self.issue)
        self.assertEqual(self.original,legacy_fingerprint(self.issue))
        Image.new('RGB',(100,56),'red').save(f/'still.png')
        self.assert_refused_before_contact()

    def test_legacy_changed_cover_refused(self):
        Image.new('RGB',(100,100),'black').save(self.root/'support_1/square.png')
        self.assert_refused_before_contact()

    def test_legacy_missing_zip_refused(self):
        (self.root/'3.zip').unlink()
        self.assert_refused_before_contact()

    def test_legacy_replaced_order_refused(self):
        f=self.root/'support_2/article.wechat.html'
        raw=f.read_text('utf8')
        x=raw.index('<section data-asset-id="g1"')
        y=raw.index('<section data-asset-id="g2"')
        z=raw.index('<section data-component="fixed-follow-hook"')
        f.write_text(raw[:x]+raw[y:z]+raw[x:y]+raw[z:],'utf8')
        self.assert_refused_before_contact()

    def test_legacy_changed_digest_refused(self):
        f=self.root/'lead/article-input.json'
        f.write_text(json.dumps(dict(json.loads(f.read_text('utf8')),summary='新摘要')),'utf8')
        self.assert_refused_before_contact()

    def test_legacy_repack_together_refused(self):
        Image.new('RGB',(235,100),'black').save(self.root/'lead/wide.png')
        legacy_files(read_issue(self.root))
        self.assert_refused_before_contact()

    def test_changed_or_removed_reader_link_detected(self):
        raw='<p><a href="https://example.org/report">参考文档</a></p>'
        self.assertNotEqual(snapshot(raw),snapshot(raw.replace('/report','/elsewhere')))
        self.assertNotEqual(snapshot(raw),snapshot('<p><span>参考文档</span></p>'))
        self.assertEqual(snapshot(raw),snapshot(raw.replace('<p>','<p style="color:green">')))

    def test_bad_remote_gif_blocks_acceptance(self):
        self.deliver()
        value=next(iter(self.api.data))
        broken=io.BytesIO()
        Image.new('RGB',(10,10),'red').save(broken,format='GIF')
        self.api.data[value]=base64.b64encode(broken.getvalue()).decode()
        with self.assertRaises(Stop):self.deliver(False)
        self.assertFalse(self.state['readback'])

    def test_evidence_hash_and_invalidation(self):
        self.deliver()
        plan=cli.mobile_plan(self.issue,self.state)
        item=next(r for r in plan if r['key']=='support_1:wide')
        path=self.base/'sample.md'
        path.write_text('模拟测试用人工记录','utf8')
        args=cli.parse(['verify','--issue-dir',str(self.root),'--account','测试','--key',item['key'],'--sha256',item['sha256'],'--device','测试','--reviewer','A','--evidence',str(path)])
        cli.verify_item(args,self.issue,self.state)
        self.assertEqual(sum(q['verified'] for q in cli.mobile_plan(self.issue,self.state)),1)
        path.write_text('已改动','utf8')
        self.assertFalse(any(q['verified'] for q in cli.mobile_plan(self.issue,self.state)))
        cli.verify_item(args,self.issue,self.state)
        self.retitle()
        self.assertFalse(any(q['verified'] for q in cli.mobile_plan(self.issue,self.state)))

    def test_duplicate_gif_across_articles(self):
        shutil.copy(self.root/'lead/g1.gif',self.root/'support_1/g2.gif')
        with self.assertRaises(Stop):read_issue(self.root)

    def test_extra_untracked_paragraph(self):
        p=self.root/'lead/article.wechat.html'
        p.write_text('<p>虚构的新段落</p>'+p.read_text('utf8'),'utf8')
        with self.assertRaises(Stop):read_issue(self.root)

    def test_same_story_with_distinct_block_ids(self):
        f=self.root/'support_1'
        for file in ('article-input.json','article.wechat.html'):
            path=f/file
            path.write_text(path.read_text('utf8').replace('第1条模拟内容','第0条模拟内容').replace('p1','p9'),'utf8')
        m=f/'asset-manifest.json'
        m.write_text(m.read_text('utf8').replace('p1','p9'),'utf8')
        with self.assertRaisesRegex(Stop,'正文重复'):read_issue(self.root)

    def test_missing_image_or_bad_markup(self):
        path=self.root/'lead/article.wechat.html'
        raw=path.read_text('utf8')
        for bad in [raw.replace('第0条','篡改'),raw.replace('g1.gif','g2.gif'),raw+raw]:
            path.write_text(bad,'utf8')
            with self.assertRaises(Stop):read_issue(self.root)


if __name__=='__main__':
    unittest.main()
