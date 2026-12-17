"""Verify named casts and partial records through the public Python API."""

import unittest
from dataclasses import fields, replace
from datetime import datetime
from itertools import product
from unittest.mock import patch

from pydantic import TypeAdapter, ValidationError

from divicast.entities.ganzhi import Dizhi, SixtyJiazi
from divicast.entities.pillars import FourPillars
from divicast.sixline import (
    DivinatorySymbol,
    Hexagram,
    HexagramCast,
    MonthDay,
    NumberCast,
    SixLineRules,
    Source,
    plain_draw_divination,
    to_standard_format,
)
from tests.sixline_cases import DEFAULT_TIME, HEXAGRAMS, WITNESSES, expected_stars

MONTH_DAY = MonthDay("卯", "丙辰")


class TestSixLineMethods(unittest.TestCase):
    def test_rules_can_be_replaced_but_chart_must_be_rebuilt(self):
        source = MonthDay("子", "甲子")
        original = DivinatorySymbol.from_hexagram("乾", month_day=source)
        rules = replace(original.rules, earth_growth="fire")
        with self.assertRaisesRegex(TypeError, "factory"):
            DivinatorySymbol()
        with self.assertRaises(TypeError):
            replace(original, rules=rules)
        with self.assertRaises(TypeError):
            replace(original, lines=original.lines[::-1])
        adapter = TypeAdapter(DivinatorySymbol)
        self.assertIs(adapter.validate_python(original), original)
        raw = {f.name: getattr(original, f.name) for f in fields(original)}
        raw["rules"] = rules
        with self.assertRaises(TypeError):
            DivinatorySymbol(**raw)
        with self.assertRaises(ValidationError):
            adapter.validate_python(raw)
        rebuilt = DivinatorySymbol.from_line_values(original.line_values, month_day=source, rules=rules)
        for chart, stage in ((original, "帝旺"), (rebuilt, "胎")):
            pair = next(p for p in chart.relations.pairs if (p.first.position, p.second.position) == (1, 3))
            self.assertEqual(str(chart.line(3).origin.month.stage), stage)
            self.assertEqual(str(pair.relation.stage), stage)

    def test_factories_do_not_forward_derived_values_to_subclass_init(self):
        class CustomChart(DivinatorySymbol):
            def __init__(self):
                raise AssertionError("custom constructor must not double-initialize a chart")

        c = CustomChart.from_hexagram("乾", month_day=MONTH_DAY)
        self.assertIs(type(c), CustomChart)
        self.assertEqual(c.line_values, (7,) * 6)

    def test_all_pairs_and_moving_sets(self):
        # Build the expected six values from the transcribed base and target images.
        values = {"00": 8, "01": 6, "10": 9, "11": 7}
        for (a, first), (b, second) in product(HEXAGRAMS.items(), repeat=2):
            v = tuple(values[x + y] for x, y in zip(a, b, strict=True))
            moving = tuple(i for i, n in enumerate(v, 1) if n in {6, 9})
            pair = DivinatorySymbol.from_hexagrams(first["name"], second["name"], month_day=MONTH_DAY)
            known = DivinatorySymbol.from_hexagram(Hexagram[first["name"]], moving_lines=moving, month_day=MONTH_DAY)
            self.assertIsInstance(pair.casting, HexagramCast)
            self.assertEqual(pair.line_values, v)
            self.assertEqual(known.line_values, v)
            self.assertEqual(pair.moving_positions, moving)
            self.assertEqual(known.lines, pair.lines)
            self.assertEqual(pair.origin_hexagram, Hexagram[first["name"]])
            self.assertEqual(pair.variant_hexagram, Hexagram[second["name"]])
            self.assertEqual(pair.origin.palace.chinese_name, first["palace"])
            self.assertEqual(pair.variant.palace.chinese_name, second["palace"])
            self.assertEqual(pair.variant.relative_palace, pair.origin.palace)

    def test_classical_records_never_read_clock_or_supply_missing_pillars(self):
        with (
            patch("divicast.sixline.divinatory_symbol.datetime") as clock,
            patch(
                "divicast.sixline.divinatory_symbol.create_four_pillars",
                side_effect=AssertionError("fabricated pillars"),
            ),
        ):
            chart = DivinatorySymbol.from_hexagram("地雷复", month_day=MONTH_DAY)
            clock.now.assert_not_called()
        self.assertIsNone(chart.cast_at)
        self.assertIsNone(chart.bazi)
        self.assertIsNone(chart.solar_month)
        self.assertIsNone(chart.calendar)
        self.assertEqual(chart.month_branch, Dizhi.Mou)
        self.assertEqual(chart.day, SixtyJiazi.parse("丙辰"))
        self.assertTrue(chart.is_static)
        self.assertEqual(chart.origin.full_name, "地雷复")
        self.assertEqual(chart.line_values, (7, 8, 8, 8, 8, 8))
        self.assertEqual(chart.xun_start, SixtyJiazi.parse("甲寅"))
        self.assertEqual(chart.kongwang, (Dizhi.Zi, Dizhi.Chou))
        self.assertEqual(str(chart.line(1).liushen), "朱雀")
        self.assertEqual(
            {str(s.star): "".join(map(str, s.branches)) for s in chart.shensha}, expected_stars("丙辰", "卯")
        )
        self.assertIn("卯月 丙辰日", plain_draw_divination(chart))
        with self.assertRaisesRegex(ValueError, "full pillars"):
            to_standard_format(chart)
        for witness in WITNESSES["cases"]:
            if not witness.get("day") or not witness.get("month"):
                continue
            cast = DivinatorySymbol.from_hexagrams(
                witness["origin"], witness["variant"], month_day=MonthDay(witness["month"], witness["day"])
            )
            self.assertEqual(cast.line_values, tuple(witness["values"]))

    def test_original_inputs_and_roles_are_preserved(self):
        moved = [6, 1]
        a = DivinatorySymbol.from_hexagram("泽天夬", moving_lines=moved, now=DEFAULT_TIME)
        moved.clear()
        b = DivinatorySymbol.from_hexagrams("夬", "天风姤", now=DEFAULT_TIME)
        self.assertEqual(a.casting.moving_lines, (1, 6))
        self.assertIsNone(a.casting.variant)
        self.assertEqual(b.casting.variant, Hexagram["姤"])
        self.assertEqual(a.lines, b.lines)
        self.assertEqual(a.origin.full_name, "泽天夬")
        self.assertEqual([str(x.transformed.relative) for x in b.changes], ["兄弟", "兄弟"])
        self.assertIsNone(to_standard_format(a).casting)
        self.assertEqual(to_standard_format(a).line_values, [9, 7, 7, 7, 7, 6])
        self.assertEqual(a.subject.position, 5)
        self.assertEqual(a.object.position, 2)
        self.assertEqual([l.position for l in a.intervening_lines], [3, 4])
        self.assertEqual(
            len({DivinatorySymbol.from_hexagram(h, month_day=MONTH_DAY).origin.full_name for h in Hexagram}), 64
        )

    def test_numbers_with_zero_remainders_and_explicit_third_number(self):
        # Trigram labels are in 先天 order. 6/8 map to top line / 坤.
        names = "乾兑离震巽坎艮坤"
        for u, l in product(range(1, 25), repeat=2):
            a = DivinatorySymbol.from_numbers(u, l, month_day=MONTH_DAY)
            self.assertIsInstance(a.casting, NumberCast)
            self.assertEqual(str(a.origin.upper), names[(u - 1) % 8])
            self.assertEqual(str(a.origin.lower), names[(l - 1) % 8])
            self.assertEqual(a.moving_positions, ((u + l) % 6 or 6,))
        b = DivinatorySymbol.from_numbers(8, 16, moving_number=6, month_day=MONTH_DAY)
        self.assertEqual(b.origin.full_name, "坤为地")
        self.assertEqual(b.line_values, (8, 8, 8, 8, 8, 6))
        self.assertEqual(b.casting.moving_number, 6)
        c = DivinatorySymbol.from_numbers(1, 1, add_hour=True, now=datetime(2026, 6, 8, 23))
        self.assertEqual(c.moving_positions, (3,))
        self.assertEqual(c.casting.hour_branch, Dizhi.Zi)
        self.assertEqual(c.origin.full_name, "乾为天")
        self.assertEqual(c.casting.moving_total, 3)

    def test_invalid_and_contradictory_inputs(self):
        pillars = FourPillars(*(SixtyJiazi.parse("甲子") for _ in range(4)))
        for kw in ({"now": DEFAULT_TIME}, {"bazi": pillars}, {"calc_rules": {}}, {"month_day": ("寅", "甲子")}):
            with self.assertRaises((TypeError, ValueError)):
                DivinatorySymbol.from_hexagram("复", **({"month_day": MONTH_DAY} | kw))
        for value in ("未知", "天火复", 0, True, None, []):
            with self.assertRaises((TypeError, ValueError)):
                DivinatorySymbol.from_hexagram(value)
        for lines in ([0], [7], [True], [1, 1], ["2"], ["一"], "12", None):
            with self.assertRaises((TypeError, ValueError)):
                DivinatorySymbol.from_hexagram("乾", moving_lines=lines)
        for kw in ({"moving_number": 0}, {"moving_number": 2, "add_hour": True}, {"add_hour": 1}, {"add_hour": True}):
            with self.assertRaises((TypeError, ValueError)):
                DivinatorySymbol.from_numbers(1, 2, month_day=MONTH_DAY, **kw)
        for n in (-1, 0, True, 1.5, "2", None):
            with self.assertRaises(ValueError):
                DivinatorySymbol.from_numbers(n, 1)
        for m, day in (("错", "甲子"), ("午", "甲丑"), ("寅", None), (3, "甲子")):
            with self.assertRaises((ValueError, TypeError)):
                MonthDay(m, day)
        with self.assertRaises(TypeError):
            DivinatorySymbol.cast_random(line_values=[7] * 6)
        with self.assertRaises(ValueError):
            DivinatorySymbol.from_hexagram("乾", now=DEFAULT_TIME, calc_rules={}, rules=SixLineRules())

    def test_immutable_results_and_no_foreign_or_static_use(self):
        a = DivinatorySymbol.from_hexagram("乾", moving_lines=[1], month_day=MONTH_DAY)
        with self.assertRaises(AttributeError):
            a.lines[0].origin.line = a.lines[1].origin.line
        with self.assertRaises(AttributeError):
            a.lines = ()
        with self.assertRaises(TypeError):
            a.lines[1] = a.lines[2]
        with self.assertRaises(AttributeError):
            a.rules.earth_growth = "fire"
        for n in (False, 0, 7, 1.0):
            with self.assertRaises(ValueError):
                a.line(n)
        self.assertEqual(a.line(2).variant.source, Source.VARIANT)
        self.assertIsNone(a.line(2).transformed)
        other = DivinatorySymbol.from_hexagram("乾", month_day=MONTH_DAY)
        for invalid in (a.line(2).variant, other.line(2).origin):
            with self.assertRaises(ValueError):
                a.for_yongshen(invalid)

    def test_yarrow_has_three_draws_and_exact_weights(self):
        from collections import Counter

        from divicast.sixline import YarrowCast

        observed = Counter()
        for draws in product(range(4), range(2), range(2)):
            with patch("divicast.sixline.casting.random.randrange", side_effect=list(draws) * 6) as rng:
                cast = DivinatorySymbol.cast_yarrow(month_day=MONTH_DAY)
            self.assertEqual([c.args[0] for c in rng.call_args_list], [4, 2, 2] * 6)
            self.assertIsInstance(cast.casting, YarrowCast)
            self.assertEqual(len(cast.casting.removals), 6)
            for n, (a, b, c) in zip(cast.line_values, cast.casting.removals, strict=True):
                self.assertIn(a, (5, 9))
                self.assertIn(b, (4, 8))
                self.assertIn(c, (4, 8))
                self.assertEqual(n * 4 + a + b + c, 49)
            self.assertEqual(cast.lines, DivinatorySymbol.from_line_values(cast.line_values, month_day=MONTH_DAY).lines)
            observed[cast.line_values[0]] += 1
        self.assertEqual(observed, {6: 1, 7: 5, 8: 7, 9: 3})
        with patch("divicast.sixline.casting.random.randrange") as rng, self.assertRaises(ValueError):
            DivinatorySymbol.cast_yarrow(now=DEFAULT_TIME, month_day=MONTH_DAY)
        rng.assert_not_called()

    def test_gregorian_number_method_is_explicit_and_keeps_seconds_for_calendar(self):
        from divicast.sixline import TimeContext

        t = datetime(2026, 2, 4, 4, 2, 7)
        before = DivinatorySymbol.from_gregorian_time(t)
        after = DivinatorySymbol.from_gregorian_time(t.replace(second=8))
        # 2026 + 2 + 4 + 4 = 2036 -> 震；2038 -> 坎、四爻动。
        self.assertEqual(before.casting.upper_number, 2036)
        self.assertEqual(before.casting.lower_number, 2038)
        self.assertEqual(before.origin.full_name, "雷水解")
        self.assertEqual(before.moving_positions, (4,))
        self.assertEqual(before.line_values, after.line_values)
        self.assertNotEqual(before.month_branch, after.month_branch)
        civil = TimeContext.from_local_time(
            t, timezone="Asia/Shanghai", longitude=87.62, day_hour_basis="apparent_solar"
        )
        self.assertEqual(DivinatorySymbol.from_gregorian_time(civil).line_values, before.line_values)
        self.assertNotEqual(before.line_values, DivinatorySymbol.from_meihua_time(t).line_values)
