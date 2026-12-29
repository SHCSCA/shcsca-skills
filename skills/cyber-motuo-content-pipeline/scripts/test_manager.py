"""No network; check route boundaries and data transfer between the installed modules."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import manager as main


def run(*args):
    return main.dispatch(main.cli(list(map(str,args))))


class Routing(unittest.TestCase):
    def test_plan_no_effect(self):
        with patch.object(main,'call',side_effect=AssertionError):
            for k in main.KINDS:
                a=run(k)
                self.assertFalse(a['completed'])
                self.assertFalse(a['wechat_write'])
    def test_question(self):
        self.assertEqual(run('explain')['plan'],['answer_only'])
        self.assertEqual(run('publish')['plan'],['separate_publication_request'])
        for k in ('explain','publish'):
            with self.assertRaises(ValueError):run(k,'--run')
    def test_local(self):
        for task in ('preview','revise','daily'):
            self.assertNotIn('authorized_draft',run(task,'--local')['plan'])
        self.assertEqual(run('revise')['plan'],['edit_requested_fields','editorial_review','local_preflight'])
    def test_shortlist(self):
        self.assertEqual(run('topics')['plan'],['import_reports','analyze','apply_feedback','shortlist'])
    def test_review_only(self):
        self.assertEqual(run('analysis')['plan'],['import_reports','analyze'])
        self.assertEqual(run('readback')['plan'],['readback'])
    def test_save_requires_confirmation_and_material(self):
        for k in main.KINDS:
            with self.assertRaises(ValueError):run(k,'--run','--save')
    def test_compound(self):
        self.assertEqual(run('readback','--with-analysis')['plan'],['import_reports','analyze','readback'])
        self.assertEqual(run('daily','--with-analysis')['plan'].count('analyze'),1)
    def test_existing_draft(self):
        self.assertEqual(run('draft')['plan'],['local_preflight','check_existing','authorized_draft','readback','catalog'])
        self.assertNotIn('authorized_draft',run('revise')['plan'])
    def test_data_needed(self):
        with patch.object(main,'sync',return_value={'usable_for_topics':False}):
            self.assertEqual(run('daily','--run')['status'],'ready_for_research')
            self.assertEqual(run('daily','--data-required','--run')['status'],'insufficient_data')
    def test_demo_is_rejected(self):
        with tempfile.TemporaryDirectory() as td,patch.object(main,'call',return_value={}):
            p=Path(td)/'数据';p.mkdir()
            (p/'选题反馈.json').write_text('{"mode":"demo"}','utf8')
            with self.assertRaises(ValueError):run('analysis','--run','--center',td)
    def test_import_is_used_for_shortlist(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);f=p/'微信已发表内容.csv'
            f.write_text('内容标题,发表时间,统计日期,专栏,版位,总阅读人数,阅读完成率\n'+''.join(
                f'测试稿{i},2026-12-0{i},2026-12-0{i+1},AI 工具与教程,头条,{100+i},{75-i}%\n'
                for i in range(1,6)),'utf-8-sig')
            path=p/'candidates.json'
            path.write_text(json.dumps([dict(id='a',channel='experiment',column='AI 深度实测',event='模拟事件',
                                             question='问题',benefit='结果',hkr=[True,True,True],scores=[4]*5,reader='店主',why_now='换系统')],ensure_ascii=False),'utf8')
            res=run('topics','--run','--center',p/'center','--downloads',p,'--candidates',path)
            self.assertEqual(res['status'],'shortlisted')
            self.assertEqual(res['analysis']['new_rows'],5)
            self.assertTrue(res['analysis']['usable_for_topics'])
            self.assertTrue(res['selection']['feedback'])
            self.assertFalse(res['wechat_write'])
            self.assertEqual(run('analysis','--run','--center',p/'center','--downloads',p)['analysis']['new_rows'],0)
            self.assertFalse(list((p/'center').rglob('*.html')))
    def test_daily_selection_checks_first_pass_and_dismissals(self):
        with tempfile.TemporaryDirectory() as td,patch.object(main,"sync",return_value={"usable_for_topics":False}):
            p=Path(td)
            c=p/"topics.json"
            first=p/"snapshot.json"
            group=[dict(id=str(i),channel="primary",column="AI 前沿解读",event=str(i),reader="同事",
                        question="少做几步？",benefit=str(i),hkr=[True,True,True],scores=[5]*5,why_now="新规")
                   for i in range(4)]
            c.write_text(json.dumps(group),"utf8")
            args=("daily","--run","--local","--candidates",c)
            initial=run(*args)
            self.assertEqual(initial["status"],"need_more_evidence")
            first.write_text(json.dumps(initial),"utf8")
            for row in group[:3]:
                row["result"]=dict(finding="支持部分网点",verified=True,privacy_ok=True,rights_ok=True,
                                   evidence=["https://docs.example.org"],scores=[3]*5,
                                   retell="小网点另算",rescore_reason="有覆盖限制",
                                   blind=dict(reviewer="模拟",pick=True,reason="要报账"))
            c.write_text(json.dumps(group),"utf8")
            self.assertEqual(run(*args,"--initial",first)["status"],"need_more_evidence")
            group[3]["result"]=dict(reject="重复")
            c.write_text(json.dumps(group),"utf8")
            self.assertEqual(run(*args)["status"],"need_initial_snapshot")
            self.assertEqual(run(*args,"--initial",first)["status"],"work_copy_required")
            with self.assertRaises(ValueError):run("topics","--initial",first)
            for row in group:
                row["result"]=dict(blind=dict(reviewer="模拟读者", pick=False, reason="无实际收益"))
            c.write_text(json.dumps(group),"utf8")
            self.assertEqual(run(*args,"--initial",first)["status"],"reselect_topics")
    def test_pure_analytics_does_not_touch_operators(self):
        with patch.object(main,'sync',return_value={'usable_for_topics':False}), patch.object(main,'call',side_effect=AssertionError):
            self.assertEqual(run('analysis','--run')['status'],'analyzed')
if __name__=='__main__':unittest.main()
