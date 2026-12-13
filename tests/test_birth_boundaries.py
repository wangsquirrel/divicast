"""Public API regressions for calendar arithmetic, clock precision and legacy reports."""

import unittest
from datetime import UTC, datetime, time, timedelta, timezone
from itertools import pairwise

from divicast.birth_chart import (
    BirthChart,
    BirthChartRules,
    Gender,
    JulianLeapTime,
    LuckPhase,
    LuckStartMethod,
    MinggongMethod,
    MonthCommanderMethod,
    TaiyuanMethod,
)
from divicast.birth_chart.output import StandardBirthChartOutput, to_standard_format

UTC8 = timezone(timedelta(hours=8))


class TestCalendarDayArithmetic(unittest.TestCase):
    def test_300_days_preserves_the_clock_at_lichun(self):
        # 2024-11-30 往前 300 天是 2024-02-04，立春在 16:27:07。
        rules = BirthChartRules(taiyuan=TaiyuanMethod.BEFORE_300_DAYS)
        for dt, expected in (
            (datetime(2024, 11, 30, 0, 1), "乙丑"),
            (datetime(2024, 11, 30, 12, 30), "乙丑"),
            (datetime(2024, 11, 30, 16, 27, 6), "乙丑"),
            (datetime(2024, 11, 30, 16, 27, 7), "丙寅"),
            (datetime(1990, 11, 30, 12, 30), "丁丑"),
            # Tyme 1582-10-04 的下一历日为 10-15，回退到 1582-03-21。
            (datetime(1583, 1, 25, 12, 30, 59), "癸卯"),
        ):
            instant = dt.replace(tzinfo=UTC8).astimezone(UTC)
            for chart, target in (
                (BirthChart.from_normalized_time(dt, Gender.Male, rules=rules), dt),
                (BirthChart.from_local_time(instant, Gender.Male, timezone="America/New_York", rules=rules), instant),
            ):
                with self.subTest(birth=dt, local=target.tzinfo is not None):
                    self.assertEqual(str(chart.natal.taiyuan), expected)
                    self.assertEqual(to_standard_format(chart, target).natal_chart.conception_pillar, expected)

    def test_300_days_over_a_leap_year(self):
        rules = BirthChartRules(taiyuan="before_300_days")
        for day in range(366):
            dt = datetime(2024, 1, 1, 12, 30, 45) + timedelta(days=day)
            expected = BirthChart.from_normalized_time(dt - timedelta(days=300), Gender.Male)
            actual = BirthChart.from_normalized_time(dt, Gender.Male, rules=rules)
            self.assertEqual(actual.natal.taiyuan, expected.pillars.month, dt)

    def test_simple_minggong_reuses_number_of_the_named_month(self):
        rules = BirthChartRules(minggong=MinggongMethod.MONTH_HOUR_SIMPLE)
        for birth, expected in (
            (datetime(2023, 2, 20), "卯"),  # 二月
            (datetime(2023, 3, 22), "卯"),  # 闰二月
            (datetime(2023, 4, 20), "辰"),  # 三月
            (datetime(2020, 5, 23), "巳"),  # 闰四月
            (datetime(2014, 10, 24), "戌"),  # 闰九月
            (datetime(2023, 3, 22, 2), "辰"),
        ):
            with self.subTest(birth=birth):
                chart = BirthChart.from_normalized_time(birth, Gender.Male, rules=rules)
                self.assertEqual(str(chart.natal.minggong), expected)
                self.assertEqual(to_standard_format(chart, birth).natal_chart.life_pillar, expected)
                with self.assertWarns(DeprecationWarning):
                    legacy = BirthChart.create(birth, Gender.Male, {"minggong": "month_hour_simple"})
                self.assertEqual(legacy.minggong, expected)


