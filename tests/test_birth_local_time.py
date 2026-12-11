import io
import json
import unittest
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tyme4py.eightchar import ChildLimit
from tyme4py.lunar import LunarHour

from divicast.birth_chart import BirthChart, BirthChartRules, Gender
from divicast.birth_chart.output import StandardBirthChartOutput, plain_draw_chart, to_standard_format


BIRTH = datetime(2026, 2, 4, 4, 5)
INSTANT = datetime(2026, 2, 3, 20, 5, tzinfo=UTC)
TRADITIONAL = BirthChartRules(luck_start_method="traditional_double_hours")


class TestBirthLocalTime(unittest.TestCase):
    def test_historical_offsets_preserve_instants_and_pillars_after_json(self):
        rules = BirthChartRules(day_rollover="23:00")
        for zone, birth_wall, target_wall in (
            ("Asia/Shanghai", datetime(1898, 9, 7, 22, 59, 29, 123456), datetime(1898, 9, 7, 22, 59, 30)),
            ("America/New_York", datetime(1880, 4, 5, 23), datetime(1880, 4, 6, 0, 59, 59, 987654)),
        ):
            with self.subTest(zone=zone):
                birth = birth_wall.replace(tzinfo=ZoneInfo(zone))
                target = target_wall.replace(tzinfo=ZoneInfo(zone))
                chart = BirthChart.from_local_time(birth, Gender.Male, timezone=zone, rules=rules)
                report = to_standard_format(chart, target)
                wire = report.model_dump_json()
                data = json.loads(wire)
                self.assertEqual(data, report.model_dump(mode="json"))
                python_data = report.model_dump()
                restored = StandardBirthChartOutput.model_validate_json(wire)
                for section, field, original in (
                    ("personal_info", "gregorian_birth", birth),
                    ("target_flow", "target_datetime", target),
                ):
                    instant = original.astimezone(UTC)
                    self.assertEqual(python_data[section][field].utcoffset(), original.utcoffset())
                    for stamp in (data[section][field], data[section]["time_context"]["civil_datetime"]):
                        self.assertTrue(stamp.endswith("Z"))
                        self.assertEqual(datetime.fromisoformat(stamp), instant)
                    model = getattr(restored, section)
                    for dt in (getattr(model, field), model.time_context.civil_datetime):
                        self.assertEqual(dt.astimezone(UTC), instant)
                        self.assertEqual(dt.astimezone(UTC), model.time_context.instant_utc)
                        self.assertEqual(dt.replace(tzinfo=None), original.replace(tzinfo=None))
                        self.assertEqual(dt.utcoffset(), original.utcoffset())
                rebuilt = BirthChart.from_local_time(restored.personal_info.gregorian_birth, Gender.Male,
                                                     timezone=zone, rules=rules)
                self.assertEqual(rebuilt.pillars, chart.pillars)
                flow = to_standard_format(rebuilt, restored.target_flow.target_datetime).target_flow
                self.assertEqual(flow, report.target_flow)
                if zone == "Asia/Shanghai":
                    self.assertEqual((flow.day_pillar, flow.hour_pillar), ("癸酉", "癸亥"))

    def test_read_previous_shanghai_record_with_truncated_offset(self):
        birth = datetime(1898, 9, 7, 22, 59, 30, tzinfo=ZoneInfo("Asia/Shanghai"))
        chart = BirthChart.from_local_time(birth, Gender.Male, timezone="Asia/Shanghai",
                                          rules=BirthChartRules(day_rollover="23:00"))
        data = to_standard_format(chart, birth).model_dump(mode="json")
        for section, field in (("personal_info", "gregorian_birth"), ("target_flow", "target_datetime")):
            data[section][field] = data[section]["time_context"]["civil_datetime"] = "1898-09-07T22:59:30+08:05"
        restored = StandardBirthChartOutput.model_validate_json(json.dumps(data))
        for dt in (restored.personal_info.gregorian_birth, restored.personal_info.time_context.civil_datetime,
                   restored.target_flow.target_datetime, restored.target_flow.time_context.civil_datetime):
            self.assertEqual(dt.astimezone(UTC), datetime(1898, 9, 7, 14, 53, 47, tzinfo=UTC))
        flow = to_standard_format(chart, restored.target_flow.target_datetime).target_flow
        self.assertEqual((flow.day_pillar, flow.hour_pillar), ("癸酉", "癸亥"))

    def test_ordinary_and_normalized_json_keep_their_clock_format(self):
        chart = BirthChart.from_local_time(INSTANT, Gender.Male, timezone="Asia/Kathmandu")
        data = json.loads(to_standard_format(chart, INSTANT).model_dump_json())
        for section, field in (("personal_info", "gregorian_birth"), ("target_flow", "target_datetime")):
            self.assertEqual(data[section][field], "2026-02-04T01:50:00+05:45")
            self.assertEqual(data[section]["time_context"]["civil_datetime"], data[section][field])
        normalized = BirthChart.from_normalized_time(BIRTH, Gender.Male)
        data = json.loads(to_standard_format(normalized, BIRTH).model_dump_json())
        self.assertEqual(data["personal_info"]["gregorian_birth"], "2026-02-04T04:05:00")
        self.assertEqual(data["target_flow"]["target_datetime"], "2026-02-04T04:05:00")

    def test_lichun_solar_clock_and_target_share_pillars(self):
        for basis, expected in (("civil", "丙寅"), ("apparent_solar", "乙丑")):
            with self.subTest(basis=basis):
                chart = BirthChart.from_local_time(
                    BIRTH, Gender.Male, timezone="Asia/Shanghai", longitude=87.62, day_hour_basis=basis,
                )
                report = to_standard_format(chart, INSTANT)
                self.assertEqual(str(chart.pillars), f"丙午 庚寅 己酉 {expected}")
                self.assertEqual(report.target_flow.hour_pillar, expected)
                self.assertEqual(report.target_flow.year_pillar, "丙午")
                self.assertEqual(report.personal_info.time_context, report.target_flow.time_context)
                self.assertEqual(chart.time_context.instant_utc, INSTANT)
                self.assertEqual(report.luck_cycles.start_date, "2036年1月2日 16:05:00")
                self.assertEqual(report.luck_cycles.major_cycles[0].annual_details[0].minor_pillar,
                                 "丁丑" if basis == "civil" else "丙子")
                if basis == "apparent_solar":
                    self.assertEqual(chart.time_context.pillar_clock, datetime(2026, 2, 4, 1, 41, 40))
                    summer = to_standard_format(chart, INSTANT + timedelta(days=180))
                    self.assertNotEqual(summer.target_flow.time_context.equation_of_time_seconds,
                                        chart.time_context.equation_of_time_seconds)
                wire = report.model_dump_json()
                self.assertEqual(StandardBirthChartOutput.model_validate_json(wire).model_dump_json(), wire)
                with redirect_stdout(io.StringIO()) as terminal:
                    plain_draw_chart(chart)
                self.assertIn("UTC+08:00", terminal.getvalue())

    def test_dateline_preserves_nearest_local_date(self):
        chart = BirthChart.from_local_time(
            datetime(2026, 1, 2, 12), Gender.Female, timezone="Pacific/Kiritimati",
            day_hour_basis="apparent_solar", longitude=-157.4,
        )
        ctx = chart.time_context
        self.assertEqual(ctx.instant_utc, datetime(2026, 1, 1, 22, tzinfo=UTC))
        self.assertEqual(ctx.pillar_clock, datetime(2026, 1, 2, 11, 26, 38))
        self.assertEqual(str(chart.pillars), "乙巳 戊子 丙子 甲午")
        self.assertEqual(to_standard_format(chart, ctx.instant_utc).target_flow.time_context, ctx)

    def test_solar_midnight_and_both_zi_conventions(self):
        for rollover, expected in (("00:00", "癸亥"), ("23:00", "甲子")):
            for hour, minute, day, branch in (
                (1, 0, "癸亥", "亥"), (1, 30, expected, "子"), (2, 40, "甲子", "子"),
            ):
                with self.subTest(rollover=rollover, hour=hour, minute=minute):
                    chart = BirthChart.from_local_time(
                        datetime(2024, 3, 1, hour, minute), Gender.Female, timezone="Asia/Shanghai",
                        longitude=87.62, day_hour_basis="apparent_solar", rules=BirthChartRules(day_rollover=rollover),
                    )
                    self.assertEqual(str(chart.pillars.day), day)
                    self.assertEqual(str(chart.pillars.hour.zhi), branch)

    def test_civil_time_uses_birth_zone_for_days_not_for_jie(self):
        for zone, day, hour in (
            ("Asia/Shanghai", "己酉", 4), ("Asia/Tokyo", "己酉", 5),
            ("America/New_York", "戊申", 15), ("Asia/Kathmandu", "己酉", 1),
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
                result = to_standard_format(local, aware_target).model_dump()
                for section, key in (("personal_info", "gregorian_birth"), ("target_flow", "target_datetime")):
                    result[section].pop("time_context")
                    result[section][key] = result[section][key].replace(tzinfo=None)
                with self.subTest(rollover=rollover, minggong=minggong):
                    self.assertEqual(result, to_standard_format(normalized, target).model_dump())
                    at = to_standard_format(local, aware_target + timedelta(seconds=1))
                    self.assertEqual((at.target_flow.year_pillar, at.target_flow.month_pillar), ("丙午", "庚寅"))

    def test_dst_fold_gap_and_invalid_targets(self):
        zone = "America/New_York"
        repeated = datetime(2024, 11, 3, 1, 30)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            BirthChart.from_local_time(repeated, Gender.Male, timezone=zone)
        for fold in (0, 1):
            chart = BirthChart.from_local_time(repeated, Gender.Male, timezone=zone, fold=fold)
            self.assertEqual(chart.time_context.instant_utc, datetime(2024, 11, 3, 5 + fold, 30, tzinfo=UTC))
            self.assertEqual(chart.time_context.civil_datetime.fold, fold)
            from_aware = BirthChart.from_local_time(repeated.replace(tzinfo=ZoneInfo(zone), fold=fold),
                                                   Gender.Male, timezone=zone)
            self.assertEqual(from_aware.time_context.instant_utc, chart.time_context.instant_utc)
        gap = datetime(2024, 3, 10, 2, 30)
        for nonexistent in (gap, gap.replace(tzinfo=ZoneInfo(zone)), gap.replace(tzinfo=ZoneInfo(zone), fold=1)):
            with self.assertRaisesRegex(ValueError, "nonexistent"):
                BirthChart.from_local_time(nonexistent, Gender.Male, timezone=zone)
        with self.assertRaisesRegex(ValueError, "nonexistent"):
            to_standard_format(chart, gap.replace(tzinfo=ZoneInfo(zone)))
        with self.assertRaisesRegex(ValueError, "aware"):
            to_standard_format(chart, repeated)
        for bad in (2, True, 0.0):
            with self.assertRaises(ValueError):
                BirthChart.from_local_time(repeated, Gender.Male, timezone=zone, fold=bad)
        with self.assertRaises(ValueError):
            BirthChart.from_local_time(BIRTH, Gender.Male, timezone=zone, fold=0)
        ordinary = datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=-5)))
        with self.assertRaises(ValueError):
            BirthChart.from_local_time(ordinary, Gender.Male, timezone=zone, fold=1)

    def test_rule_and_location_validation(self):
        for params in ({"day_rollover": "never"}, {"luck_start_method": "other"},
                       {"minggong": "other"}, {"minggua": "other"}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                BirthChartRules(**params)
        for params in ({"longitude": True}, {"longitude": 181}, {"longitude": float("nan")},
                       {"day_hour_basis": "other"}, {"day_hour_basis": "apparent_solar"}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                BirthChart.from_local_time(BIRTH, Gender.Male, timezone="UTC", **params)
        with self.assertRaises(ZoneInfoNotFoundError):
            BirthChart.from_local_time(BIRTH, Gender.Male, timezone="No/Such_Zone")
        with self.assertRaises(TypeError):
            BirthChart.from_normalized_time(BIRTH, Gender.Male, rules={})
        with self.assertRaises(ValueError):
            BirthChart.from_normalized_time(INSTANT, Gender.Male)
        chart = BirthChart.from_normalized_time(BIRTH, Gender.Male, rules=BirthChartRules(minggua=None, minggong=None))
        self.assertEqual((chart.minggua, chart.minggong), ("", ""))
        self.assertEqual(to_standard_format(chart, BIRTH).natal_chart.calc_rules["minggong"], "disabled")
        with self.assertRaises(ValueError):
            to_standard_format(chart, INSTANT)

    def test_parallel_rules_do_not_use_global_providers(self):
        def calculate(index):
            rule = TRADITIONAL if index % 2 else BirthChartRules()
            if index % 3:
                chart = BirthChart.from_local_time(
                    BIRTH, Gender.Male, timezone="Asia/Shanghai", longitude=87.62,
                    day_hour_basis="apparent_solar" if index % 2 else "civil", rules=rule,
                )
                target = INSTANT
            else:
                chart = BirthChart.from_normalized_time(BIRTH, Gender.Male, rules=rule)
                target = BIRTH
            return to_standard_format(chart, target).model_dump_json()
        with patch.object(ChildLimit, "provider", None), patch.object(LunarHour, "provider", None):
            expected = [calculate(i) for i in range(6)]
            with ThreadPoolExecutor(max_workers=4) as pool:
                self.assertEqual(list(pool.map(calculate, range(6))), expected)

    def test_legacy_deprecations_and_new_output(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", DeprecationWarning)
            direct = BirthChart(BIRTH, Gender.Male)
            factory = BirthChart.create(BIRTH, Gender.Male)
            normalized = BirthChart.from_normalized_time(BIRTH, Gender.Male)
            local = BirthChart.from_local_time(BIRTH, Gender.Male, timezone="Asia/Shanghai")
        self.assertEqual(len(caught), 2)
        for notice in caught:
            self.assertIs(notice.category, DeprecationWarning)
            self.assertEqual(notice.filename, __file__)
        self.assertEqual(direct.pillars, factory.pillars)
        old = to_standard_format(factory, BIRTH).model_dump()
        migrated = to_standard_format(normalized, BIRTH).model_dump()
        self.assertEqual(migrated["luck_cycles"].pop("start_offset"),
                         dict(years=9, months=10, days=29, hours=12, minutes=0))
        self.assertEqual(migrated["natal_chart"]["calc_rules"].pop("luck_start_method"), "tyme_seconds")
        self.assertEqual(migrated, old)
        report = json.loads(to_standard_format(local, INSTANT).model_dump_json())
        self.assertEqual(report["personal_info"]["time_context"]["timezone"], "Asia/Shanghai")
