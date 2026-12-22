import unittest
from datetime import datetime
from unittest.mock import patch

import daily
import hvac
import room_ac as ac


class RoomACTests(unittest.TestCase):
    def test_indoor_units(self):
        for text, tag in [
            ("KFR-35GW/X", ac.WALL), ("KFR-72LW/ABC", ac.FLOOR),
            ("柜式空调", ac.FLOOR), ("壁挂式空调", ac.WALL),
            ("Floor-standing Air Conditioner", ac.FLOOR),
            ("High-wall mini-split", ac.WALL), ("Tower AC", ac.FLOOR),
            ("壁掛けエアコン", ac.WALL), ("벽걸이 에어컨", ac.WALL),
            ("空调挂机挡风板", None), ("挂机游戏", None),
            ("split air conditioner", None), ("Wall mounted light", None),
            ("Portable tower AC", None), ("卧室挂机和客厅柜机空调怎么选", None),
        ]:
            self.assertEqual(ac.kind(text), tag, text)

    def test_prefer_balanced_pair_even_when_newest_blocks_it(self):
        rows = [dict(title=t, region=r, url=f"https://example.org/{i}", topic=ac.kind(t),
                     date=f"2026-12-{21-i}", summary="", source=r, origin="新闻")
                for i, (t, r) in enumerate([("新款空调挂机", "国内"), ("空调柜机", "国内"),
                                            ("海外壁挂式空调", "海外"), ("空调挂机二代", "国内")])]
        rows += [dict(title=t, summary="", url=f"https://example.org/other{i}",
                      source="Other", date="2026-12-20")
                 for i, t in enumerate(["热泵测试", "新风研究", "制冷研究"])]
        entries, seen = [], {}
        with patch("editor.analyze", return_value=["摘要。", "摘要。"]):
            hvac.update(rows, entries, seen, "2026-12-21", daily.keys)
            hvac.update(rows, entries, seen, "2026-12-21", daily.keys)
        self.assertEqual([r["region"] for r in entries[:2]], ["国内", "海外"])
        self.assertEqual([r["topic"] for r in entries[:2]], [ac.FLOOR, ac.WALL])
        self.assertEqual(hvac.share(entries), "2/4（50%）")
        self.assertNotIn(rows[0]["url"], seen)

    def test_repost_and_duplicate(self):
        row = dict(title="壁挂式空调", region="国内", source="品牌", topic=ac.WALL,
                   url="https://example.org/1", date="2026-12-21", origin="官网机型")
        same = dict(row, url="https://example.org/2")
        self.assertEqual(len(ac.select([row, same], [], {}, daily.keys, 2)), 1)
        self.assertFalse(ac.select([row], [], {row['url']: "2026-12-21"}, daily.keys, 2))

    def test_product_card(self):
        self.assertEqual(ac.product_title("Tower AC 6.4kW HTA24 ₹180000 Add to Compare"),
                         "Tower AC 6.4kW HTA24")
        self.assertIn("底座", ac.design_test({"title": "Tower AC Self Clean", "topic": ac.FLOOR}))

    @patch("room_ac.get")
    def test_catalog_reference(self, get):
        get.return_value = b'<a href="/product/msz-ln/">MSZ-LN Series</a><a href="/product/mfz/">MFZ</a>'
        rows = ac.catalog("三菱电机澳大利亚", datetime.now(daily.TZ))
        self.assertEqual(len(rows), 1)
        text = "\n".join(hvac.section([dict(rows[0], note="")], {}))
        self.assertIn("海外 · 空调挂机", text)
        self.assertIn("官网机型 · 采集于", text)
        self.assertNotIn("报道于", text)

    @patch("room_ac.get")
    def test_news(self, get):
        now = datetime.now(daily.TZ)
        get.return_value = f"""<rss><channel>
        <item><title>变频空调柜机发布 - 报社</title><source>报社</source>
        <pubDate>{now.isoformat()}</pubDate><link>https://news.google.com/rss/articles/item</link></item>
        <item><title>旧空调柜机</title><pubDate>1999-01-01</pubDate><link>https://example.org/old</link></item>
        </channel></rss>""".encode()
        rows = ac.news("中国空调柜机资讯", now)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "变频空调柜机发布")
        self.assertEqual(rows[0]["region"], "国内")
