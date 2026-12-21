import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timedelta
import daily


class Radar(unittest.TestCase):
    def test_parse(self):
        now = datetime.now(daily.TZ)
        for age, expected in [(0, 1), (4, 0)]:
            stamp = (now - timedelta(days=age)).isoformat()
            xml = f'<feed xmlns="urn:atom"><entry><title>Robot</title><link href="https://example.org/a?utm_test=x"/><updated>{stamp}</updated></entry></feed>'
            rows = list(daily.parse(xml, "test", now))
            self.assertEqual(len(rows), expected)
            if rows:
                self.assertEqual(rows[0]["url"], "https://example.org/a")

    @patch("daily.sources.collect", return_value=([], {}))
    @patch("daily.editor.ratings", side_effect=ImportError)
    @patch("daily.research.enrich", side_effect=AssertionError("should not fetch below threshold"))
    def test_archive(self, *_):
        now = datetime.now(daily.TZ)
        xml = f'<rss><channel><item><title>New chair</title><pubDate>{now.isoformat()}</pubDate><link>https://example.org/a</link></item></channel></rss>'
        rows = list(daily.parse(xml, "test", now))
        with tempfile.TemporaryDirectory() as tmp, patch.object(daily, "fetch", return_value=rows) as fetch, patch.object(daily.editor, "analyze") as ai:
            folder = Path(tmp)
            ai.return_value = ["座椅。如何验证支撑？"]
            daily.run(folder)
            daily.run(folder)
            report = next(folder.glob("????-*.md"))
            self.assertEqual(report.read_text().count("支撑"), 1)
            ai.side_effect = TimeoutError
            fetch.return_value = [dict(rows[0], title="Lamp", url="https://example.org/b")]
            daily.run(folder)
            self.assertIn("原文索引", report.read_text())
            fetch.return_value = None
            with self.assertRaises(RuntimeError):
                daily.run(folder)


if __name__ == "__main__":
    unittest.main()
