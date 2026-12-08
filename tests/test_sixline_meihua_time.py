"""Offline fingerprints of externally calculated 梅花易数 civil-time casts."""

import unittest
from collections import defaultdict
from datetime import datetime, timedelta
from unittest.mock import patch

from tyme4py.solar import SolarDay

from divicast.sixline import DivinatorySymbol, to_standard_format
from tests.sixline_cases import BRANCHES, MEIHUA_CASES, MEIHUA_YEAR_TURN


class TestSixlineMeihuaTime(unittest.TestCase):
    def test_all_reachable_casts_and_witnesses(self):
        coverage = {}
        with patch("divicast.sixline.casting.random.randrange", side_effect=AssertionError("no random")):
            for case in MEIHUA_CASES:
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

    def test_lunar_dates_and_named_witnesses(self):
        groups = defaultdict(list)
        for row in MEIHUA_CASES:
            groups[row["case"]].append(row)
        self.assertEqual(len({row["time_utc8"] for row in MEIHUA_CASES}), len(MEIHUA_CASES))
        full = groups["full"]
        self.assertEqual({row["year_branch"] for row in full}, set("辰巳午"))
        self.assertEqual({int(row["lunar_month"]) for row in full}, set(range(1, 13)))
        self.assertEqual({row["leap"] for row in full}, {"0", "1"})
        classical = {
            row["case"]: (row["year_branch"], row["lunar_month"], row["lunar_day"],
                          row["hour_index"], row["origin"], row["moving"], row["variant"])
            for row in MEIHUA_CASES if row["case"].startswith("古例")
        }
        self.assertEqual(classical, {
            "古例观梅": ("辰", "12", "17", "9", "革", "1", "咸"),
            "古例牡丹": ("巳", "3", "16", "4", "姤", "5", "鼎"),
        })
        self.assertEqual([(r["year_branch"], r["hour_index"]) for r in groups["乙巳春节"]],
                         [("辰", "12"), ("辰", "1"), ("辰", "1"), ("巳", "1"), ("巳", "1"), ("巳", "2")])
        self.assertEqual([(r["time_utc8"], r["year_branch"]) for r in groups["庚子春节"]],
                         list(zip(MEIHUA_YEAR_TURN, "亥子", strict=True)))
        self.assertEqual([(r["lunar_day"], r["leap"]) for r in groups["进入闰六月"]], [("30", "0"), ("1", "1")])
        ordinary, leap = groups["六月与闰六月"]
        self.assertEqual((ordinary["leap"], leap["leap"]), ("0", "1"))
        self.assertEqual(ordinary["line_values"], leap["line_values"])
        self.assertEqual([r["year_branch"] for r in groups["立春"]], ["巳", "巳"])

    def test_all_twelve_double_hour_transitions(self):
        edges = {datetime.fromisoformat(row["time_utc8"]): row for row in MEIHUA_CASES if row["case"] == "时辰交界"}
        starts = {when: row for when, row in edges.items() if when.minute == when.second == 0}
        self.assertEqual(len(edges), 24)
        self.assertEqual({when.hour for when in starts}, set(range(1, 24, 2)))
        self.assertEqual({row["year_branch"] for row in starts.values()}, set(BRANCHES))
        self.assertEqual({int(row["lunar_month"]) for row in starts.values()}, set(range(1, 13)))
        self.assertEqual({row["leap"] for row in starts.values()}, {"0", "1"})
        for when, row in starts.items():
            with self.subTest(when=when):
                before = edges[when - timedelta(seconds=1)]
                previous_hour = (when.hour + 1) // 2
                self.assertEqual((int(before["hour_index"]), int(row["hour_index"])),
                                 (previous_hour, previous_hour % 12 + 1))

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
