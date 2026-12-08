from __future__ import annotations

import io
import os
import time
import unittest
import warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

from pydantic import ValidationError
from tyme4py.lunar import LunarHour

from divicast.sixline import DivinatorySymbol, plain_draw_divination, rich_draw_divination, to_standard_format
from divicast.sixline.divinatory_symbol import create_line_position
from divicast.sixline.output import cnt_to_str
from divicast.time_utils import create_four_pillars

from tests.sixline_cases import DEFAULT_TIME, chart, legacy_fields


class TestSixlineContract(unittest.TestCase):
    def test_named_factories_match_deprecated_create(self):
        dt = datetime(2026, 9, 16, 23)
        rules = {"zi_hour": "lunar_sect2_day_same"}
        for factory, kwargs in [
            (DivinatorySymbol.cast_random, {}),
            (DivinatorySymbol.from_line_values, {"line_values": [8, 7, 7, 7, 7, 7]}),
            (DivinatorySymbol.from_coin_counts, {"coin_counts": [1, 2, 2, 2, 2, 2], "coin_side": "text"}),
        ]:
            with self.subTest(factory=factory.__name__), warnings.catch_warnings():
                warnings.simplefilter("error", DeprecationWarning)
                with patch("divicast.sixline.casting.random.randrange", side_effect=[3, 1, 1, 1, 1, 1] * 2):
                    current = factory(now=dt, calc_rules=rules, **kwargs)
                    with self.assertWarnsRegex(DeprecationWarning, "cast_random.*from_line_values.*from_coin_counts"):
                        legacy = DivinatorySymbol.create(now=dt, calc_rules=rules, **kwargs)
                self.assertEqual(to_standard_format(current), to_standard_format(legacy))

    def test_meihua_time_honors_an_inherited_create_override(self):
        class LegacyChart(DivinatorySymbol):
            @classmethod
            def create(cls, **options):
                chart = super().create(**options)
                chart.factory_options = options
                return chart

        class ChildChart(LegacyChart):
            pass

        rules = {"zi_hour": "lunar_sect2_day_same"}
        with self.assertWarns(DeprecationWarning):  # The override explicitly calls super().create().
            chart = ChildChart.from_meihua_time(DEFAULT_TIME, calc_rules=rules)
        self.assertIs(type(chart), ChildChart)
        self.assertEqual(
            chart.factory_options, {"now": DEFAULT_TIME, "line_values": chart.line_values, "calc_rules": rules},
        )
        self.assertEqual(chart.casting.input_format, "meihua_time")

    def test_manual_factories_require_valid_records(self):
        with patch("divicast.sixline.casting.random.randrange") as random_draw:
            for values in (None, [], [6] * 5, [10] * 6, [7.0] * 6):
                with self.subTest(line_values=values), self.assertRaises(ValueError):
                    DivinatorySymbol.from_line_values(values)
            for counts, side in (
                (None, "text"), (None, None), ([], "back"), ([4] * 6, "text"), ([1.0] * 6, "back"), ([1] * 6, "heads"),
            ):
                with self.subTest(coin_counts=counts, coin_side=side), self.assertRaises(ValueError):
                    DivinatorySymbol.from_coin_counts(counts, coin_side=side)
            with self.assertRaises(TypeError):
                DivinatorySymbol.from_coin_counts([1] * 6)
            random_draw.assert_not_called()

    def test_coin_sides_match_standard_values_and_legacy(self):
        for text_count, value, name, variant in [
            (0, 9, "乾", "坤"),
            (1, 8, "坤", "坤"),
            (2, 7, "乾", "乾"),
            (3, 6, "坤", "乾"),
        ]:
            with self.subTest(text_count=text_count):
                text = chart(
                    factory=DivinatorySymbol.from_coin_counts, coin_counts=[text_count] * 6, coin_side="text"
                )
                back = chart(
                    factory=DivinatorySymbol.from_coin_counts, coin_counts=[3 - text_count] * 6, coin_side="back"
                )
                standard = chart(line_values=[value] * 6)
                with self.assertWarns(DeprecationWarning):
                    legacy = chart(factory=DivinatorySymbol.create, cnts=[value - 6] * 6)
                self.assertEqual(legacy_fields(text), legacy_fields(back))
                self.assertEqual(legacy_fields(text), legacy_fields(standard))
                self.assertEqual(legacy_fields(text), legacy_fields(legacy))
                self.assertEqual((text["benguaming"], text["bianguaming"]), (name, variant))
                self.assertEqual(text["line_values"], [value] * 6)
                self.assertEqual(
                    text["casting"], {"input_format": "coin_counts", "values": [text_count] * 6, "coin_side": "text"}
                )

    def test_legacy_mixed_chart_and_variant_original_palace(self):
        with self.assertWarns(DeprecationWarning):
            legacy = chart(factory=DivinatorySymbol.create, cnts=[0, 1, 2, 3, 0, 1])
        self.assertEqual(legacy_fields(legacy), legacy_fields(chart(line_values=[6, 7, 8, 9, 6, 7])))
        self.assertEqual((legacy["benguaming"], legacy["bianguaming"], legacy["guagong"]), ("未济", "中孚", "离"))
        self.assertEqual(legacy["yaogua"], [0, 1, 2, 3, 0, 1])
        self.assertEqual(legacy["casting"], {"input_format": "legacy_yaogua", "values": [0, 1, 2, 3, 0, 1]})
        self.assertEqual(
            legacy["yao_3"]["origin"]["fushen"], {"relative": "官鬼", "gan": "己", "zhi": "亥", "wuxing": "水"}
        )
        self.assertEqual(
            legacy["yao_1"]["variant"], {"relative": "兄弟", "gan": "丁", "zhi": "巳", "wuxing": "火", "line": "⚊"}
        )
        self.assertFalse(legacy["yao_2"]["origin"]["is_changed"])
        self.assertEqual(legacy["yao_2"]["origin"]["zhi"], "辰")
        self.assertEqual(legacy["yao_2"]["variant"]["zhi"], "卯")

    def test_random_three_coin_weights_and_replay(self):
        observed = Counter()
        with patch("divicast.sixline.casting.random.randrange", side_effect=list(range(8)) * 6) as random_draw:
            for _ in range(8):
                result = chart(factory=DivinatorySymbol.cast_random)
                self.assertEqual(result["casting"], {"input_format": "random_three_coins"})
                observed.update(result["line_values"])
                self.assertEqual(legacy_fields(chart(line_values=result["line_values"])), legacy_fields(result))
            self.assertEqual(random_draw.call_count, 48)
        self.assertEqual(observed, {6: 6, 7: 18, 8: 18, 9: 6})

    def test_invalid_inputs_fail_before_randomization(self):
        cases = [
            {"cnts": []},
            {"cnts": [1] * 5},
            {"cnts": [1] * 7},
            {"cnts": [4] * 6},
            {"cnts": [True] * 6},
            {"cnts": [1.0] * 6},
            {"cnts": "111111"},
            {"cnts": 1},
            {"line_values": [6] * 5},
            {"line_values": [10] * 6},
            {"line_values": [7.0] * 6},
            {"coin_counts": [True] * 6, "coin_side": "text"},
            {"coin_counts": [4] * 6, "coin_side": "text"},
            {"coin_counts": [0] * 6},
            {"coin_counts": [0] * 6, "coin_side": "heads"},
            {"coin_side": "text"},
            {"line_values": [7] * 6, "cnts": [1] * 6},
            {"line_values": [7] * 6, "coin_counts": [2] * 6, "coin_side": "text"},
        ]
        with patch("divicast.sixline.casting.random.randrange") as random_draw:
            for kwargs in cases:
                with self.subTest(kwargs=kwargs), self.assertWarns(DeprecationWarning), self.assertRaises(ValueError):
                    DivinatorySymbol.create(now=DEFAULT_TIME, **kwargs)
            random_draw.assert_not_called()
        for value in (-1, 4, True, 1.0, "1", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                create_line_position(value)

    def test_input_records_are_snapshots(self):
        for keyword, values, extra in [
            ("cnts", [1] * 6, {}),
            ("line_values", [7] * 6, {}),
            ("coin_counts", [2] * 6, {"coin_side": "text"}),
        ]:
            with self.subTest(keyword=keyword):
                with self.assertWarns(DeprecationWarning):
                    ds = DivinatorySymbol.create(now=DEFAULT_TIME, **{keyword: values}, **extra)
                before = to_standard_format(ds).model_dump(mode="json")
                values[0] = 0
                self.assertEqual(to_standard_format(ds).model_dump(mode="json"), before)
                self.assertIsInstance(ds.casting.values, tuple)
                with self.assertRaises(ValidationError):
                    ds.casting.values = (0,) * 6

    def test_rendering_preserves_input_meaning(self):
        with self.assertWarns(DeprecationWarning):
            legacy = DivinatorySymbol.create([0] * 6, DEFAULT_TIME)
        plain = plain_draw_divination(legacy)
        self.assertIn("旧版编码", plain)
        self.assertIn("老阴", plain)
        self.assertNotIn("(背)", plain)
        self.assertNotIn("(字)", plain)
        self.assertIn("老阴", cnt_to_str(0))
        for side, label in (("text", "字面"), ("back", "背面")):
            ds = DivinatorySymbol.from_coin_counts([3] * 6, coin_side=side, now=DEFAULT_TIME)
            plain = plain_draw_divination(ds)
            self.assertIn(label + "枚数: 3 3 3 3 3 3", plain)
            self.assertIn("6(老阴)" if side == "text" else "9(老阳)", plain)
            stream = io.StringIO()
            with redirect_stdout(stream):
                rich_draw_divination(ds)
            self.assertIn(label + "枚数", stream.getvalue())

        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            meihua = DivinatorySymbol.from_meihua_time(DEFAULT_TIME)
        self.assertIn("梅花年月日时", plain_draw_divination(meihua))
        stream = io.StringIO()
        with redirect_stdout(stream):
            rich_draw_divination(meihua)
        self.assertIn("梅花年月日时", stream.getvalue())

    @unittest.skipUnless(hasattr(time, "tzset"), "requires a selectable host time zone")
    def test_default_clock_uses_beijing_time_in_both_host_zones(self):
        instant = datetime(2026, 6, 8, 15, 30, tzinfo=timezone.utc).timestamp()

        class FrozenClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(instant, tz)

        self.addCleanup(time.tzset)
        with patch.dict(os.environ), patch("divicast.sixline.divinatory_symbol.datetime", FrozenClock):
            for zone in ("UTC", "Asia/Shanghai"):
                with self.subTest(zone=zone):
                    os.environ["TZ"] = zone
                    time.tzset()
                    result = to_standard_format(DivinatorySymbol.from_line_values([7] * 6))
                    self.assertEqual(result.time, "2026-06-08 23:30:00")
                    self.assertEqual(result.bazi, "丙午 甲午 甲寅 甲子")
                    self.assertEqual(result.kongwang, "子丑")
                    self.assertEqual(result.calendar.time_basis, "system_clock_utc8")
                    self.assertEqual(result.calendar.pillar_source, "time")

    def test_lichun_minute_and_second_boundaries(self):
        for minute, second, year, month in [
            (0, 0, "乙巳", "己丑"),
            (2, 7, "乙巳", "己丑"),
            (2, 8, "丙午", "庚寅"),
            (30, 0, "丙午", "庚寅"),
        ]:
            with self.subTest(minute=minute, second=second):
                result = chart(datetime(2026, 2, 4, 4, minute, second), line_values=[7] * 6)
                self.assertEqual(result["bazi"].split()[:2], [year, month])
                self.assertEqual(result["yuejian"], month[1])
                self.assertEqual(result["time"], f"2026-02-04 04:{minute:02}:{second:02}")

    def test_late_zi_day_void_and_spirits(self):
        for day, hour, minute, second, pillar, empty, spirit in [
            (16, 22, 59, 59, "癸巳", "午未", "玄武"),
            (16, 23, 0, 0, "甲午", "辰巳", "青龙"),
            (17, 0, 0, 0, "甲午", "辰巳", "青龙"),
        ]:
            with self.subTest(day=day, hour=hour):
                dt = datetime(2026, 9, day, hour, minute, second)
                result = chart(dt, line_values=[7] * 6)
                self.assertEqual(result["bazi"].split()[2], pillar)
                self.assertEqual(result["kongwang"], empty)
                self.assertEqual(result["yao_1"]["liushen"], spirit)
                self.assertEqual(result["time"], dt.isoformat(sep=" "))
                self.assertEqual(result["calendar"]["day_boundary"], "23:00")
                self.assertEqual(result["calendar"]["pillar_source"], "time")

    def test_rules_are_explicit_and_do_not_touch_global_provider(self):
        dt = datetime(2026, 9, 16, 23)
        poison = unittest.mock.Mock()
        poison.get_eight_char.side_effect = AssertionError("global provider must not be consulted")
        rules = ["default_next_day", "lunar_sect2_day_same"] * 10

        def calculate(rule):
            return chart(dt, line_values=[7] * 6, calc_rules={"zi_hour": rule})

        with patch.object(LunarHour, "provider", poison):
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(calculate, rules))
            self.assertEqual(str(create_four_pillars(dt).day), "甲午")
            self.assertIs(LunarHour.provider, poison)
        for rule, result in zip(rules, results, strict=True):
            next_day = rule == "default_next_day"
            self.assertEqual(result["bazi"].split()[2], "甲午" if next_day else "癸巳")
            self.assertEqual(result["kongwang"], "辰巳" if next_day else "午未")
            self.assertEqual(result["yao_1"]["liushen"], "青龙" if next_day else "玄武")
            self.assertEqual(result["calendar"]["day_boundary"], "23:00" if next_day else "00:00")
            self.assertEqual(result["calendar"]["zi_hour"], rule)
        poison.get_eight_char.assert_not_called()

    def test_bad_calendar_rules_and_aware_time_fail(self):
        for factory in (DivinatorySymbol.cast_random, DivinatorySymbol.from_meihua_time):
            for rules in ({"zi_hour": "invalid"}, {"timezone": "UTC"}, []):
                with self.subTest(factory=factory.__name__, rules=rules), self.assertRaises(ValueError):
                    factory(now=DEFAULT_TIME, calc_rules=rules)
            for dt in (datetime(2026, 9, 16, tzinfo=timezone.utc), "2026-09-16"):
                with self.subTest(factory=factory.__name__, dt=dt), self.assertRaises(ValueError):
                    factory(now=dt)

    def test_provided_pillars_have_honest_provenance(self):
        bazi = create_four_pillars(datetime(2026, 9, 16, 23), calc_rules={"zi_hour": "lunar_sect2_day_same"})
        with patch(
            "divicast.sixline.divinatory_symbol.create_four_pillars", side_effect=AssertionError("do not recalculate")
        ):
            # 姤 needs a hidden line, so this also checks the subsidiary palace chart.
            result = chart(line_values=[8, 7, 7, 7, 7, 7], bazi=bazi)
            implicit = to_standard_format(DivinatorySymbol.from_line_values([8, 7, 7, 7, 7, 7], bazi=bazi))
        self.assertEqual(result["bazi"], str(bazi))
        self.assertEqual(result["calendar"], {"time_basis": "caller_normalized_naive", "pillar_source": "provided"})
        self.assertEqual(implicit.bazi, str(bazi))
        self.assertEqual(implicit.model_dump(exclude_none=True)["calendar"],
                         {"time_basis": "system_clock_utc8", "pillar_source": "provided"})
        with self.assertRaises(ValueError):
            chart(line_values=[7] * 6, bazi=bazi, calc_rules={"zi_hour": "default_next_day"})
