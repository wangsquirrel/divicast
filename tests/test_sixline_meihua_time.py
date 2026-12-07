"""Offline fingerprints of externally calculated 梅花易数 civil-time casts."""

import csv
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from tyme4py.solar import SolarDay

from divicast.sixline import DivinatorySymbol, to_standard_format

FIXTURE = Path(__file__).parent / "fixtures" / "sixline_meihua_time.csv"


class TestSixlineMeihuaTime(unittest.TestCase):
    def test_all_reachable_casts_and_witnesses(self):
        with FIXTURE.open(encoding="utf-8", newline="") as source:
            cases = list(csv.DictReader(source))
        year_branches = {case["time_utc8"]: case["year_branch"] for case in cases}
        self.assertEqual(year_branches["2020-01-24T23:59:59"], "亥")
        self.assertEqual(year_branches["2020-01-25T00:00:00"], "子")
        coverage = {}
        with patch("divicast.sixline.casting.random.randrange", side_effect=AssertionError("no random")):
            for case in cases:
                with self.subTest(case=case["case"], time=case["time_utc8"]):
                    now = datetime.fromisoformat(case["time_utc8"])
                    lunar = SolarDay.from_ymd(now.year, now.month, now.day).get_lunar_day()
                    month = lunar.get_lunar_month()
                    year_branch = month.get_lunar_year().get_sixty_cycle().get_earth_branch().get_name()
                    self.assertEqual(year_branch, case["year_branch"])
                    self.assertEqual((month.get_month(), lunar.get_day(), int(month.is_leap())),
                                     tuple(int(case[k]) for k in ("lunar_month", "lunar_day", "leap")))

                    ds = DivinatorySymbol.from_meihua_time(now)
                    chart = to_standard_format(ds).model_dump(mode="json", exclude_none=True)
                    values = list(map(int, case["line_values"]))
                    self.assertEqual(chart["time"], now.isoformat(sep=" "))
                    self.assertEqual(chart["line_values"], values)
                    self.assertEqual(chart["casting"], {"input_format": "meihua_time", "values": values})
                    origin, variant = chart["benguaming"], chart["bianguaming"]
                    self.assertEqual((origin, variant), (case["origin"], case["variant"]))
                    self.assertEqual(
                        [i for i in range(1, 7) if chart[f"yao_{i}"]["origin"]["is_changed"]],
                        [int(case["moving"])],
                    )
                    if case["case"] == "full":
                        self.assertNotIn((origin, variant), coverage)
                        coverage[origin, variant] = now
        self.assertEqual(len(coverage), 192)
        self.assertEqual(len({o for o, _ in coverage}), 64)
        self.assertEqual(len({v for _, v in coverage}), 64)

    def test_time_cast_is_independent_of_pillar_day_boundary(self):
        now = datetime(2025, 1, 28, 23)
        cases = [
            (None, "default_next_day", "23:00", "甲辰 丁丑 戊戌 壬子"),
            ({"zi_hour": "lunar_sect2_day_same"}, "lunar_sect2_day_same", "00:00", "甲辰 丁丑 丁酉 壬子"),
        ]
        for rules, zi_hour, boundary, pillars in cases:
            with self.subTest(zi_hour=zi_hour):
                chart = to_standard_format(DivinatorySymbol.from_meihua_time(now, calc_rules=rules))
                self.assertEqual(chart.time, "2025-01-28 23:00:00")
                self.assertEqual(chart.bazi, pillars)
                self.assertEqual(chart.calendar.zi_hour, zi_hour)
                self.assertEqual(chart.calendar.day_boundary, boundary)
                self.assertEqual(chart.calendar.pillar_source, "time")
                self.assertEqual(chart.line_values, [8, 8, 7, 8, 9, 8])

    def test_random_entry_is_unchanged_and_aware_input_is_rejected(self):
        with self.assertRaises(ValueError):
            DivinatorySymbol.from_meihua_time(datetime(2025, 1, 1, tzinfo=timezone.utc))
        with patch("divicast.sixline.casting.random.randrange", return_value=0) as random_draw:
            chart = DivinatorySymbol.create(now=datetime(2025, 1, 1))
        self.assertEqual(random_draw.call_count, 6)
        self.assertEqual(chart.casting.input_format, "random_three_coins")
        self.assertEqual(chart.line_values, (6,) * 6)
