"""Synthetic, private fixtures only. No remote calls and no mutations of existing articles."""
import contextlib
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

import editorial as ed


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.title = "给30人排座，AI算对了却把答案抄反了"
        self.a = dict(pipeline_version="3.0.0", article_id="SIM-A", title=self.title, column=ed.TEST,
                      format_type="review", evidence_mode="assistant_test", source_level="L1",
                      body=[{"block_id": "g1", "text": "助手给30人排座，答案正确却抄反了，复查后修复。"}])
        self.m = dict(cover_short_title="多挪1人", article_title=self.title, column=ed.TEST, format_type="review",
                      evidence_mode="assistant_test", assets=[
                          dict(kind="cover", asset_id="c", file="wide.jpg", square_file="sq.jpg", cover_short_title="排错了"),
                          dict(kind="gif", asset_id="g-a", file="a.gif"),
                          dict(kind="gif", asset_id="g-b", file="b.gif")])
        # Codec and dimensions are independently covered by G7; these only exercise digest binding.
        for name in ("wide.jpg", "sq.jpg", "a.gif", "b.gif", "result.txt"):
            (self.dir / name).write_bytes(("synthetic-" + name).encode())
        self.html = self.dir/"article.wechat.html"
        self.html.write_text("<p>助手给30人排座，答案正确却抄反了，复查后修复。</p>", encoding="utf8")
        self.r = ed.template(self.a, self.m)
        self.r.update(
            headline_options=[self.title, "座位变了", "抄错在哪", "改对了吗", "自己的答案"],
            blind_reviews=[dict(reviewer="独立模拟评审", audience="开发者", pick=self.title,
                                expectation="对照原始名单", risk="不能推出整体正确率")],
            cover_options=["数字对照", "乘客视角", "手持登机牌"], cover_choice="选择登机牌，乘客容易理解",
            chosen_reason="换座是可复现的冲突", claims=[dict(claim="换座抄反", block_ids=["g1"],
                                                   evidence=["result.txt"], limit="仅限一次")],
            experiment=dict(executor="assistant", task="排座", environment="本地演示",
                            expected="名单一致", observed="两格不同", boundary="自拟任务", artifacts=["result.txt"]),
            gif_roles={"g-a": {"kind": "failure", "change": "展示错误"},
                       "g-b": {"kind": "fix", "change": "复查后恢复"}})
        self.seal()

    def put(self, name, value):
        (self.dir / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf8")

    def audit(self, strict=True):
        self.put("article-input.json", self.a)
        self.put("asset-manifest.json", self.m)
        self.put("editorial.json", self.r)
        return ed.audit(self.dir, strict)

    def seal(self):
        self.r["approval"] = dict(reviewer="合成样例", title_evidence_checked=True, privacy_checked=True,
                                  digest=self.audit(False)["digest"])

    def errors(self):
        return "\n".join(self.audit()["errors"])

    def test_verified(self):
        self.assertEqual(self.audit()["status"], "pass")
        self.assertEqual(self.audit(False)["status"], "review")

    def test_false_title(self):
        self.a["title"] = self.m["article_title"] = "实测零失误，AI第一次交付就全部正确"
        self.assertIn("全部成功", self.errors())
        self.assertIn("不匹配", self.errors())

    def test_stale_review(self):
        self.a["title"] = self.m["article_title"] = self.r["title"] = self.r["headline_options"][0] = "今天这条关于人工智能的新消息值得看看"
        self.assertIn("旧审核失效", self.errors())

    def test_cover_and_raw_record_content_changes(self):
        for name in ("sq.jpg", "wide.jpg", "a.gif", "result.txt"):
            (self.dir/name).write_text("changed", encoding="utf8")
            self.assertIn("旧审核失效", self.errors())
            self.seal()

    def test_unknown_claim_numbers(self):
        self.m["assets"][0]["cover_short_title"] = self.r["short_title"] = "100人"
        self.seal()
        self.assertIn("100", self.errors())

    def test_different_actors(self):
        self.r["experiment"]["executor"] = "author"
        self.seal()
        self.assertIn("执行人", self.errors())
        self.r["experiment"]["executor"] = "assistant"
        self.a["body"][0]["text"] += "我亲自验证。"
        self.assertIn("助手实跑", self.errors())

    def test_sources(self):
        for v in ["../private.txt", "https://aihot.news/items/hello", "https://site.example/a?token=not-a-token",
                  "not-a-file", ""]:
            self.r["claims"][0]["evidence"] = [v]
            self.seal()
            self.assertIn("主张", self.errors())
        self.r["claims"][0]["evidence"] = ["https://docs.example.org/project"]
        self.seal()
        self.assertEqual("", self.errors())

    def test_record_needed(self):
        self.a["source_level"] = "L2"
        self.a["evidence_mode"] = self.m["evidence_mode"] = "public_source"
        self.seal()
        self.assertIn("实际运行记录", self.errors())

    def test_independent_gifs(self):
        self.r["gif_roles"]["g-b"]["change"] = "展示错误"
        self.seal()
        self.assertIn("重复", self.errors())

    def test_click_gif(self):
        self.a["body"].append({"block_id":"g03", "text":"先看网页。点到「乙」，盯住左上角的数字。"})
        self.seal()
        self.assertIn("g03", self.errors())
        self.a["body"][-1]["text"] = "等动图切到「乙」，盯住左上角。"
        self.seal()
        self.assertEqual("", self.errors())

    def test_link_must_be_present(self):
        self.a["body"].append({"block_id":"g03", "text":"请点击这里查看原文。"})
        self.r["actions"] = [dict(block_id="g03", kind="link", target="https://docs.example.org/demo", checked="人工核对")]
        self.assertIn("对应链接", self.errors())
        self.html.write_text('<a href="https://docs.example.org/demo">演示</a>', encoding="utf8")
        self.seal()
        self.assertEqual("", self.errors())

    def test_copy_and_reply(self):
        self.a["body"].append({"block_id":"p2", "text":"可以直接把这段要求发给AI。"})
        self.assertIn("可复制", self.errors())
        self.r["actions"] = [dict(block_id="p2", kind="copy", target="请在本地运行页面")]
        self.html.write_text("<p>请在本地运行页面</p>", encoding="utf8")
        self.seal()
        self.assertEqual("", self.errors())
        self.a["lead_magnet_ready"] = True
        self.assertIn("领取", self.errors())

    def test_legacy_and_narrative(self):
        self.a["pipeline_version"] = "2.4.0"
        self.a["body"].append({"block_id":"p20", "text":"愿意点开这个窗口、再花上十五分钟的人。"})
        self.r = {}
        self.assertEqual(self.audit()["status"], "review")
        self.assertNotIn("p20", str(self.audit()["warnings"]))

    def test_blind(self):
        card = ed.blind(self.r)
        self.assertCountEqual(card["options"], self.r["headline_options"])
        for k in ["title","approval","experiment","chosen_reason"]:
            self.assertNotIn(k, card)

    def test_no_overwrite(self):
        self.audit()
        with contextlib.redirect_stderr(StringIO()):
            rc = ed.main(["init",str(self.dir),"--out",str(self.dir/"editorial.json")])
        self.assertEqual(rc,2)
        self.assertEqual(ed.load(self.dir/"editorial.json"),self.r)

    def test_shortlist(self):
        group = [dict(id=str(i), event=f"event{i}", question=f"问题{i}", benefit=f"动作{i}", channel="primary",
                      column=ed.FRONT, hkr=[True, False, True], reader="核对名单的同事", why_now="新版上线", scores=[5]*5) for i in range(8)]
        pilot = group[-1]
        pilot.update(scores=[2]*5, channel="experiment", column=ed.TEST)
        out = ed.shortlist(group,self.dir)
        self.assertIn("7", [e["id"] for e in out["research_queue"]])
        self.assertFalse(out["recommended"])
        for c in group:
            c["result"] = dict(finding="本版支持", scores=[3]*5, verified=True, privacy_ok=True,
                               rights_ok=True, evidence=["https://site.example"], retell="本版可以查重",
                               rescore_reason="只可查重，不能自动纠错", ai_extra="能跨表查重",
                               blind=dict(reviewer="模拟", pick=True, reason="经常重复输入"))
        self.assertNotIn("7",[e["id"] for e in ed.shortlist(group,self.dir)["ranking"]])
        pilot["result"].update(evidence=["result.txt"], executor="assistant", scores=[5]*5)
        group[1]["event"]=group[0]["event"]
        out=ed.shortlist(group,self.dir)
        self.assertEqual([e["id"] for e in out["recommended"]],["7","0","2"])
        self.assertEqual(out["recommended"][0]["author_bonus"],0)
        self.put("source.json",group)
        self.put("bad.json",{"mode":"demo","feedback":["irrelevant"]})
        with contextlib.redirect_stderr(StringIO()):
            self.assertEqual(ed.main(["shortlist",str(self.dir/"source.json"),"--feedback",str(self.dir/"bad.json")]),2)

    def candidate(self, **kwargs):
        row = dict(id="a", channel="primary", event="事件", column=ed.FRONT, question="能少做什么？",
                   reader="每天改表的会计", why_now="本周换系统", benefit="免手抄",
                   hkr=[True, True, True], scores=[5]*5)
        row.update(kwargs)
        return row

    def result(self, **kwargs):
        result = dict(finding="能导入一类单据", verified=True, privacy_ok=True, rights_ok=True,
                      evidence=["https://docs.example.org/record"], scores=[3,4,4,4,3],
                      retell="免手抄，仍需核对金额", rescore_reason="仅一种格式有此功能",
                      blind=dict(reviewer="独立模拟", pick=True, reason="正好要交表"))
        result.update(kwargs)
        return result

    def test_score_and_old_candidates(self):
        for i,w in enumerate([15,30,15,30,10]):
            self.assertEqual(ed.score([5 if j==i else 0 for j in range(5)]),w)
        self.assertEqual(ed.score([5]*5),100)
        self.assertEqual(ed.score([5]*5,timely=False),85)
        for value in ([-1]*5,[6]*5,[True]*5,[5]*6,[1]*4):
            with self.assertRaises(ValueError):
                ed.score(value)
        r=ed.shortlist([self.candidate(scores=[5]*6,result=self.result(scores=[5]*6))],self.dir)
        self.assertFalse(r["recommended"])
        self.assertEqual(r["pending"][0]["legacy_scores"],[5]*6)
        self.assertTrue(r["warnings"])

    def test_topic_blind_is_independent(self):
        c=self.candidate(result=self.result())
        view=ed.topic_cards([c])
        self.assertEqual(set(view["options"][0]), {"id","question","benefit"})
        with self.assertRaises(ValueError):
            ed.topic_cards([c,c])
        snapshots=ed.shortlist([self.candidate()],self.dir)
        c["result"]["blind"]["pick"]=False
        out=ed.shortlist([c],self.dir,initial=snapshots)
        self.assertFalse(out["recommended"])
        self.assertEqual(out["missing_positions"],list(ed.ROLES))
        self.assertEqual(out["rejected"][0]["id"],"a")
        self.assertTrue(out["initial_checked"])
        self.r["blind_reviews"][0]["pick"]="弃选"
        self.assertIn("全被弃选",self.errors())

    def test_hard_requirements_not_offset_by_score(self):
        for fields in [dict(verified=False),dict(rights_ok=False),dict(privacy_ok=False),dict(retell=""),
                       dict(evidence=["https://aihot.news/items/1"]),dict(evidence=["../result.txt"]),
                       dict(evidence=[]),dict(rescore_reason=""),dict(blind={}),dict(blind={"pick":1})]:
            c=self.candidate(result=self.result(scores=[5]*5,**fields))
            out=ed.shortlist([c],self.dir)
            self.assertFalse(out["ranking"])
            self.assertTrue(out["pending"])
        c=self.candidate(column=ed.TOOLS,result=self.result())
        self.assertFalse(ed.shortlist([c],self.dir)["ranking"])
        c["result"].update(ai_extra="不用逐张票录入")
        self.assertTrue(ed.shortlist([c],self.dir)["ranking"])
        for bad in [dict(reader=""),dict(hkr=[True,True,False])]:
            self.assertTrue(ed.shortlist([self.candidate(**bad)],self.dir)["rejected"])

    def test_initial_snapshot_and_new_ranking(self):
        rows=[self.candidate(),self.candidate(id="b",scores=[3]*5,event="版本二",benefit="改错")]
        snapshot=ed.shortlist(rows,self.dir)
        rows[0]["result"]=self.result()
        self.assertEqual(ed.shortlist(rows,self.dir,initial=snapshot)["unresolved"],["b"])
        rows[1]["result"]=self.result(reject="重复选题")
        self.assertFalse(ed.shortlist(rows,self.dir,initial=snapshot)["unresolved"])
        rows[1]["result"]=self.result(scores=[5]*5)
        out=ed.shortlist(rows,self.dir,initial={"selection":snapshot})
        self.assertEqual(out["recommended"][0]["id"],"b")
        with self.assertRaises(ValueError):
            ed.shortlist(rows,self.dir,initial=out)
        with self.assertRaises(ValueError):
            ed.shortlist(rows[:1],self.dir,initial=snapshot)
        rows[1]["scores"]=[4]*5
        with self.assertRaises(ValueError):
            ed.shortlist(rows,self.dir,initial=snapshot)
        rows[0]["result"]["scores"]=[5]*5
        self.assertTrue(ed.shortlist(rows[:1],self.dir,initial=ed.shortlist([self.candidate()],self.dir))["warnings"])

    def test_industry_impact_and_source_gate(self):
        news = self.candidate(hkr=[True,True,False],story_type="breaking", impact="普通软件首次跑赢硬件",result=self.result())
        self.assertEqual(len(ed.shortlist([news],self.dir)["recommended"]),1)
        for fields in (dict(impact=""),dict(reader=""),dict(story_type="direct"),dict(hkr=[False,True,False]),
                       dict(result=self.result(verified=False)),dict(result=self.result(rights_ok=False))):
            self.assertFalse(ed.shortlist([{**news,**fields}],self.dir)["recommended"])
        with self.assertRaises(ValueError):
            ed.shortlist([{**news,"story_type":"viral"}],self.dir)

    def test_tied_news_and_user_designated_lead(self):
        rows = [self.candidate(id=str(i),event=f"事件{i}",benefit=f"知识{i}",result=self.result())
                for i in range(9)]
        rows[3].update(story_type="discovery",impact="首次找到完整记录")
        self.assertEqual(ed.shortlist(rows,self.dir)["ranking"][0]["id"],"3")
        rows[-2].update(scores=[1]*5, pinned_lead=True, result=self.result(scores=[1]*5))
        rows[-1].update(scores=[1]*5,channel="experiment",result=self.result(reject="样例待核"))
        sel=ed.shortlist(rows,self.dir)
        self.assertTrue({"7","8"} <= {v["id"] for v in sel["research_queue"]})
        self.assertEqual(sel["ranking"][0]["id"],"3")
        self.assertEqual(sel["recommended"][0]["id"],"7")
        self.assertEqual(sel["recommended"][0]["batch_role"],"lead")
        self.assertNotIn("pinned_lead",str(ed.topic_cards(rows)))
        rows[-2]["result"]["verified"]=False
        sel=ed.shortlist(rows,self.dir)
        self.assertEqual(sel["missing_positions"],["lead"])
        self.assertEqual([v["batch_role"] for v in sel["recommended"]],["support_1","support_2"])
        rows[-2]["result"]=self.result(blind=dict(reviewer="读者",pick=False,reason="存疑"))
        self.assertEqual(ed.shortlist(rows,self.dir)["missing_positions"],["lead"])
        rows[0]["pinned_lead"]=True
        with self.assertRaises(ValueError):ed.shortlist(rows,self.dir)

    def test_scene_cover_opt_in_and_matching(self):
        cover = self.m["assets"][0]
        cover["cover_short_title"] = self.r["short_title"] = ""
        self.assertIn("cover_short_title",self.errors())
        cover["cover_text_mode"] = "scene"
        self.assertEqual(ed.template(self.a,self.m)["cover_text_mode"], "scene")
        self.assertIn("旧审核失效",self.errors())
        self.seal()
        self.assertEqual(self.errors(),"")
        self.a["cover_text_mode"]="short"
        self.assertIn("cover_text_mode",self.errors())
        self.a["cover_text_mode"]="scene"
        self.r["short_title"]="额外字"
        self.assertIn("short_title",self.errors())

    def test_blind_headline_variation(self):
        self.title="谁来核对30人的排班表，AI吗？"
        self.a["title"]=self.m["article_title"]=self.r["title"]=self.title
        self.r["headline_options"]=[self.title,"拿什么核对？","差在哪儿？","谁负责？","为什么会错？"]
        self.r["blind_reviews"][0]["pick"]=self.title
        self.seal()
        self.assertIn("问句",str(self.audit()["warnings"]))
        self.r["headline_options"][-1]="AI 算对了，抄错了"
        self.assertNotIn("问句",str(self.audit()["warnings"]))

    def test_columns(self):
        for fmt,col in [("breaking_news",ed.FRONT),("analysis",ed.FRONT),("business",ed.BIZ),
                        ("review",ed.TEST),("tutorial",ed.TOOLS),("tool",ed.TOOLS)]:
            self.assertEqual(ed.route({"format_type":fmt})["column"],col)
        self.assertEqual(ed.route({"format_type":"tutorial","summary":"AI 筛查跨境电商报表"})["column"],ed.STORE)

if __name__ == "__main__":
    unittest.main()
