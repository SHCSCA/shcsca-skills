"""Simulated, offline records only. No WeChat credentials or network."""
import json
import re
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from check_issue import ORDER, compare, load, main, prepare_issue
from test_v240 import render_files


class IssueTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folders = [self.root / role for role, _ in ORDER]
        for folder in self.folders:
            render_files(folder, folder.name)

    def prepare(self):
        return prepare_issue(self.folders, self.root)

    def edit(self, n, name, **fields):
        path = self.folders[n] / name
        path.write_text(json.dumps({**load(path), **fields}, ensure_ascii=False), encoding="utf-8")

    def test_handoff_cli_and_stripped_readback(self):
        p = self.root / "issue.json"
        args = [str(f) for f in self.folders]
        self.assertEqual(main([*args, "--out", str(p)]), 0)
        issue = load(p)
        self.assertEqual(issue["status"], "ready_for_draft")
        self.assertNotIn("draft_id", issue)
        self.assertEqual([a["batch_role"] for a in issue["articles"]], [r for r, _ in ORDER])
        stripped = []
        for item in issue["articles"]:
            self.assertTrue((self.root/item["square_file"]).is_file())
            content = re.sub(r' data-[\w-]+="[^"]*"', "", item["content"])
            content = content.replace("<img src=", "<img data-src=")
            stripped.append(dict(title=item["title"], author=item["author"], digest=item["digest"],
                                 cover_url=item["cover_url"], content=f"<div>{content}</div>"))
        rb = self.root / "readback.json"
        receipt = self.root / "receipt.json"
        rb.write_text(json.dumps(dict(draft_id="D1", issue_id=issue["issue_id"], articles=stripped)))
        self.assertEqual(main([*args, "--readback", str(rb), "--draft-id", "D1", "--out", str(receipt)]), 0)
        self.assertEqual(load(receipt)["status"], "readback_match")
        self.assertEqual(load(receipt)["fingerprint"], issue["fingerprint"])
        self.assertNotIn("articles", load(receipt))

    def test_missing_swapped_repeated_and_wrong_issue(self):
        for order in ([0, 1], [0, 2, 1], [0, 1, 1], [0, 1, 2, 2]):
            with self.subTest(order=order), self.assertRaises(ValueError):
                prepare_issue([self.folders[i] for i in order], self.root)
        render_files(self.folders[1], "support_1", "different")
        with self.assertRaises(ValueError):
            self.prepare()

    def test_reject_unready_or_stale(self):
        for field, value in [("wechat_ready", False), ("batch_role", "support_2"),
                             ("article_title", "旧标题"), ("gif_mobile_playback_confirmed", False),
                             ("validation_errors", ["错误"]), ("footer_verified", False),
                             ("dual_cover_mobile_verified", False)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.edit(0, "layout-report.json", **{field: value})
                self.prepare()
            render_files(self.folders[0])

    def test_reject_postrender_copy_or_double_footer(self):
        path = self.folders[0] / "article.wechat.html"
        html = path.read_text(encoding="utf-8")
        footer = html[html.index('<section data-component="fixed-follow-hook"'):]
        for edited in (html.replace("甲", "改", 1), html + footer):
            path.write_text(edited, encoding="utf-8")
            with self.assertRaises(ValueError):
                self.prepare()

    def test_changed_or_incomplete_readback(self):
        issue = self.prepare()
        data = dict(draft_id="D1", issue_id=issue["issue_id"], articles=issue["articles"])
        for key in ("draft_id", "issue_id", "articles", "cover_url", "content", "digest", "author"):
            rb = deepcopy(data)
            (rb if key in rb else rb["articles"][0]).pop(key)
            with self.subTest(key=key):
                self.assertEqual(compare(issue, self.folders, rb, "D1")["status"], "pending_verification")
        self.assertEqual(compare(issue, self.folders, data, None)["status"], "pending_verification")
        self.assertEqual(compare(issue, self.folders, data, "D2")["status"], "mismatch")
        for key in ("cover_url", "content", "digest", "title", "author", "draft_id"):
            rb = deepcopy(data)
            rb["articles"][1][key] = "不匹配"
            with self.subTest(key=key):
                self.assertEqual(compare(issue, self.folders, rb, "D1")["status"], "mismatch")
        for selection in ([0, 2, 1], [0, 1], [0, 1, 1]):
            rb = dict(data, articles=[data["articles"][i] for i in selection])
            self.assertEqual(compare(issue, self.folders, rb, "D1")["status"], "mismatch")

    def test_duplicate_cover_or_credential_url(self):
        for url in ["https://assets.example/lead/wide.png", "https://assets.example/cover?access_token=simulated"]:
            man = load(self.folders[1] / "asset-manifest.json")
            man["assets"][-1]["url"] = url
            self.edit(1, "asset-manifest.json", assets=man["assets"])
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.prepare()

    def test_gif_cannot_fill_two_seats(self):
        (self.folders[2]/"play0.gif").write_bytes((self.folders[1]/"play0.gif").read_bytes())
        with self.assertRaisesRegex(ValueError, "动态演示重复"):
            self.prepare()

    def test_cover_media_id_and_fingerprint(self):
        for n, folder in enumerate(self.folders):
            manifest = load(folder / "asset-manifest.json")
            manifest["assets"][-1]["thumb_media_id"] = f"mock-{n}"
            self.edit(n, "asset-manifest.json", assets=manifest["assets"])
        issue = self.prepare()
        rb = dict(draft_id="D1", issue_id=issue["issue_id"], fingerprint=issue["fingerprint"],
                  articles=deepcopy(issue["articles"]))
        for a in rb["articles"]:
            del a["cover_url"]
        self.assertEqual(compare(issue, self.folders, rb, "D1")["status"], "readback_match")
        rb["fingerprint"] = "stale"
        self.assertIn("fingerprint", compare(issue, self.folders, rb, "D1")["mismatched"])
        rb["articles"][1]["thumb_media_id"] = "mock-2"
        self.assertIn("support_1.thumb_media_id", compare(issue, self.folders, rb, "D1")["mismatched"])

    def test_missing_image_gif_or_duplicate_footer(self):
        issue = self.prepare()
        article = issue["articles"][0]
        html = article["content"]
        footer = html[html.index('<section data-component="fixed-follow-hook"'):]
        for content, field in [(html + footer, "footer"), (html.replace(".gif", ".jpg"), "images"),
                               (re.sub(r"<img [^>]+>", "", html, count=1), "images")]:
            rb = dict(draft_id="D1", issue_id=issue["issue_id"], articles=deepcopy(issue["articles"]))
            rb["articles"][0]["content"] = content
            check = compare(issue, self.folders, rb, "D1")
            self.assertIn("lead." + field, check["mismatched"])
            self.assertEqual(check["status"], "mismatch")


if __name__ == "__main__":
    unittest.main()
