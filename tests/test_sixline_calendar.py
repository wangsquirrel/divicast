"""The clock determining the jie and the clock determining the day/hour need not agree."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields, replace
from datetime import UTC, datetime, timedelta
from itertools import product

from pydantic import TypeAdapter, ValidationError

from divicast.birth_chart import BirthChart, BirthChartRules, Gender
from divicast.entities.daemon import Daemon
from divicast.sixline import (
    DayHourBasis,
    DayRollover,
    DivinatorySymbol,
    EarthGrowthMethod,
    SixLineRules,
    TianyiMethod,
    TimeContext,
    YangrenMethod,
    to_standard_format,
)
from divicast.time_utils import create_four_pillars

# Pinned Tyme 1.5.1 transition seconds. Its civil date lookup trails these instants until midnight.
DELAYED_JIE = (
    ("1817-10-08 23:54:36", "寒露", "己酉", "庚戌"),
    ("1824-08-07 23:58:33", "立秋", "辛未", "壬申"),
    ("1829-11-07 23:35:29", "立冬", "甲戌", "乙亥"),
    ("1836-09-07 23:51:39", "白露", "丙申", "丁酉"),
    ("1844-06-05 23:49:26", "芒种", "己巳", "庚午"),
    ("1850-10-08 23:38:12", "寒露", "乙酉", "丙戌"),
    ("1851-12-07 23:43:45", "大雪", "己亥", "庚子"),
    ("1862-11-07 23:23:28", "立冬", "庚戌", "辛亥"),
    ("1867-07-07 23:50:35", "小暑", "丙午", "丁未"),
    ("1879-01-05 23:50:57", "小寒", "甲子", "乙丑"),
    ("1883-10-08 23:18:10", "寒露", "辛酉", "壬戌"),
    ("1884-12-06 23:50:11", "大雪", "乙亥", "丙子"),
    ("1886-08-07 23:44:02", "立秋", "乙未", "丙申"),
    ("1895-11-07 23:36:24", "立冬", "丙戌", "丁亥"),
    ("1898-09-07 23:39:25", "白露", "庚申", "辛酉"),
)
SECOND = timedelta(seconds=1)


class TestSixLineCalendar(unittest.TestCase):
    def test_context_cannot_mix_an_instant_with_an_old_pillar_clock(self):
        start = TimeContext.from_local_time(datetime(2026, 6, 8, 22, 59), timezone="Asia/Shanghai")
        later = start.instant_utc + timedelta(minutes=2)
        with self.assertRaises(TypeError):
            replace(start, instant_utc=later)
        with self.assertRaises(TypeError):
            replace(start, pillar_clock=datetime(2026, 6, 8, 23, 1))
        with self.assertRaisesRegex(TypeError, "from_local_time"):
            TimeContext()

        adapter = TypeAdapter(TimeContext)
        self.assertIs(adapter.validate_python(start), start)
        raw = {f.name: getattr(start, f.name) for f in fields(start)}
        for instant in (later, later.replace(tzinfo=None)):
            with self.subTest(instant=instant):
                raw["instant_utc"] = instant
                with self.assertRaises(TypeError):
                    TimeContext(**raw)
                with self.assertRaises(ValidationError):
                    adapter.validate_python(raw)

        end = TimeContext.from_local_time(later, timezone=start.timezone)
        for ctx, day_hour, moving in ((start, "癸丑 癸亥", 2), (end, "甲寅 甲子", 3)):
            chart = DivinatorySymbol.from_numbers(1, 1, now=ctx, add_hour=True)
            self.assertEqual(chart.cast_at.replace(tzinfo=None), ctx.pillar_clock)
            self.assertEqual(f"{chart.day} {chart.bazi.hour}", day_hour)
            self.assertEqual(chart.moving_positions, (moving,))

    def test_historical_month_rollover_retains_the_selected_day_and_hour(self):
        for (stamp, name, previous, new), rollover in product(DELAYED_JIE, DayRollover):
            at = datetime.fromisoformat(stamp)
            midnight = (at + timedelta(days=1)).replace(hour=0, minute=0, second=0)
            rules = SixLineRules(day_rollover=rollover)
            before = DivinatorySymbol.from_hexagram("乾", now=at - SECOND, rules=rules)
            self.assertEqual(str(before.bazi.month), previous)
            self.assertEqual(before.solar_month.end.at, at)
            for clock in (at, midnight - SECOND, midnight):
                with self.subTest(stamp=stamp, clock=clock, rollover=rollover):
                    c = DivinatorySymbol.from_hexagram("乾", now=clock, rules=rules)
                    self.assertEqual(str(c.bazi.month), new)
                    self.assertEqual(c.solar_month.start.at, at)
                    self.assertEqual(c.solar_month.current_term.name, name)
                    self.assertEqual(c.daemons[Daemon.Tianyi], [c.month_branch.next(-1)])
                    if clock != midnight:
                        self.assertEqual(c.day, before.day)
                        self.assertEqual(c.bazi.hour, before.bazi.hour)
                        self.assertEqual(c.kongwang, before.kongwang)
                        self.assertEqual(c.six_denties, before.six_denties)
        old = DivinatorySymbol.from_hexagram("复", now=datetime(1886, 8, 7, 23, 57))
        self.assertEqual(str(old.daemons[Daemon.Tianxi][0]), "辰")
        self.assertEqual(str(old.daemons[Daemon.Tianyi][0]), "未")
        self.assertEqual(str(create_four_pillars(datetime(1898, 9, 7, 23, 45))), "戊戌 辛酉 甲戌 甲子")
        supplied = DivinatorySymbol.from_hexagram("复", now=datetime(2026, 1, 1), bazi=old.bazi)
        self.assertIs(supplied.bazi, old.bazi)
        self.assertIsNone(supplied.solar_month)

    def test_meihua_month_and_day_keep_their_own_calendar(self):
        a = DivinatorySymbol.from_meihua_time(datetime(2025, 7, 25, 23), rules=SixLineRules(day_rollover="00:00"))
        b = DivinatorySymbol.from_meihua_time(datetime(2025, 7, 25, 23))
        self.assertEqual(a.meihua, b.meihua)
        self.assertNotEqual(a.day, b.day)
        self.assertTrue(a.meihua.leap_month)
        self.assertEqual((a.meihua.lunar_month, a.meihua.lunar_day), (6, 1))
        self.assertEqual((a.meihua.upper_number, a.meihua.lower_number, a.meihua.moving_position), (13, 14, 2))
        self.assertEqual(a.line_values, b.line_values)
        self.assertEqual(a.moving_positions, (2,))
        # HKO warns this particular new moon is near midnight. Keep Tyme's date, no hard-coded exception.
        for t, month, day, origin, variant in (
            ("2057-09-28", 8, 30, "谦", "蹇"),
            ("2057-09-29", 9, 1, "丰", "小过"),
            ("2057-10-27", 9, 29, "谦", "蹇"),
            ("2057-10-28", 10, 1, "益", "中孚"),
        ):
            c = DivinatorySymbol.from_meihua_time(datetime.fromisoformat(t + "T12:00"))
            self.assertEqual((c.meihua.lunar_month, c.meihua.lunar_day), (month, day))
            self.assertEqual((str(c.origin_hexagram), str(c.variant_hexagram)), (origin, variant))

    def test_local_and_apparent_solar_clocks_do_not_shift_jie(self):
        t = datetime(2026, 2, 4, 4, 5)
        for basis, hour in ((DayHourBasis.CIVIL, "丙寅"), (DayHourBasis.APPARENT_SOLAR, "乙丑")):
            context = TimeContext.from_local_time(t, timezone="Asia/Shanghai", day_hour_basis=basis, longitude=87.62)
            c = DivinatorySymbol.from_hexagram("复", now=context)
            self.assertEqual(str(c.bazi), f"丙午 庚寅 己酉 {hour}")
            self.assertEqual(c.solar_month.start.at.isoformat(), "2026-02-04T04:02:08+08:00")
            self.assertEqual(c.cast_at, context.civil_datetime)
            self.assertIs(c.time_context, context)
            self.assertIsNone(to_standard_format(c).calendar)
            self.assertEqual(
                DivinatorySymbol.from_meihua_time(context).meihua, DivinatorySymbol.from_meihua_time(t).meihua
            )
        for instant in (datetime(2026, 2, 3, 20, 2, 7, tzinfo=UTC), datetime(2026, 2, 3, 20, 2, 8, tzinfo=UTC)):
            zone = "America/New_York"
            context = TimeContext.from_local_time(instant, timezone=zone)
            c = DivinatorySymbol.from_line_values([7] * 6, now=context)
            other = BirthChart.from_local_time(
                instant, Gender.Male, timezone=zone, rules=BirthChartRules(day_rollover="23:00")
            )
            self.assertEqual(c.bazi, other.pillars)
            self.assertEqual(c.cast_at.day, 3)
            self.assertEqual(str(c.month_branch), "丑" if instant.second == 7 else "寅")

    def test_dst_requires_an_unambiguous_instant(self):
        zone = "America/New_York"
        repeated = datetime(2024, 11, 3, 1, 30)
        for bad in (repeated, datetime(2024, 3, 10, 2, 30)):
            with self.assertRaises(ValueError):
                TimeContext.from_local_time(bad, timezone=zone)
        a, b = (TimeContext.from_local_time(repeated, timezone=zone, fold=f) for f in (0, 1))
        self.assertEqual(b.instant_utc - a.instant_utc, timedelta(hours=1))
        with self.assertRaises(ValueError):
            TimeContext.from_local_time(repeated, timezone=zone, fold=0, day_hour_basis="apparent_solar")
        with self.assertRaises(ValueError):
            DivinatorySymbol.from_hexagram("坤", now=a, bazi=create_four_pillars(repeated))

    def test_rules_are_typed_local_and_do_not_affect_cast(self):
        rules = SixLineRules()
        self.assertIs(rules.day_rollover, DayRollover.ZI_HOUR)
        self.assertIs(rules.tianyi, TianyiMethod.GENG_YIN_WU)
        self.assertIs(rules.yangren, YangrenMethod.DIWANG)
        self.assertIs(rules.earth_growth, EarthGrowthMethod.WATER)
        self.assertIs(replace(rules, earth_growth="fire").earth_growth, EarthGrowthMethod.FIRE)
        for name in ("day_rollover", "tianyi", "yangren", "earth_growth"):
            with self.assertRaises(ValueError):
                SixLineRules(**{name: "invalid"})
        for raw in ({}, {"earth_growth": "fire", "day_rollover": "00:00"}):
            self.assertEqual(TypeAdapter(SixLineRules).validate_python(raw), SixLineRules(**raw))
        t = datetime(2026, 6, 8, 23, 30)

        def cast(params):
            rule = SixLineRules(**dict(zip(("day_rollover", "tianyi", "yangren", "earth_growth"), params, strict=True)))
            return DivinatorySymbol.from_hexagrams("乾", "姤", now=t, rules=rule)

        plans = list(product(DayRollover, TianyiMethod, YangrenMethod, EarthGrowthMethod))
        with ThreadPoolExecutor(max_workers=4) as pool:
            charts = list(pool.map(cast, plans * 3))
        for params, c in zip(plans * 3, charts, strict=True):
            self.assertEqual(c.rules, cast(params).rules)
            self.assertEqual(c.line_values, (9, 7, 7, 7, 7, 7))
            self.assertEqual(c.calendar.day_boundary, params[0].value)
            self.assertEqual(str(c.day), "甲寅" if params[0] == DayRollover.ZI_HOUR else "癸丑")
