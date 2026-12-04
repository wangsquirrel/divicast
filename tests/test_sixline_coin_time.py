"""End-to-end check: real UTC+08 time and physical coin counts, no injected pillars."""

import json
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from divicast.sixline import DivinatorySymbol, to_standard_format
from tests.test_sixline_witnesses import WITNESSES

FIXTURE = Path(__file__).parent / "fixtures" / "sixline_coin_time.json"
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
HUAGAI = WITNESSES["huagai"]["expected_by_day_branch"]


def packed(line):
    return "".join(line[key] for key in ("gan", "zhi", "wuxing", "relative"))


class TestSixlineCoinTime(unittest.TestCase):
    def test_real_time_and_explicit_coin_counts_against_external_witnesses(self):
        types = {"六合卦", "六冲卦", "游魂卦", "归魂卦"}
        for case in CASES:
            expected = case["expected"]
            now = datetime.fromisoformat(case["now"])
            back = case["back_counts"]
            for side, counts in (("back", back), ("text", [3 - count for count in back])):
                with self.subTest(case=case["id"], side=side):
                    with patch("divicast.sixline.casting.random.randrange", side_effect=AssertionError("random cast")):
                        chart = to_standard_format(DivinatorySymbol.create(
                            now=now, coin_counts=counts, coin_side=side,
                            calc_rules={"zi_hour": case["zi_hour"]},
                        )).model_dump(mode="json", exclude_none=True)
                    self.assertEqual(chart["casting"], {"input_format": "coin_counts", "values": counts, "coin_side": side})
                    self.assertEqual(chart["line_values"], expected["line_values"])
                    self.assertEqual(chart["yaogua"], [x - 6 for x in expected["line_values"]])
                    self.assertEqual(chart["time"], now.isoformat(sep=" "))
                    self.assertEqual(chart["calendar"]["pillar_source"], "time")
                    self.assertEqual(chart["calendar"]["zi_hour"], case["zi_hour"])
                    self.assertEqual(chart["bazi"], expected["pillars"])
                    self.assertEqual(chart["yuejian"], expected["month"])
                    self.assertEqual(chart["richen"], expected["day"])
                    self.assertEqual(chart["kongwang"], expected["void"])
                    shensha = {row["name"]: row["zhi"] for row in chart["shensha"]}
                    self.assertEqual(shensha["华盖"], [HUAGAI[expected["day"]]])
                    self.assertEqual(chart["benguaming"], expected["origin"])
                    self.assertEqual(chart["bianguaming"], expected["variant"])
                    self.assertEqual(chart["guagong"], expected["palace"])
                    self.assertEqual(
                        [set(chart[key]) & types for key in ("bengua_type", "biangua_type")],
                        [{x} if x else set() for x in expected["types"]],
                    )
                    for i, value in enumerate(expected["line_values"], 1):
                        row = chart[f"yao_{i}"]
                        with self.subTest(line=i):
                            self.assertEqual(row["liushen"], expected["spirits"][i - 1])
                            o, v = row["origin"], row["variant"]
                            self.assertEqual(packed(o), expected["origin_lines"][i - 1])
                            self.assertEqual(packed(v), expected["variant_lines"][i - 1])
                            self.assertEqual(o["line"], "⚊" if value in (7, 9) else "⚋")
                            self.assertEqual(v["line"], "⚊" if value in (6, 7) else "⚋")
                            self.assertIs(o["is_subject"], i == expected["shi"])
                            self.assertIs(o["is_object"], i == expected["ying"])
                            self.assertIs(o["is_changed"], i in expected["moving"])
                            self.assertEqual(
                                packed(o["fushen"]) if "fushen" in o else None, expected["hidden"].get(str(i)),
                            )