class TestTransferPrecision(unittest.TestCase):
    def test_lunar_minutes_uses_the_elapsed_duration_on_both_sides_of_a_jie(self):
        jie = datetime(2026, 2, 4, 4, 2, 8)
        rules = BirthChartRules(luck_start_method=LuckStartMethod.LUNAR_MINUTES)
        # 立春前乙年女命顺行，立春后丙年女命逆行，选节相同。
        for sign in (-1, 1):
            for seconds, hours in ((59.5, 0), (59.999999, 0), (60, 2), (60.5, 2), (119.5, 2), (120, 4)):
                distance = timedelta(seconds=seconds)
                birth = jie + sign * distance
                instant = birth.replace(tzinfo=UTC8).astimezone(UTC)
                for chart in (
                    BirthChart.from_normalized_time(birth, Gender.Female, rules=rules),
                    BirthChart.from_local_time(instant, Gender.Female, timezone="America/New_York", rules=rules),
                ):
                    luck = chart.luck
                    with self.subTest(birth=birth, local=chart.time_context is not None):
                        self.assertEqual(luck.forward, sign < 0)
                        self.assertEqual(luck.selected_jie.at.replace(tzinfo=None), jie)
                        self.assertEqual(luck.start_offset.hours, hours)
                        self.assertEqual(luck.start_at, luck.birth_at + timedelta(hours=hours))
                        flow = chart.at(luck.birth_at)
                        self.assertIs(flow.phase, LuckPhase.CHILDHOOD if hours else LuckPhase.MAJOR)
                        for month in (chart.natal.solar_month, flow.solar_month):
                            self.assertEqual(month.remaining if sign < 0 else month.elapsed, distance)
                            self.assertEqual(month.elapsed + month.remaining, month.end.at - month.start.at)
                        before = chart.at(luck.start_at - timedelta(microseconds=1))
                        self.assertIs(before.phase, LuckPhase.CHILDHOOD if hours else LuckPhase.BEFORE_BIRTH)
                        self.assertIs(chart.at(luck.start_at).phase, LuckPhase.MAJOR)
                        report = to_standard_format(chart, luck.birth_at)
                        self.assertEqual(report.luck_cycles.start_offset.hours, hours)

    def test_solar_month_elapsed_uses_the_fraction_of_each_query(self):
        chart = BirthChart.from_normalized_time(datetime(1990, 8, 15, 14, 0, 0, 123456), Gender.Male)
        jie = datetime(2026, 2, 4, 4, 2, 8)
        tick = timedelta(microseconds=1)
        self.assertEqual(chart.at(jie - tick).solar_month.remaining, tick)
        self.assertEqual(chart.at(jie).solar_month.elapsed, timedelta())
        self.assertEqual(chart.at(jie + tick).solar_month.elapsed, tick)

    def test_lunar_minutes_rounds_before_splitting_the_offset(self):
        jie = datetime(2026, 2, 4, 4, 2, 8)
        rules = BirthChartRules(luck_start_method="lunar_minutes")
        for minutes, expected in ((12, (0, 0, 0, 22)), (360, (0, 0, 29, 22)), (4320, (0, 11, 29, 22))):
            birth = jie - timedelta(minutes=minutes) + timedelta(microseconds=1)
            offset = BirthChart.from_normalized_time(birth, Gender.Female, rules=rules).luck.start_offset
            self.assertEqual((offset.years, offset.months, offset.days, offset.hours), expected)

    def test_zero_offset_never_starts_before_birth(self):
        jie = datetime(2026, 2, 4, 4, 2, 8, 500000)
        for method, birth in (
            (LuckStartMethod.TYME_SECONDS, jie),
            (LuckStartMethod.LUNAR_MINUTES, jie + timedelta(seconds=42)),
            (LuckStartMethod.TRADITIONAL_DOUBLE_HOURS, jie + timedelta(minutes=48)),
        ):
            rules = BirthChartRules(luck_start_method=method)
            for chart in (
                BirthChart.from_normalized_time(birth, Gender.Female, rules=rules),
                BirthChart.from_local_time(birth, Gender.Female, timezone="Asia/Shanghai", rules=rules),
            ):
                with self.subTest(method=method, local=chart.time_context is not None):
                    luck = chart.luck
                    self.assertEqual(luck.start_at, luck.birth_at)
                    self.assertEqual(luck.childhood_years(), ())
                    before = chart.at(luck.birth_at - timedelta(microseconds=1))
                    self.assertIs(before.phase, LuckPhase.BEFORE_BIRTH)
                    for cycle in luck.major_cycles(3):
                        flow = chart.at(cycle.start_at)
                        self.assertIs(flow.phase, LuckPhase.MAJOR)
                        self.assertEqual(flow.major_cycle, cycle)
                    report = to_standard_format(chart, luck.birth_at)
                    self.assertEqual(report.luck_cycles.start_date, f"2026年2月4日 {birth:%H:%M:%S}")


