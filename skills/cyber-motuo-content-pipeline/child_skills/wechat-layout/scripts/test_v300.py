import copy,json,sys,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from test_v240 import make_article
from writer_gate import validate_writer_gate
from format_rules import FORMATS,COLUMNS

class FormatTest(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a,self.m=make_article(Path(self.tmp.name),'support_1')
        for item in [self.a,self.m]:
            item.update(pipeline_version='3.0.0',column=COLUMNS[0],format_type='tool',evidence_mode='public_source',source_level='L2')
        self.m['visual_plan']['adjustment_reason']='小样仅占四个图位'
    def errors(self):
        return validate_writer_gate(self.a,self.m)[0]
    def test_modes(self):
        for key in FORMATS:
            for obj in [self.a,self.m]:
                obj['format_type']=key
                obj['format_policy']['length_reason']='合成样例，验证稿型独立于版位'
                if key=='review':obj.update(column=COLUMNS[1],evidence_mode='assistant_test',source_level='L1')
            self.assertEqual([],self.errors(),key)
    def test_unexplained_size(self):
        self.a['format_type']=self.m['format_type']='analysis'
        self.assertTrue(any('characters' in x for x in self.errors()))
    def test_column_mismatch(self):
        self.m['column']=COLUMNS[4]
        self.assertTrue(any('column' in x for x in self.errors()))
    def test_evidence(self):
        self.a['column']=self.m['column']=COLUMNS[1]
        self.assertTrue(any('evidence' in x for x in self.errors()))
    def test_no_waiver(self):
        g=next(a for a in self.m['assets'] if a['kind']=='gif')
        g['kind']='data_chart';self.m['visual_plan']['gif_count']=1
        self.assertTrue(any('two body GIFs' in x for x in self.errors()))
    def test_keyword(self):
        self.a['lead_magnet_keyword']='样例'
        self.a['lead_magnet_ready']=True
        self.assertTrue(any('redemption_evidence' in x for x in self.errors()))
    def test_scene_empty_title_only_on_explicit_opt_in(self):
        c=self.m['assets'][-1]
        self.assertEqual(c['kind'],'cover')
        c.update(cover_short_title='',cover_text_mode='scene')
        self.assertEqual(self.errors(),[])
        self.a['cover_text_mode']='short'
        self.assertTrue(self.errors())
        self.a.pop('cover_text_mode')
        for mode,title in [('scene','保留字'),('scene','  '),('short',''),('bad','例子')]:
            c.update(cover_text_mode=mode,cover_short_title=title)
            self.assertTrue(self.errors())
        c.update(cover_text_mode='scene',cover_short_title='')
        c.pop('square_file')
        from render_wechat_article import render_article
        with self.assertRaisesRegex(ValueError, 'square_file'):
            render_article(self.a,dict(self.m,_manifest_dir=self.tmp.name),Path(self.tmp.name),'production')

    def test_no_bad_metadata(self):
        self.a['format_type']=self.m['format_type']='science_fiction'
        self.assertTrue(any('format_type' in x for x in self.errors()))
if __name__=='__main__':unittest.main()
