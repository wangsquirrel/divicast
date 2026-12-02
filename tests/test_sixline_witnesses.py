"""Classical chart witnesses and external calendar anchors, not output snapshots."""

import json
import unittest
from datetime import datetime
from pathlib import Path

from divicast.entities.ganzhi import SixtyJiazi
from divicast.entities.pillars import FourPillars
from divicast.sixline import DivinatorySymbol, to_standard_format

WITNESSES = json.loads(
    (Path(__file__).parent / "fixtures/sixline_witnesses.json").read_text(encoding="utf-8")
)
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
RELATIVES = dict(zip("父兄子财官", ("父母", "兄弟", "子孙", "妻财", "官鬼"), strict=True))


def chart(values, *, now=datetime(2000, 1, 1, 12), **kwargs):
    return to_standard_format(
        DivinatorySymbol.create(now=now, line_values=values, **kwargs)
    ).model_dump(mode="json", exclude_none=True)


def chart_from_record(values, *, month="寅", day="甲子"):
    # Use the source's day and month branch directly. The unreported fields
    # and display time are placeholders, not claimed historical dates.
    month_pillar = "甲乙"[BRANCHES.index(month) % 2] + month
    bazi = FourPillars(*(SixtyJiazi.parse(x) for x in ("甲子", month_pillar, day, "甲子")))
    return chart(values, bazi=bazi)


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

    def test_huagai_is_the_tomb_branch_of_the_day_branch_trine(self):
        for branch, expected in WITNESSES["huagai"]["expected_by_day_branch"].items():
            with self.subTest(day_branch=branch):
                day = "甲乙"[BRANCHES.index(branch) % 2] + branch
                result = chart_from_record([7] * 6, day=day)
                stars = {x["name"]: x["zhi"] for x in result["shensha"]}
                self.assertEqual(stars["华盖"], [expected])

    def test_month_changes_at_jie_but_not_at_zhongqi(self):
        for term in WITNESSES["solar_terms"]:
            for side in ("before", "after"):
                when, year, month = term[side]
                with self.subTest(term=term["term"], side=side):
                    result = chart([7] * 6, now=datetime.fromisoformat(when))
                    self.assertEqual(result["bazi"].split()[:2], [year, month])
                    self.assertEqual(result["yuejian"], month[1])

    def test_modern_equivalents_connect_calendar_to_classical_charts(self):
        cases = {case["id"]: case for case in WITNESSES["cases"]}
        for example in WITNESSES["modern_equivalents"]:
            with self.subTest(case=example["case"], now=example["now"]):
                case = cases[example["case"]]
                result = chart(case["values"], now=datetime.fromisoformat(example["now"]))
                self.assertEqual(result["calendar"]["pillar_source"], "time")
                self.assertEqual(result["bazi"], example["pillars"])
                self.assertEqual(result["richen"], case["day"][1])
                self.assertEqual(result["yuejian"], case["month"])
                self.assertEqual(result["kongwang"], example["empty"])
                self.assertEqual(result["yao_1"]["liushen"], example["first_spirit"])
                self.assertEqual(result["benguaming"], case["origin"])
                self.assertEqual(result["bianguaming"], case["variant"])
                for i, expected in case["changed"].items():
                    self.assert_line(result[f"yao_{i}"]["variant"], expected)