class TestLuckCalendarBounds(unittest.TestCase):
    def test_anniversary_in_calendar_gap_uses_next_valid_date_without_drift(self):
        birth = datetime(1564, 3, 21, 12)
        for chart in (
            BirthChart.from_normalized_time(birth, Gender.Female),
            BirthChart.from_local_time(birth, Gender.Female, timezone="Etc/GMT-8"),
        ):
            zone = UTC8 if chart.time_context else None
            with self.subTest(zone=zone):
                first, second, third = chart.luck.major_cycles(3)
                self.assertEqual(first.start_at, datetime(1572, 10, 6, 8, 58, tzinfo=zone))
                self.assertEqual(second.start_at, datetime(1582, 10, 15, 8, 58, tzinfo=zone))
                self.assertEqual(first.end_at, second.start_at)
                self.assertEqual(third.start_at, datetime(1592, 10, 6, 8, 58, tzinfo=zone))
                self.assertEqual(chart.at(second.start_at - timedelta(microseconds=1)).major_cycle, first)
                self.assertEqual(chart.at(second.start_at).major_cycle, second)
                self.assertEqual(chart.at(third.start_at).major_cycle, third)
                with self.assertRaises(ValueError):
                    chart.at(datetime(1582, 10, 6, tzinfo=zone))

    def test_childhood_stops_at_transfer_in_the_last_representable_year(self):
        chart = BirthChart.from_normalized_time(datetime(9994, 8, 15, 14), Gender.Male)
        luck = chart.luck
        self.assertEqual(luck.start_at, datetime(9999, 4, 5, 2, 48))
        segments = luck.childhood_years()
        self.assertEqual([s.annual.year for s in segments], list(range(9994, 10000)))
        self.assertEqual(segments[0].start_at, luck.birth_at)
        for left, right in pairwise(segments):
            self.assertEqual(left.end_at, right.start_at)
        self.assertEqual(segments[-1].end_at, luck.start_at)
        self.assertIs(chart.at(luck.start_at).phase, LuckPhase.MAJOR)


class TestJulianLeapTime(unittest.TestCase):
    def test_historical_jie_does_not_break_birth_or_target_reports(self):
        dt = datetime(1000, 2, 1)
        modern = datetime(2024, 3, 6)
        rules = BirthChartRules(month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI)
        chart = BirthChart.from_normalized_time(dt, Gender.Male, rules=rules)
        jie = chart.natal.solar_month.end
        self.assertEqual(jie.name, "惊蛰")
        self.assertEqual(jie.at, JulianLeapTime(1000, time(2, 54, 17)))
        self.assertEqual(chart.luck.selected_jie, jie)
        self.assertEqual(chart.luck.flow_months(1000)[1].start, jie)
        self.assertEqual(chart.at(datetime(1000, 2, 22)).solar_month.commander.end_at, jie.at)
        for c, t in ((chart, modern), (BirthChart.from_normalized_time(modern, Gender.Male), dt)):
            with self.subTest(birth=c.birth_datetime):
                report = to_standard_format(c, t)
                self.assertEqual(report.target_flow.target_datetime, t)
                self.assertEqual(StandardBirthChartOutput.model_validate_json(report.model_dump_json()), report)

    def test_unrepresentable_transfer_and_later_anniversaries(self):
        chart = BirthChart.from_normalized_time(datetime(991, 10, 8, 12), Gender.Female)
        luck = chart.luck
        first, second, third = luck.major_cycles(3)
        self.assertEqual(luck.start_at, JulianLeapTime(1000, time(10, 12)))
        self.assertEqual(luck.childhood_years()[-1].end_at, first.start_at)
        self.assertEqual(second.start_at, datetime(1010, 2, 28, 10, 12))
        self.assertEqual(third.start_at, datetime(1020, 2, 29, 10, 12))
        self.assertIs(chart.at(datetime(1000, 2, 28, 23, 59, 59)).phase, LuckPhase.CHILDHOOD)
        self.assertEqual(chart.at(first.start_at).major_cycle, first)
        self.assertEqual(chart.at(datetime(1000, 3, 1)).major_cycle, first)
        self.assertEqual(
            to_standard_format(chart, datetime(1000, 3, 1)).luck_cycles.start_date, "1000年2月29日 10:12:00"
        )

    def test_julian_marker_is_limited_to_dates_unrepresentable_in_datetime(self):
        for year in (0, 999, 1200, 1600, 1700, 2024):
            with self.subTest(year=year), self.assertRaises(ValueError):
                JulianLeapTime(year, time(12))
        birth = datetime(1000, 2, 1)
        chart = BirthChart.from_local_time(birth, Gender.Male, timezone="Etc/GMT-8")
        self.assertEqual(chart.luck.selected_jie.at, JulianLeapTime(1000, time(2, 54, 17, tzinfo=UTC8)))
        self.assertEqual(to_standard_format(chart, birth.replace(tzinfo=UTC8)).target_flow.year_pillar, "庚子")
        with self.assertRaises(ValueError):
            chart.at(chart.luck.selected_jie.at)
