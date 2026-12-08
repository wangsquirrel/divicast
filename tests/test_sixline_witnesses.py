"""Classical chart witnesses and external calendar anchors, not output snapshots."""

import unittest
from datetime import datetime

from tests.sixline_cases import BRANCHES, CROSSCHECK, WITNESSES, chart, chart_from_record, expected_stars

RELATIVES = dict(zip("父兄子财官", ("父母", "兄弟", "子孙", "妻财", "官鬼"), strict=True))


class TestSixlineWitnesses(unittest.TestCase):
    def assert_line(self, actual, expected):
        self.assertEqual(actual["relative"], RELATIVES[expected[-1]])
        self.assertEqual(actual["zhi"], expected[-2])
        if len(expected) == 3:
            self.assertEqual(actual["gan"], expected[0])

    def test_classical_chart_witnesses(self):
        for case in WITNESSES["cases"]:
            with self.subTest(case=case["id"]):
                result = chart_from_record(
                    case["values"], month=case.get("month") or "寅", day=case.get("day", "甲子"),
                )
                self.assertEqual(result["calendar"]["pillar_source"], "provided")
                self.assertEqual(result["benguaming"], case["origin"])
                self.assertEqual(result["bianguaming"], case["variant"])
                self.assertEqual(result["guagong"], case["palace"])
                lines = [result[f"yao_{i}"] for i in range(1, 7)]
                self.assertEqual([i for i, x in enumerate(lines, 1) if x["origin"]["is_subject"]], [case["shi"]])
                ying = (case["shi"] + 2) % 6 + 1
                self.assertEqual([i for i, x in enumerate(lines, 1) if x["origin"]["is_object"]], [ying])
                self.assertEqual(
                    [i for i, x in enumerate(lines, 1) if x["origin"]["is_changed"]],
                    sorted(map(int, case["changed"])),
                )
                for i, (actual, expected) in enumerate(zip(lines, case["lines"], strict=True), 1):
                    with self.subTest(line=i):
                        self.assert_line(actual["origin"], expected)
                        if str(i) in case["changed"]:
                            self.assert_line(actual["variant"], case["changed"][str(i)])
                        if str(i) in case.get("hidden", {}):
                            self.assert_line(actual["origin"]["fushen"], case["hidden"][str(i)])
                if case.get("month"):
                    self.assertEqual(result["yuejian"], case["month"])
                if "day" in case:
                    self.assertEqual(result["richen"], case["day"][1])
                if "empty" in case:
                    self.assertEqual(result["kongwang"], case["empty"])
                if "spirits" in case:
                    self.assertEqual([x["liushen"] for x in lines], case["spirits"])

    def test_thirteen_stars_across_sixty_days_and_twelve_months(self):
        cases = [(day, "寅") for day in CROSSCHECK["calendar_by_day"]]
        cases.extend(("甲子", month) for month in BRANCHES if month != "寅")
        for day, month in cases:
            with self.subTest(day=day, month=month):
                stars = chart_from_record([7] * 6, day=day, month=month)["shensha"]
                expected = expected_stars(day, month)
                self.assertEqual(len(stars), 13)
                self.assertEqual({row["name"]: row["zhi"] for row in stars},
                                 {name: list(positions) for name, positions in expected.items()})

    def test_month_changes_at_jie_but_not_at_zhongqi(self):
        for term in WITNESSES["solar_terms"]:
            for side in ("before", "after"):
                when, year, month = term[side]
                with self.subTest(term=term["term"], side=side):
                    result = chart(datetime.fromisoformat(when), line_values=[7] * 6)
                    self.assertEqual(result["bazi"].split()[:2], [year, month])
                    self.assertEqual(result["yuejian"], month[1])
