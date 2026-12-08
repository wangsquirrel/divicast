"""Shared independent witnesses and casting inputs for the six-line tests."""

import csv
import json
from datetime import datetime
from pathlib import Path

from divicast.entities.ganzhi import SixtyJiazi
from divicast.entities.pillars import FourPillars
from divicast.sixline import DivinatorySymbol, to_standard_format

FIXTURES = Path(__file__).parent / "fixtures"
DEFAULT_TIME = datetime(2024, 1, 1, 12)
STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
CROSSCHECK = json.loads((FIXTURES / "sixline_crosscheck.json").read_text(encoding="utf-8"))
COIN_TIME_CASES = json.loads((FIXTURES / "sixline_coin_time.json").read_text(encoding="utf-8"))["cases"]
WITNESSES = json.loads((FIXTURES / "sixline_witnesses.json").read_text(encoding="utf-8"))
HEXAGRAMS = CROSSCHECK["charts"]
KINSHIPS = CROSSCHECK["relative_by_palace_and_element"]
HEXAGRAM_TYPES = {"六合卦", "六冲卦", "游魂卦", "归魂卦"}
with (FIXTURES / "sixline_meihua_time.csv").open(encoding="utf-8", newline="") as source:
    MEIHUA_CASES = tuple(csv.DictReader(source))
MEIHUA_YEAR_TURN = ("2020-01-24T23:59:59", "2020-01-25T00:00:00")
with (FIXTURES / "sixline_jie_de421_audit.csv").open(encoding="utf-8", newline="") as source:
    TYME_JIE_2026 = {
        row["term"]: datetime.fromisoformat(row["tyme_utc08"]).replace(tzinfo=None)
        for row in csv.DictReader(source)
    }


def _star_table(basis):
    table = WITNESSES["shensha"][basis]
    return {
        symbol: dict(zip(table["stars"], cells, strict=True))
        for group, cells in table["rows"].items() for symbol in group
    }


STEM_STARS = _star_table("day_stem")
DAY_BRANCH_STARS = _star_table("day_branch")
MONTH_STARS = _star_table("month_branch")


def expected_stars(day, month):
    return STEM_STARS[day[0]] | DAY_BRANCH_STARS[day[1]] | MONTH_STARS[month]


def chart(now=DEFAULT_TIME, *, factory=DivinatorySymbol.from_line_values, **inputs):
    return to_standard_format(factory(now=now, **inputs)).model_dump(mode="json", exclude_none=True)


def legacy_fields(record):
    return {key: value for key, value in record.items() if key not in ("line_values", "casting", "calendar")}


def chart_from_record(values, *, month="寅", day="甲子"):
    # The source gives the month branch and day pillar. The other fields are placeholders.
    month_pillar = "甲乙"[BRANCHES.index(month) % 2] + month
    bazi = FourPillars(*(SixtyJiazi.parse(x) for x in ("甲子", month_pillar, day, "甲子")))
    return chart(datetime(2000, 1, 1, 12), line_values=values, bazi=bazi)


def reference_cast(codes):
    """Look up the two hexagrams for six codes (standard line values minus six)."""
    # Codes in order are moving yin, static yang, static yin, moving yang.
    origin = "".join("0101"[code] for code in codes)
    variant = "".join("1100"[code] for code in codes)
    return origin, variant, HEXAGRAMS[origin], HEXAGRAMS[variant]


def packed_line(line):
    return line["gan"] + line["zhi"] + line["wuxing"] + line["relative"]


def assert_reference_cast(testcase, result, codes):
    original_bits, variant_bits, base, variant = reference_cast(codes)
    palace = base["palace"]
    testcase.assertEqual(
        (result["benguaming"], result["bianguaming"], result["guagong"]),
        (base["name"], variant["name"], palace),
    )
    for field, expected in (("bengua_type", base), ("biangua_type", variant)):
        kind = expected["originType"]
        testcase.assertEqual(set(result[field]) & HEXAGRAM_TYPES, {kind + "卦"} if kind else set())
    for i, (base_line, variant_line) in enumerate(zip(base["origin"], variant["origin"], strict=True), 1):
        row = result[f"yao_{i}"]
        testcase.assertEqual(packed_line(row["origin"]), base_line, (i, "origin"))
        testcase.assertEqual(
            packed_line(row["variant"]),
            variant_line[:3] + KINSHIPS[palace][variant_line[2]],
            (i, "variant"),
        )
        testcase.assertEqual(row["origin"]["line"], ("⚋", "⚊")[int(original_bits[i - 1])])
        testcase.assertEqual(row["variant"]["line"], ("⚋", "⚊")[int(variant_bits[i - 1])])
        testcase.assertIs(row["origin"]["is_changed"], original_bits[i - 1] != variant_bits[i - 1])
        testcase.assertIs(row["origin"]["is_subject"], i == base["shi"])
        testcase.assertIs(row["origin"]["is_object"], i == base["ying"])
        hidden = row["origin"].get("fushen")
        testcase.assertEqual(packed_line(hidden) if hidden else None, base["hidden"].get(str(i)))
