"""Historical and modern date witnesses through the standard-value and physical-coin factories."""

import unittest
from datetime import datetime
from unittest.mock import patch

from divicast.sixline import DivinatorySymbol
from tests.sixline_cases import COIN_TIME_CASES, DAY_BRANCH_STARS, WITNESSES, assert_reference_cast, chart


class TestSixlineCoinTime(unittest.TestCase):
    def test_real_time_casts_against_dated_witnesses(self):
        historical = {case["id"]: case for case in WITNESSES["cases"]}
        for case in COIN_TIME_CASES:
            expected = case["expected"]
            now = datetime.fromisoformat(case["now"])
            back = case["back_counts"]
            text = [3 - count for count in back]
            values = expected["line_values"]
            if case["witness"]:
                witness = historical[case["witness"]]
                self.assertEqual((values, expected["origin"], expected["variant"]),
                                 (witness["values"], witness["origin"], witness["variant"]))
                if "day" in witness:
                    self.assertEqual(expected["pillars"].split()[2], witness["day"])
                    self.assertEqual(expected["month"], witness["month"])
            inputs = (
                (DivinatorySymbol.from_line_values, "line_values", values, {}),
                (DivinatorySymbol.from_coin_counts, "coin_counts", back, {"coin_side": "back"}),
                (DivinatorySymbol.from_coin_counts, "coin_counts", text, {"coin_side": "text"}),
            )
            for factory, source, counts, options in inputs:
                with self.subTest(case=case["id"], source=source, **options), patch(
                    "divicast.sixline.casting.random.randrange", side_effect=AssertionError("random cast")
                ):
                    result = chart(now, factory=factory, calc_rules={"zi_hour": case["zi_hour"]},
                                   **{source: counts}, **options)
                    self.assertEqual(result["casting"], {"input_format": source, "values": counts, **options})
                    self.assertEqual(result["line_values"], values)
                    self.assertEqual(result["yaogua"], [v - 6 for v in values])
                    self.assertEqual(result["time"], now.isoformat(sep=" "))
                    self.assertEqual(result["calendar"]["pillar_source"], "time")
                    self.assertEqual(result["calendar"]["zi_hour"], case["zi_hour"])
                    self.assertEqual(result["bazi"], expected["pillars"])
                    self.assertEqual(result["yuejian"], expected["month"])
                    self.assertEqual(result["richen"], expected["day"])
                    self.assertEqual(result["kongwang"], expected["void"])
                    stars = {row["name"]: row["zhi"] for row in result["shensha"]}
                    self.assertEqual(stars["华盖"], [DAY_BRANCH_STARS[expected["day"]]["华盖"]])
                    self.assertEqual([result[f"yao_{i}"]["liushen"] for i in range(1, 7)], expected["spirits"])
                    self.assertEqual((result["benguaming"], result["bianguaming"]),
                                     (expected["origin"], expected["variant"]))
                    assert_reference_cast(self, result, back)
