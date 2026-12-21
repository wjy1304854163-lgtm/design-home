import tempfile
import unittest
from pathlib import Path

from library import build


def case(day, title, category="出行", focus=False):
    return dict(day=day, title=title, url=f"https://example.org/{day}",
                source="Design", channel="品牌官网", category=category, score=85,
                important=focus, note="质感如何？", image="https://example.org/photo.jpg",
                visual="a red chair", tech=["steel | wood"], status="已提取正文")


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def read(self, filename):
        return (self.root / filename).read_text(encoding="utf-8")

    def test_empty(self):
        build(self.root, [], "2026-01-01")
        self.assertIn("暂无", self.read("monthly/2026-01.md"))
        self.assertIn("(2026-01.md)", self.read("monthly/README.md"))
        self.assertIn("暂未收录", self.read("competitors/README.md"))

    def test_year_boundary_and_linked_cases(self):
        rows = [case("2025-12-01", "prior", "家具与照明"),
                case("2025-12-30", "outside"),
                case("2026-01-01", "Bike [1]", focus=True),
                case("2026-01-03", "Scooter"),
                case("2026-01-10", "future")]
        build(self.root, rows, "2026-01-03")
        self.assertIn("2025-12-31", self.read("monthly/2025-12.md"))
        current = self.read("monthly/2026-01.md")
        self.assertIn("| 出行 | 2 | 100% | 0 | +2 |", current)
        self.assertIn("| 家具与照明 | 0 | 0% | 1 | -1 |", current)
        self.assertIn("[Scooter](https://example.org/2026-01-03)", current)
        self.assertNotIn("future", current)
        cases = self.read("competitors/README.md")
        self.assertIn(r"Bike \[1\]", cases)
        self.assertIn(r"steel \| wood", cases)
        ideas = self.read("inspiration/README.md")
        self.assertIn("a red chair", ideas)
        self.assertIn("质感如何？", ideas)
        self.assertIn("photo.jpg", ideas)
        self.assertNotIn("Scooter", cases + ideas)
        build(self.root, list(reversed(rows)), "2026-01-03")
        self.assertEqual(current, self.read("monthly/2026-01.md"))

    def test_missing_evidence_and_no_baseline(self):
        item = dict(case("2024-02-29", "Chair", "家具与照明", True),
                    note="", visual="", image="", tech=[])
        build(self.root, [item], "2024-02-29")
        self.assertIn("上月对应时段暂无样本", self.read("monthly/2024-02.md"))
        self.assertIn("待核对原文", self.read("competitors/README.md"))
        self.assertIn("坐姿", self.read("inspiration/README.md"))


if __name__ == "__main__":
    unittest.main()
