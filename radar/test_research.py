"""Offline article and vision integration tests with a real decoded picture."""
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from PIL import Image
import research

URL = "https://example.org/product/story"
ITEM = dict(url=URL, title="Foldable light", summary="An adjustable lamp.")
PAGE = b"""<html><head><meta property="og:image" content="/cover.jpg"></head>
<body><nav>Menu</nav><article>
<p>The recycled aluminum housing weighs 230 g.</p>
<p>The beam can be adjusted by hand.</p>
<aside><p>Click here for 30% off.</p></aside>
<img src="http://insecure.invalid/a.jpg">
<img src="/logo.png"><img data-src="/lamp(2).jpg">
</article><footer><p>Related stories</p></footer></body></html>"""


def photo(size=(320, 240)):
    buffer = BytesIO()
    Image.new("RGB", size, "red").save(buffer, format="JPEG")
    return buffer.getvalue()


class Research(unittest.TestCase):
    def test_article_candidates_and_measurements(self):
        text, urls = research.article(PAGE, URL)
        self.assertEqual(text, "The recycled aluminum housing weighs 230 g.\nThe beam can be adjusted by hand.")
        self.assertEqual(urls, ["https://example.org/cover.jpg", "https://example.org/lamp(2).jpg"])
        self.assertEqual(research.evidence(text), ["The recycled aluminum housing weighs 230 g."])
        self.assertEqual(research.evidence("加工时使用合金。详情另见。"), ["加工时使用合金。"])

    @patch("research.describe", return_value="A red rectangular light.")
    @patch("research.get", side_effect=[PAGE, photo((1, 1)), photo()])
    def test_ignore_tracking_pixel_and_pass_picture_to_model(self, get, model):
        result = research.enrich(ITEM)
        self.assertEqual(result["image"], "https://example.org/lamp%282%29.jpg")
        self.assertEqual(model.call_args.args[0].size, (320, 240))
        self.assertEqual(result["visual"], model.return_value)
        self.assertTrue(result["tech"])

    @patch("research.get", side_effect=HTTPError(URL, 403, "Forbidden", {}, None))
    def test_blocked(self, get):
        result = research.enrich(ITEM)
        self.assertIn("403", result["status"])
        self.assertFalse(any(result[k] for k in ("text", "image", "tech", "visual")))

    @patch("research.describe", side_effect=RuntimeError("no weights"))
    @patch("research.get", side_effect=[TimeoutError(), photo()])
    def test_rss_image_and_unavailable_weights(self, get, model):
        result = research.enrich(dict(ITEM, image="https://example.org/feed.jpg"))
        self.assertTrue(result["image"].endswith("feed.jpg"))
        self.assertIn("RuntimeError", result["status"])
        self.assertFalse(result["text"] or result["visual"])

    @patch("research.get", return_value=b"<article><p>Brushed steel.</p></article>")
    def test_no_image(self, get):
        result = research.enrich(ITEM)
        self.assertEqual(result["tech"], ["Brushed steel."])
        self.assertIn("无配图", result["status"])


if __name__ == "__main__":
    unittest.main()
