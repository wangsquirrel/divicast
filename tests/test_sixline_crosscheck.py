"""Full hexagram cross-check against fixed classical and third-party data."""

import json
import unittest
from itertools import product
from pathlib import Path

from tests.test_sixline_witnesses import chart_from_record

DATA = json.loads((Path(__file__).parent / "fixtures" / "sixline_crosscheck.json").read_text(encoding="utf-8"))
HEXAGRAMS = DATA["charts"]
SHAPES = ("⚋", "⚊")
KINSHIPS = DATA["relative_by_palace_and_element"]
TYPES = {"六合卦", "六冲卦", "游魂卦", "归魂卦"}
TRANSCRIBE = str.maketrans("孫財應", "孙财应")
# The tuple is indexed by actual coin line value minus six.
ORIGIN = (0, 1, 0, 1)
VARIANT = (1, 1, 0, 0)


def packed(line):
    return line["gan"] + line["zhi"] + line["wuxing"] + line["relative"]


class TestSixlineCrosscheck(unittest.TestCase):
    def test_literal_classical_rows_all_64(self):
        self.assertEqual(len(HEXAGRAMS), 64)
        match_count = 0
        for bits, expected in HEXAGRAMS.items():
            corrections = DATA["classical_amendments"].get(expected["name"], {})
            actual = chart_from_record([7 if bit == "1" else 8 for bit in bits])
            self.assertEqual(actual["guagong"], expected["palace"])
            self.assertEqual(actual["benguaming"], expected["name"])
            for i, classical in enumerate(expected["classical_rows"], 1):
                with self.subTest(name=expected["classical_name"], line=i):
                    line = actual[f"yao_{i}"]["origin"]
                    marker = "世" if line["is_subject"] else "应" if line["is_object"] else ""
                    text = line["relative"] + line["zhi"] + line["wuxing"] + line["line"] + marker
                    self.assertEqual(text, corrections.get(str(i), classical.translate(TRANSCRIBE)))
                    match_count += 1
        self.assertEqual(match_count, 384)

    def test_against_external_engine_all_4096(self):
        pairs = set()
        for values in product(range(6, 10), repeat=6):
            original_bits = "".join(str(ORIGIN[v - 6]) for v in values)
            variant_bits = "".join(str(VARIANT[v - 6]) for v in values)
            pairs.add((original_bits, variant_bits))
            base, variant = HEXAGRAMS[original_bits], HEXAGRAMS[variant_bits]
            palace = base["palace"]
            with self.subTest(values=values, original=base["name"], variant=variant["name"]):
                actual = chart_from_record(values)
                self.assertEqual(
                    (actual["benguaming"], actual["bianguaming"], actual["guagong"]),
                    (base["name"], variant["name"], palace),
                )
                for field, expected in (("bengua_type", base), ("biangua_type", variant)):
                    kind = expected["originType"]
                    self.assertEqual(set(actual[field]) & TYPES, {kind + "卦"} if kind else set())
                for i, (base_line, variant_line) in enumerate(zip(base["origin"], variant["origin"], strict=True), 1):
                    row = actual[f"yao_{i}"]
                    self.assertEqual(packed(row["origin"]), base_line, (i, "origin"))
                    self.assertEqual(
                        packed(row["variant"]),
                        variant_line[:3] + KINSHIPS[palace][variant_line[2]],
                        (i, "variant"),
                    )
                    self.assertEqual(row["origin"]["line"], SHAPES[int(original_bits[i - 1])])
                    self.assertEqual(row["variant"]["line"], SHAPES[int(variant_bits[i - 1])])
                    self.assertIs(row["origin"]["is_changed"], original_bits[i - 1] != variant_bits[i - 1])
                    self.assertIs(row["origin"]["is_subject"], i == base["shi"])
                    self.assertIs(row["origin"]["is_object"], i == base["ying"])
                    hidden = row["origin"].get("fushen")
                    self.assertEqual(packed(hidden) if hidden else None, base["hidden"].get(str(i)))
        self.assertEqual(len(pairs), 64 * 64)

    def test_external_day_tables_all_60(self):
        self.assertEqual(len(DATA["calendar_by_day"]), 60)
        for day, (void, spirits) in DATA["calendar_by_day"].items():
            with self.subTest(day=day):
                chart = chart_from_record([7] * 6, day=day)
                self.assertEqual(chart["richen"], day[1])
                self.assertEqual(chart["kongwang"], void)
                self.assertEqual([chart[f"yao_{i}"]["liushen"] for i in range(1, 7)],
                                 [name.replace("螣", "腾") for name in spirits])
