"""Generate a clearly labelled, local-only synthetic issue in a fresh, empty folder.

This file contains no API calls, real observations or mobile approval records. Never pass
the output to a live transport. A pre-existing article cannot be loaded or approved here.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import editorial as ed

LAYOUT = Path(__file__).resolve().parents[1]/"child_skills/wechat-layout/scripts"


def _save(file, data):
    file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")


def make_demo_issue(root):
    root = Path(root)
    root.mkdir(exist_ok=True, parents=True)
    if any(root.iterdir()):
        raise ValueError("仅可写入空白测试目录")
    (root/"TEST_ONLY").write_text("仅离线合成样例，禁止上传、发布、归入运营样本。", encoding="utf8")
    sys.path.insert(0, str(LAYOUT))
    try:
        from test_v240 import make_article
    finally:
        sys.path.pop(0)
    for i, role in enumerate(ed.ROLES):
        f = root/role
        a, m = make_article(f, role, issue_id="DEMO-TEST-ONLY")
        title = "测试专用｜" + a["title"]
        a.update(title=title, lead_magnet_ready=False, lead_magnet_keyword="")
        m["article_title"] = title
        for item in [a,m]:
            item.update(test_only=True, pipeline_version="3.0.0", column=[ed.FRONT,ed.TEST,ed.TOOLS][i],
                        format_type=["analysis","review","tool"][i],
                        evidence_mode="assistant_test" if i==1 else "public_source",
                        source_level="L1" if i==1 else "L2",
                        article_archetype="investigation_experiment" if i==1 else "phenomenon_analysis")
            item["format_policy"] = {"allow_structural_headings":False,"length_reason":"合成短样本，仅测试本地流程"}
        m["visual_plan"]["adjustment_reason"]="合成样例只测素材清点"
        for asset in m["assets"]:
            asset.pop("url",None)
            asset["preview_result"]={}
            if i == 0 and asset.get("kind") == "cover":
                asset.update(cover_text_mode="scene", cover_short_title="")
                a.update(cover_text_mode="scene", cover_short_title="")
        for name,data in [("article-input.json",a),("asset-manifest.json",m)]:
            _save(f/name,data)
        subprocess.run([sys.executable,"-B","-X","utf8",str(LAYOUT/"render_wechat_article.py"),
                        "--article",str(f/"article-input.json"),"--manifest",str(f/"asset-manifest.json"),
                        "--out-dir",str(f),"--standalone-preview"],check=True,stdout=subprocess.DEVNULL)
        assert not ed.load(f/"layout-report.json")["wechat_ready"]
        record = ed.template(a,m)
        (f/"TEST_ONLY.txt").write_text("仅供测试的合成证据。没有执行真实实验。", encoding="utf8")
        record.update(test_only=True, headline_options=[title,"合成候选甲","合成候选乙","合成候选丙","合成候选丁"],
                      chosen_reason="合成案例，只测本地结构", cover_options=["甲","乙","丙"], cover_choice="甲",
                      blind_reviews=[dict(reviewer="模拟",audience="模拟",pick=title,expectation="模拟",risk="模拟")],
                      claims=[dict(claim="模拟",block_ids=["p0"],evidence=["TEST_ONLY.txt"],limit="仅供测试")],
                      experiment=dict(executor="assistant",task="模拟",environment="模拟",expected="模拟",
                                      observed="模拟",boundary="仅供测试",artifacts=["TEST_ONLY.txt"]) if i==1 else {})
        for j,key in enumerate(record["gif_roles"]):
            record["gif_roles"][key]={"kind":"data", "change":"模拟变色"+str(j)}
        _save(f/"editorial.json",record)
        record["approval"]={"reviewer":"TEST_ONLY", "title_evidence_checked":True, "privacy_checked":True,
                            "digest":ed.audit(f)["digest"]}
        _save(f/"editorial.json",record)
        checked=ed.audit(f,strict=True)
        if checked["errors"]:
            raise ValueError(checked["errors"])
        _save(f/"editorial-report.json",checked)
    return root


class TestDemo(unittest.TestCase):
    def test_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            root=make_demo_issue(tmp)
            self.assertRaises(ValueError,make_demo_issue,root)
            for role in ed.ROLES:
                self.assertTrue(ed.load(root/role/"article-input.json")["test_only"])
                self.assertEqual(ed.audit(root/role,strict=True)["status"],"pass")
                self.assertFalse(ed.load(root/role/"layout-report.json")["wechat_ready"])
                preview=(root/role/"preview.standalone.html").read_text(encoding="utf8")
                self.assertIn('data-component="dual-cover-preview"',preview)
                self.assertNotIn("双封验收（）",preview)
                self.assertEqual(bool(ed.load(root/role/"editorial.json")["short_title"]),role != "lead")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir",type=Path)
    print("TEST_ONLY",make_demo_issue(parser.parse_args().output_dir))
