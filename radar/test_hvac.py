import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import daily
import hvac


class IndustryTests(unittest.TestCase):
    def test_topics_and_exclusions(self):
        for title, expected in [
            ("Low GWP refrigerants", "制冷技术与工质"),
            ("新风系统的通风测试", "新风与空气品质"),
            ("Building automation", "楼宇控制与能效"),
            ("Waste heat recovery", "余热与储能"),
            ("New air conditioner", "空调与冷热源"),
            ("Webinar on new heat pumps", None),
            ("Phone case", None),
        ]:
            self.assertEqual(hvac.topic(title, ""), expected)

    def test_rss(self):
        now = datetime.now(daily.TZ)
        for days, count in [(5, 1), (8, 0), (-1, 0)]:
            stamp = (now - timedelta(days=days)).isoformat()
            xml = f"""<rss><channel><item><title>New heat pump trials</title><pubDate>{stamp}</pubDate>
            <link>https://example.org/news?utm_medium=email</link></item></channel></rss>"""
            items = list(daily.parse(xml, "Cooling Post", now))
            self.assertEqual(len(items), count)
            if items:
                self.assertEqual(items[0]["url"], "https://example.org/news")
                self.assertEqual(items[0]["channel"], "大暖通")

    @patch("daily.editor.ratings", return_value=[10] * 8)
    @patch("daily.editor.analyze", side_effect=lambda rows, **kw: ["行业动态。" if kw else "设计快讯。"] * len(rows))
    def test_separate_capacity_and_repeat(self, analyze, rank):
        titles = ["New heat pump", "New heat pump system", "Smart thermostat", "Air filtration"]
        rows = [dict(source="Cooling Post", channel="大暖通", title=t, date="2026-12-21",
                     url=f"https://example.org/hvac/{i}", summary="") for i, t in enumerate(titles)]
        rows += [dict(source="Studio", channel="设计媒体", title=f"Chair {i}", date="2026-12-21",
                      url=f"https://example.org/design/{i}", summary="") for i in range(8)]
        with tempfile.TemporaryDirectory() as tmp, patch("daily.collect", return_value=(rows, {})):
            folder = Path(tmp)
            daily.run(folder)
            report = next(folder.glob("????-??-??.md"))
            first = report.read_text()
            daily.run(folder)
            self.assertEqual(report.read_text(), first)
            self.assertEqual(first.count("行业动态。"), 3)
            self.assertEqual(first.count("设计快讯。"), 8)
            self.assertEqual(analyze.call_count, 2)
            records = json.loads(next((folder/"hvac").glob("*.json")).read_text())
            self.assertEqual(len({r["topic"] for r in records}), 3)
            self.assertIn(report.name + "#" + hvac.TITLE, (folder/"hvac/README.md").read_text())

    def test_unavailable(self):
        self.assertIn("暂不可用", hvac.section([], {})[-1])
        self.assertIn("暂无", hvac.section([], {"Cooling Post": "成功 0 条"})[-1])

    @patch("daily.editor.analyze", side_effect=TimeoutError)
    def test_fallback(self, _):
        raw = [dict(source="EHPA", title="Heat pump study", url="https://example.org/story",
                    date="2026-12-20", summary="Field testing")]
        entries, seen = [], {}
        hvac.update(raw, entries, seen, "2026-12-21", daily.keys)
        self.assertIn("> Field testing", "\n".join(hvac.section(entries, {})))
        tomorrow = []
        hvac.update(raw, tomorrow, seen, "2026-12-22", daily.keys)
        self.assertEqual(tomorrow, [])

    def test_editorial_context(self):
        self.assertEqual(hvac.excerpt("Trial. Read More... The post Trial appeared first on HPAC."), "Trial.")
        self.assertIn("生效", hvac.question({"title": "Water heater efficiency rule"}))
        self.assertIn("蓄冰槽", hvac.question({"title": "Ice Thermal Storage unit"}))
