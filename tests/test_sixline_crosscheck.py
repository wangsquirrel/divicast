"""Full hexagram cross-check against fixed classical and third-party data."""

import json
import unittest
from datetime import timedelta
from itertools import product

from tests.sixline_cases import (
    BRANCHES, CROSSCHECK, DEFAULT_TIME, FIXTURES, HEXAGRAMS, KINSHIPS, STEMS, assert_reference_cast, chart,
    chart_from_record,
)

REFERENCE = json.loads((FIXTURES / "sixline_reference.json").read_text(encoding="utf-8"))
SHAPES = ("⚋", "⚊")
TRANSCRIBE = str.maketrans("孫財應", "孙财应")
PALACE_ELEMENTS = dict(zip("乾兑离震巽坎艮坤", "金金火木木水土土", strict=True))
COMBINING = {"子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未"}
CLASHING = {"子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥"}


class TestSixlineCrosscheck(unittest.TestCase):
    def test_classical_and_external_tables_agree(self):
        """Check the independent sources of the expectations used for all 64 × 64 casts."""
        self.assertEqual(len(HEXAGRAMS), 64)
        self.assertEqual({row["bits"] for row in REFERENCE["hexagrams"]}, HEXAGRAMS.keys())
        pure = REFERENCE["pure_najia"]
        trigram = {r["bits"][:3]: pure[r["name"]] for r in REFERENCE["hexagrams"] if r["name"] in pure}
        stages, relatives = "木火土金水", ("兄弟", "子孙", "妻财", "官鬼", "父母")
        for palace, element in PALACE_ELEMENTS.items():
            self.assertEqual(KINSHIPS[palace], {
                other: relatives[(i - stages.index(element)) % 5] for i, other in enumerate(stages)
            })
        for row in REFERENCE["hexagrams"]:
            bits, palace = row["bits"], row["palace"]
            base = HEXAGRAMS[bits]
            with self.subTest(hexagram=row["name"]):
                for field in ("name", "palace", "shi", "ying"):
                    self.assertEqual(base[field], row[field], field)
                inner, outer = trigram[bits[:3]], trigram[bits[3:]]
                corrections = CROSSCHECK["classical_amendments"].get(row["name"], {})
                for index, (line, bit, printed) in enumerate(zip(base["origin"], bits, base["classical_rows"], strict=True)):
                    table = inner if index < 3 else outer
                    gan, zhi, element = (table[key][index] for key in ("gan", "zhi", "wuxing"))
                    relative = KINSHIPS[palace][element]
                    self.assertEqual(line, gan + zhi + element + relative)
                    marker = "世" if index + 1 == row["shi"] else "应" if index + 1 == row["ying"] else ""
                    text = relative + zhi + element + SHAPES[int(bit)] + marker
                    self.assertEqual(text, corrections.get(str(index + 1), printed.translate(TRANSCRIBE)))

                home = pure[palace]
                present = {line[3:] for line in base["origin"]}
                hidden = {
                    str(i + 1): home["gan"][i] + home["zhi"][i] + home["wuxing"][i] + relative
                    for i, relative in enumerate(home["relatives"]) if relative not in present
                }
                self.assertEqual(base["hidden"], hidden)
                if row["name"] == palace:
                    self.assertEqual([line[3:] for line in base["origin"]], home["relatives"])
                pairs = {
                    "".join(sorted((lower[1], upper[1]), key=BRANCHES.index))
                    for lower, upper in zip(base["origin"][:3], base["origin"][3:], strict=True)
                }
                self.assertEqual(base["originType"] == "六合", pairs <= COMBINING)
                self.assertEqual(base["originType"] == "六冲", pairs <= CLASHING)

    def test_against_external_engine_all_4096(self):
        pairs = set()
        for values in product(range(6, 10), repeat=6):
            with self.subTest(values=values):
                result = chart_from_record(values)
                assert_reference_cast(self, result, tuple(value - 6 for value in values))
                pairs.add((result["benguaming"], result["bianguaming"]))
        self.assertEqual(len(pairs), 64 * 64)

    def test_sixty_days_from_civil_time_and_explicit_pillars(self):
        days = CROSSCHECK["calendar_by_day"]
        cycle = {STEMS[i % 10] + BRANCHES[i % 12]: i for i in range(60)}
        empty_by_xun = ["戌亥", "申酉", "午未", "辰巳", "寅卯", "子丑"]
        spirits = ["青龙", "朱雀", "勾陈", "腾蛇", "白虎", "玄武"]
        starts = dict(zip(STEMS, [0, 0, 1, 1, 2, 3, 4, 4, 5, 5], strict=True))
        self.assertEqual(days.keys(), cycle.keys())
        seen = set()
        for offset in range(60):
            timed = chart(DEFAULT_TIME + timedelta(days=offset), line_values=[7] * 6)
            day = timed["bazi"].split()[2]
            with self.subTest(day=day):
                void, names = days[day]
                expected = [name.replace("螣", "腾") for name in names]
                start = starts[day[0]]
                self.assertEqual(void, empty_by_xun[cycle[day] // 10])
                self.assertEqual(expected, spirits[start:] + spirits[:start])
                for result in (timed, chart_from_record([7] * 6, day=day)):
                    self.assertEqual(result["richen"], day[1])
                    self.assertEqual(result["kongwang"], void)
                    self.assertEqual([result[f"yao_{i}"]["liushen"] for i in range(1, 7)], expected)
                seen.add(day)
        self.assertEqual(seen, days.keys())
