import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tyme4py.eightchar import ChildLimit
from tyme4py.lunar import LunarHour

from divicast.birth_chart import BirthChart, BirthChartRules, Gender

BIRTH = datetime(2026, 2, 4, 4, 5)
INSTANT = datetime(2026, 2, 3, 20, 5, tzinfo=UTC)
TRADITIONAL = BirthChartRules(luck_start_method="traditional_double_hours")


class TestBirthLocalTime(unittest.TestCase):
    def test_historical_offsets_export_exact_instants_for_recalculation(self):
        rules = BirthChartRules(day_rollover="23:00")
        for zone, birth_wall, target_wall in (
            ("Asia/Shanghai", datetime(1898, 9, 7, 22, 59, 29, 123456), datetime(1898, 9, 7, 22, 59, 30)),
            ("America/New_York", datetime(1880, 4, 5, 23), datetime(1880, 4, 6, 0, 59, 59, 987654)),
        ):
            with self.subTest(zone=zone):
                birth = birth_wall.replace(tzinfo=ZoneInfo(zone))
                target = target_wall.replace(tzinfo=ZoneInfo(zone))
                chart = BirthChart.from_local_time(birth, Gender.Male, timezone=zone, rules=rules)
                report = chart.report(target)
                wire = report.model_dump_json()
                data = json.loads(wire)
                self.assertEqual(data, report.model_dump(mode="json"))
                python_data = report.model_dump()
                for section, field, original in (
                    ("birth", "at", birth),
                    ("flow", "target_at", target),
                ):
                    instant = original.astimezone(UTC)
                    self.assertEqual(python_data[section][field].utcoffset(), original.utcoffset())
                    for stamp in (data[section][field], data[section]["time_context"]["instant_utc"]):
                        self.assertTrue(stamp.endswith("Z"))
                        self.assertEqual(datetime.fromisoformat(stamp), instant)
                    model = getattr(report, section)
                    self.assertEqual(data[section]["time_context"]["timezone"], zone)
                    for dt in (getattr(model, field), model.time_context.civil_datetime):
                        self.assertEqual(dt.astimezone(UTC), instant)
                        self.assertEqual(dt.astimezone(UTC), model.time_context.instant_utc)
                        self.assertEqual(dt.replace(tzinfo=None), original.replace(tzinfo=None))
                        self.assertEqual(dt.utcoffset(), original.utcoffset())
                rebuilt = BirthChart.from_local_time(
                    datetime.fromisoformat(data["birth"]["at"]), Gender.Male, timezone=zone, rules=rules
                )
                self.assertEqual(rebuilt.pillars, chart.pillars)
                flow = rebuilt.report(datetime.fromisoformat(data["flow"]["target_at"])).flow
                self.assertEqual(flow, report.flow)
                if zone == "Asia/Shanghai":
                    self.assertEqual((str(flow.day), str(flow.hour)), ("癸酉", "癸亥"))

    def test_conflicting_instant_rejected(self):
        chart = BirthChart.from_local_time(INSTANT, Gender.Male, timezone="Asia/Shanghai")
        with self.assertRaisesRegex(ValueError, "time_context"):
            replace(chart.birth, at=datetime.fromisoformat("2026-02-04T04:05:00+09:00"))

    def test_ordinary_and_normalized_json_keep_their_clock_format(self):
        chart = BirthChart.from_local_time(INSTANT, Gender.Male, timezone="Asia/Kathmandu")
        data = json.loads(chart.report(INSTANT).model_dump_json())
        for section, field in (("birth", "at"), ("flow", "target_at")):
            self.assertEqual(data[section][field], "2026-02-04T01:50:00+05:45")
            self.assertEqual(datetime.fromisoformat(data[section]["time_context"]["instant_utc"]), INSTANT)
        normalized = BirthChart.from_normalized_time(BIRTH, Gender.Male)
        data = json.loads(normalized.report(BIRTH).model_dump_json())
        self.assertEqual(data["birth"]["at"], "2026-02-04T04:05:00")
        self.assertEqual(data["flow"]["target_at"], "2026-02-04T04:05:00")

    def test_lichun_solar_clock_and_target_share_pillars(self):
        for basis, expected in (("civil", "丙寅"), ("apparent_solar", "乙丑")):
            with self.subTest(basis=basis):
                chart = BirthChart.from_local_time(
                    BIRTH,
                    Gender.Male,
                    timezone="Asia/Shanghai",
                    longitude=87.62,
                    day_hour_basis=basis,
                )
                report = chart.report(INSTANT, cycle_count=1)
                self.assertEqual(str(chart.pillars), f"丙午 庚寅 己酉 {expected}")
                self.assertEqual(str(report.flow.hour), expected)
                self.assertEqual(str(report.flow.year), "丙午")
                self.assertEqual(report.birth.time_context, report.flow.time_context)
                self.assertEqual(chart.time_context.instant_utc, INSTANT)
                self.assertEqual(report.luck.start.start_at.isoformat(), "2036-01-02T16:05:00+08:00")
                self.assertEqual(str(chart.luck.annual(2036).minor), "丁丑" if basis == "civil" else "丙子")
                if basis == "apparent_solar":
                    self.assertEqual(chart.time_context.pillar_clock, datetime(2026, 2, 4, 1, 41, 40))
                    summer = chart.report(INSTANT + timedelta(days=180))
                    self.assertNotEqual(
                        summer.flow.time_context.equation_of_time_seconds, chart.time_context.equation_of_time_seconds
                    )
                self.assertEqual(
                    json.loads(report.to_json())["flow"]["time_context"]["calendar_at"], "2026-02-04T04:05:00+08:00"
                )
                self.assertEqual(report.flow.time_context.calendar_at.isoformat(), "2026-02-04T04:05:00+08:00")

    def test_dateline_preserves_nearest_local_date(self):
        chart = BirthChart.from_local_time(
            datetime(2026, 1, 2, 12),
            Gender.Female,
            timezone="Pacific/Kiritimati",
            day_hour_basis="apparent_solar",
            longitude=-157.4,
        )
        ctx = chart.time_context
        self.assertEqual(ctx.instant_utc, datetime(2026, 1, 1, 22, tzinfo=UTC))
        self.assertEqual(ctx.pillar_clock, datetime(2026, 1, 2, 11, 26, 38))
        self.assertEqual(str(chart.pillars), "乙巳 戊子 丙子 甲午")
        self.assertEqual(chart.report(ctx.instant_utc).flow.time_context, ctx)

    def test_solar_midnight_and_both_zi_conventions(self):
        for rollover, expected in (("00:00", "癸亥"), ("23:00", "甲子")):
            for hour, minute, day, branch in (
                (1, 0, "癸亥", "亥"),
                (1, 30, expected, "子"),
                (2, 40, "甲子", "子"),
            ):
                with self.subTest(rollover=rollover, hour=hour, minute=minute):
                    chart = BirthChart.from_local_time(
                        datetime(2024, 3, 1, hour, minute),
                        Gender.Female,
                        timezone="Asia/Shanghai",
                        longitude=87.62,
                        day_hour_basis="apparent_solar",
                        rules=BirthChartRules(day_rollover=rollover),
                    )
                    self.assertEqual(str(chart.pillars.day), day)
                    self.assertEqual(str(chart.pillars.hour.zhi), branch)

    def test_civil_time_uses_birth_zone_for_days_not_for_jie(self):
        for zone, day, hour in (
            ("Asia/Shanghai", "己酉", 4),
            ("Asia/Tokyo", "己酉", 5),
            ("America/New_York", "戊申", 15),
            ("Asia/Kathmandu", "己酉", 1),
        ):
            chart = BirthChart.from_local_time(INSTANT, Gender.Male, timezone=zone)
            self.assertEqual((str(chart.pillars.year), str(chart.pillars.month)), ("丙午", "庚寅"))
            self.assertEqual(str(chart.pillars.day), day)
            self.assertEqual(chart.time_context.civil_datetime.hour, hour)

    def test_fixed_utc8_civil_chart_matches_normalized_all_the_way_through_output(self):
        dt = datetime(2024, 3, 2, 23, 30)
        target = datetime(2026, 2, 4, 4, 2, 7)
        for rollover in ("00:00", "23:00"):
            for minggong in ("eightchar_own_sign", "month_hour_simple"):
                rules = BirthChartRules(day_rollover=rollover, minggong=minggong)
                normalized = BirthChart.from_normalized_time(dt, Gender.Female, rules=rules)
                local = BirthChart.from_local_time(dt, Gender.Female, timezone="Etc/GMT-8", rules=rules)
                aware_target = target.replace(tzinfo=timezone(timedelta(hours=8)))
                result = local.report(aware_target).to_dict()
                result["birth"]["time_mode"] = "normalized"
                for section in ("birth", "flow"):
                    result[section]["time_context"] = None
                # All instants in this fixed-zone sample differ only by the explicit UTC+08 offset.
                with self.subTest(rollover=rollover, minggong=minggong):
                    self.assertEqual(
                        json.loads(json.dumps(result).replace("+08:00", "")), normalized.report(target).to_dict()
                    )
                    at = local.report(aware_target + timedelta(seconds=1))
                    self.assertEqual((str(at.flow.year), str(at.flow.month)), ("丙午", "庚寅"))

    def test_dst_fold_gap_and_invalid_targets(self):
        zone = "America/New_York"
        repeated = datetime(2024, 11, 3, 1, 30)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            BirthChart.from_local_time(repeated, Gender.Male, timezone=zone)
        for fold in (0, 1):
            chart = BirthChart.from_local_time(repeated, Gender.Male, timezone=zone, fold=fold)
            self.assertEqual(chart.time_context.instant_utc, datetime(2024, 11, 3, 5 + fold, 30, tzinfo=UTC))
            self.assertEqual(chart.time_context.civil_datetime.fold, fold)
            from_aware = BirthChart.from_local_time(
                repeated.replace(tzinfo=ZoneInfo(zone), fold=fold), Gender.Male, timezone=zone
            )
            self.assertEqual(from_aware.time_context.instant_utc, chart.time_context.instant_utc)
        gap = datetime(2024, 3, 10, 2, 30)
        for nonexistent in (gap, gap.replace(tzinfo=ZoneInfo(zone)), gap.replace(tzinfo=ZoneInfo(zone), fold=1)):
            with self.assertRaisesRegex(ValueError, "nonexistent"):
                BirthChart.from_local_time(nonexistent, Gender.Male, timezone=zone)
        with self.assertRaisesRegex(ValueError, "nonexistent"):
            chart.report(gap.replace(tzinfo=ZoneInfo(zone)))
        with self.assertRaisesRegex(ValueError, "aware"):
            chart.report(repeated)
        for bad in (2, True, 0.0):
            with self.assertRaises(ValueError):
                BirthChart.from_local_time(repeated, Gender.Male, timezone=zone, fold=bad)
        with self.assertRaises(ValueError):
            BirthChart.from_local_time(BIRTH, Gender.Male, timezone=zone, fold=0)
        ordinary = datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=-5)))
        with self.assertRaises(ValueError):
            BirthChart.from_local_time(ordinary, Gender.Male, timezone=zone, fold=1)

    def test_rule_and_location_validation(self):
        for params in (
            {"day_rollover": "never"},
            {"luck_start_method": "other"},
            {"minggong": "other"},
            {"minggua": "other"},
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                BirthChartRules(**params)
        for params in (
            {"longitude": True},
            {"longitude": 181},
            {"longitude": float("nan")},
            {"day_hour_basis": "other"},
            {"day_hour_basis": "apparent_solar"},
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                BirthChart.from_local_time(BIRTH, Gender.Male, timezone="UTC", **params)
        with self.assertRaises(ZoneInfoNotFoundError):
            BirthChart.from_local_time(BIRTH, Gender.Male, timezone="No/Such_Zone")
        with self.assertRaises(TypeError):
            BirthChart.from_normalized_time(BIRTH, Gender.Male, rules={})
        with self.assertRaises(ValueError):
            BirthChart.from_normalized_time(INSTANT, Gender.Male)
        chart = BirthChart.from_normalized_time(BIRTH, Gender.Male, rules=BirthChartRules(minggua=None, minggong=None))
        self.assertEqual((chart.natal.minggua, chart.natal.minggong), (None, None))
        self.assertIsNone(chart.report(BIRTH).to_dict()["rules"]["minggong"])
        with self.assertRaises(ValueError):
            chart.report(INSTANT)

    def test_parallel_rules_do_not_use_global_providers(self):
        def calculate(index):
            rule = TRADITIONAL if index % 2 else BirthChartRules()
            if index % 3:
                chart = BirthChart.from_local_time(
                    BIRTH,
                    Gender.Male,
                    timezone="Asia/Shanghai",
                    longitude=87.62,
                    day_hour_basis="apparent_solar" if index % 2 else "civil",
                    rules=rule,
                )
                target = INSTANT
            else:
                chart = BirthChart.from_normalized_time(BIRTH, Gender.Male, rules=rule)
                target = BIRTH
            return chart.report(target).model_dump_json()

        with patch.object(ChildLimit, "provider", None), patch.object(LunarHour, "provider", None):
            expected = [calculate(i) for i in range(6)]
            with ThreadPoolExecutor(max_workers=4) as pool:
                self.assertEqual(list(pool.map(calculate, range(6))), expected)
