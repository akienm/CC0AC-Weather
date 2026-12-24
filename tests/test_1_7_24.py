"""1.7.24: the forecast's rain line said "after a 0–20% chance, it rained on 0 of 10 days",
which Akien read (2026-12-23) as no rain in the last 10 days, the day after it rained. It counts
the days the forecast gave that chance, however long ago, and says so."""
import unittest
from pathlib import Path

PAGE = (Path(__file__).resolve().parent.parent / "weather.html").read_text(encoding="utf-8")


class TheRainLineSaysWhatItCounts(unittest.TestCase):
    def test_it_names_the_days_it_counts(self):
        part = PAGE.split("function rainHere")[1].split("\n}\n")[0]
        self.assertIn("days the forecast gave a", part)
        self.assertNotIn("after a ${band.from}", part)

    def test_none_rather_than_zero(self):
        part = PAGE.split("function rainHere")[1].split("\n}\n")[0]
        self.assertIn("'none'", part)


if __name__ == "__main__":
    unittest.main()
