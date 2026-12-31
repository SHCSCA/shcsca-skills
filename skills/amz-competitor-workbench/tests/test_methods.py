"""No network, account, or business history required."""
import datetime as dt
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from forecast_evidence import evidence
from append_history import append_history
from review_history import compare_trials, process
from validate_snapshot import validated_snapshot, validate
from test_validation import make_snapshot
from test_followup import call, day, visit


def model(data):
    prepared,errors,_=validated_snapshot(data)
    assert not errors, errors
    return prepared


class NewMethods(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)

    def test_public_only_and_fixed_lag(self):
        data={'scoreThrough':day(-2), 'daily':[
            dict(date=day(i),price=30 if i<0 else 33,rank=20,ad=10 if i<=-2 else None,
                 org=10 if i<=-2 else None,buybox=20) for i in range(-20,1)]}
        result=evidence(data,day(0))
        self.assertEqual(result['org']['3']['原水平'],30)
        self.assertEqual(result['ad']['7']['过往实际方向次数'],{'flat':4})
        self.assertEqual(result['已知普通价变动'],[[day(0),30,33]])
        self.assertEqual(result['rank']['7']['原水平'],20)
        data['daily'][-1]['ad']=0
        with self.assertRaises(ValueError):
            evidence(data,day(0))
        data['daily'][-1]['ad']=None
        data['daily'].append(dict(date=day(1)))
        with self.assertRaises(ValueError):
            evidence(data,day(0))

    def test_unobserved_page_cannot_be_derived(self):
        data=make_snapshot()
        k=data['datasets'][0]['products'][0]['keywords'][0]
        k.update(latestOrPage=2)
        self.assertTrue(validate(data)[0])
        k.update(latestOrPosition=0)
        self.assertTrue(validate(data)[0])
        k.update(latestOrRank=61,latestOrPosition=13)
        self.assertFalse(validate(data)[0])
        k.update(latestSpPosition=1.5,latestSpPage=1)
        self.assertTrue(validate(data)[0])

    def test_alert_does_not_count_or_replace_call(self):
        book=self.base/'real.jsonl'
        initial=visit(0,forecasts=[call(expect='flat')])
        append_history(initial,book)
        mid=visit(2,price=41)
        append_history(mid,book)
        early=process(model(mid),book,require_committed=True)['datasets'][0]['products'][0]['followups'][0]
        self.assertIn('↑',early['alert'])
        self.assertEqual((early['status'],early['baselineHit'],early['post']),('early',None,None))
        end=visit(4,daily=[dict(date=day(3),price=40)])
        append_history(end,book)
        done=process(model(end),book)['datasets'][0]['products'][0]['followups'][0]
        self.assertEqual((done['status'],done['id']),('hit',early['id']))

    def test_gap_alert_needs_a_real_offer(self):
        book=self.base/'real.jsonl'
        append_history(visit(0,forecasts=[call('boxGap','no')],
              daily=[dict(date=day(i),buybox=40) for i in (-2,-1,0)]),book)
        for fba,expected in [(None,False),(40,True)]:
            q=visit(2,daily=[dict(date=day(1),buybox=None,fba=fba,sellers=1)])
            r=process(model(q),book)['datasets'][0]['products'][0]['followups'][0]
            self.assertEqual(bool(r.get('alert')),expected)
            self.assertEqual(r['status'],'early')

    def trial(self,key,direction='flat',threshold=0.01,price=41):
        book=self.base/('blind_'+key+'.jsonl')
        append_history(visit(0,mode='blind', forecasts=[call(expect=direction,threshold=threshold)]),book)
        end=visit(4,mode='blind',daily=[dict(date=day(3),price=price)])
        append_history(end,book)
        return process(model(end),book,require_committed=True),book

    def test_paired_requires_identical_problem(self):
        now,_=self.trial('new','up')
        _,old=self.trial('old')
        compare_trials(now,old)
        row=now['datasets'][0]['products'][0]['followups'][0]
        self.assertEqual((row['status'],row['earlier']['status']),('hit','miss'))
        for name,options in [('changed',dict(threshold=2)),('source',dict(price=42))]:
            _,other=self.trial(name,**options)
            with self.assertRaises(ValueError):
                compare_trials(now,other)
        with self.assertRaises(ValueError):
            compare_trials(model(visit(1)),old)
