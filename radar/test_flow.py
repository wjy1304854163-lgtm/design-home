import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

import daily
import notify
import web


def sample(n):
    return dict(title=f"Modular chair {n}", url=f"https://example.org/{n}", source="Studio",
                summary="Recycled aluminum", date="2026-12-21", channel="设计媒体")


class Flow(unittest.TestCase):
    @patch("daily.editor.analyze", side_effect=lambda rows: ["如何验证强度？"] * len(rows))
    @patch("daily.research.enrich", return_value={"text": "unpublished body", "tech": ["12 mm"],
                                                 "image": "https://example.org/img.jpg", "visual": "Blue",
                                                 "status": "图像分析完成"})
    @patch("daily.editor.ratings", return_value=[50, 32, 40, 26, 25, 1, 0, 3, 9])
    def test_routing(self, ratings, deep, ai):
        rows = [sample(n) for n in range(9)]
        rows.append(dict(sample(0), title="Alternate", url="https://example.org/0/?utm_source=xx"))
        with tempfile.TemporaryDirectory() as tmp, patch("daily.collect", return_value=(rows, {})):
            folder = Path(tmp)
            daily.run(folder)
            report = next(folder.glob("????-??-??.md"))
            first = report.read_text()
            daily.run(folder)
            self.assertEqual(report.read_text(), first)
            self.assertEqual(deep.call_count, 3)
            self.assertEqual(ai.call_count, 1)
            self.assertEqual(first.count("来源配图"), 3)
            archive = next((folder / "archive").glob("*.json")).read_text()
            self.assertNotIn("unpublished body", archive)
            records = json.loads(archive)
            self.assertEqual(len(records), 9)
            self.assertEqual([r["score"] for r in records if r["important"]], [94, 84, 76])
            self.assertIn("12 mm", (folder/"competitors/README.md").read_text())
            self.assertIn("Blue", (folder/"inspiration/README.md").read_text())
            self.assertIn("9 条", (folder/"monthly/README.md").read_text())

    def test_reject_unsafe_urls(self):
        for url in ["file:///etc/passwd", "https://user@example.org/", "https://127.0.0.1/", "https://local/"]:
            self.assertFalse(web.valid(url))
        with patch("web.socket.getaddrinfo", return_value=[(None, None, None, None, ("10.0.0.1", 443))]):
            with self.assertRaises(ValueError):
                web.get("https://example.org/")

    @patch("notify.build_opener")
    def test_notification(self, opener):
        response = MagicMock()
        response.read.return_value = b'{"code":0}'
        opener.return_value.open.return_value.__enter__.return_value = response
        notify.deliver("https://open.feishu.cn/open-apis/bot/v2/hook/example", "owner/repo",
                       "2026-12-22", [dict(sample(1), important=True, score=80, category="家具")])
        req = opener.return_value.open.call_args.args[0]
        self.assertIn("Modular chair", json.loads(req.data)["content"]["text"])
        with self.assertRaises(ValueError):
            notify.deliver("https://example.org/", "repo", "2026-12-22", [])


class Quality(unittest.TestCase):
    def test_visual_tags(self):
        self.assertEqual(daily.research.appearance("A black phone made of metal. Silver edge."),
                         "黑色、银色")
        self.assertEqual(daily.research.appearance("It is a phone."), "")

    def test_guarded_summary(self):
        note = "**设计要点：** 重量为120克。 **研究问题：** 1. 如何测试？ 2. 为什么？"
        self.assertEqual(daily.editor.concise(note, {"标题": "lamp"}), "如何测试？")
        self.assertEqual(daily.editor.concise(note, {"标题": "120g lamp"}), "重量为120克。 如何测试？")
        self.assertIn("模块", daily.editor.lens(dict(sample(1), tech=[])))
