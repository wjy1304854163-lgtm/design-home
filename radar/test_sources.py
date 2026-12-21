from datetime import datetime, timezone
import json
import unittest
from unittest.mock import patch

import sources


NOW = datetime(2026, 7, 11, 12, tzinfo=timezone.utc)
APPLE = b"""<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>iPad design</title><published>2026-07-11T11:00:00Z</published>
<link rel="alternate" href="https://www.apple.com/newsroom/ipad"/>
<summary>Hardware details</summary></entry>
<entry><title>iPhone</title><published>2026-06-29T12:00:00Z</published>
<link href="https://www.apple.com/newsroom/old"/></entry>
<entry><title>Galaxy</title><published>2026-07-11T11:00:00Z</published>
<link href="https://example.com/forged"/></entry></feed>"""
AWARD = b"""<rss><channel>
<item><title>IDEA awards</title><pubDate>Sat, 20 Jun 2026 08:00:00 GMT</pubDate>
<link>https://good-design.org/awards</link></item>
<item><title>Jobs</title><pubDate>Sat, 20 Jun 2026 08:00:00 GMT</pubDate>
<link>https://good-design.org/jobs</link></item></channel></rss>"""


class TestChannels(unittest.TestCase):
    @patch("sources.get", return_value=APPLE)
    def test_brand(self, _):
        items = sources.official("Apple Newsroom", NOW)
        self.assertEqual([x["title"] for x in items], ["iPad design"])
        self.assertEqual(items[0]["channel"], sources.BRAND)

    @patch("sources.get", return_value=AWARD)
    def test_awards(self, _):
        items = sources.official("Good Design Australia", NOW)
        self.assertEqual([x["title"] for x in items], ["IDEA awards"])
        self.assertEqual(items[0]["channel"], sources.AWARD)

    @patch("sources.get", return_value=b"""
        <a href="/en/news/press/123">2026.7.1 Good Design award winners</a>
        <a href="/en/news/press/2">2026.7.1 Website maintenance</a>
        <a href="/en/news/press/1">Good Design Award archives</a>
        <a href="/en/news/press/2">2026/07/19 Upcoming exhibition</a>""")
    def test_japan(self, _):
        rows = sources.official(sources.JAPAN, NOW)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"], "https://www.g-mark.org/en/news/press/123")
        self.assertEqual(rows[0]["date"][:10], "2026-07-01")

    @patch.dict("sources.os.environ", {}, clear=True)
    @patch("sources.get", side_effect=TimeoutError)
    @patch("sources.search")
    def test_optional(self, search, _):
        items, status = sources.collect(NOW)
        search.assert_not_called()
        self.assertFalse(items)
        self.assertEqual(status[sources.SEARCH], "未配置")
        self.assertIn("失败", status["Samsung Global"])

    def test_search_citations(self):
        link = "https://example.org/design"
        rows = [{"date": "2026-07-10", "url": link}, {"date": "2026-07-01", "url": link},
                {"date": "2026-07-10", "url": "https://example.org/uncited"}]
        block = dict(type="output_text", text=json.dumps(rows),
                     annotations=[{"type": "url_citation", "url": link, "title": "New device"}])
        response = {"output": [{"type": "message", "content": [block]}]}
        items = sources.cited_results(response, NOW)
        self.assertEqual([x["title"] for x in items], ["New device"])


if __name__ == "__main__":
    unittest.main()
