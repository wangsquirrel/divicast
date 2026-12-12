import json
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from tyme4py.eightchar import ChildLimit
from tyme4py.eightchar.provider.impl import DefaultChildLimitProvider, LunarSect1ChildLimitProvider
from tyme4py.lunar import LunarHour
from tyme4py.solar import SolarTerm

from divicast.birth_chart import BirthChart, BirthChartRules
from divicast.birth_chart.output import StandardBirthChartOutput, to_standard_format
from divicast.entities.misc import Gender
from divicast.time_utils import to_solar_time


class TestBirthLuckContract(unittest.TestCase):
    def test_legacy_provider_observes_unchanged_global_day_boundary(self):
        marker = object()
        observed = []

        class RecordingProvider(LunarSect1ChildLimitProvider):
            def get_info(self, birth_time, term):
                observed.append((LunarHour.provider, term.get_name()))
                return super().get_info(birth_time, term)

        birth = datetime(2024, 3, 6, 4, 30)
        with patch.object(ChildLimit, "provider", RecordingProvider()), patch.object(LunarHour, "provider", marker):
            with self.assertWarns(DeprecationWarning):
                old = BirthChart.create(birth, Gender.Male)
            new = BirthChart.from_normalized_time(birth, Gender.Male)
            self.assertIs(LunarHour.provider, marker)
        self.assertEqual(observed, [(marker, "清明")])
        self.assertEqual(old.luck.start_at, datetime(2034, 1, 6, 4, 30))
        self.assertEqual(old.luck.selected_jie, new.luck.selected_jie)
        self.assertEqual(new.luck.start_at, datetime(2033, 12, 28, 21, 4))

    def test_no_minor_fortune_before_birth_even_in_the_same_flow_year(self):
        birth = datetime(1990, 8, 15, 14, 30)
        chart = BirthChart.from_normalized_time(birth, Gender.Male)
        before = to_standard_format(chart, birth - timedelta(microseconds=1)).target_flow
        at_birth = to_standard_format(chart, birth).target_flow
        self.assertEqual(before.year_pillar, at_birth.year_pillar)
        self.assertIsNone(before.minor_pillar)
        self.assertEqual(at_birth.minor_pillar, "戊申")

    def test_minor_fortune_compares_instants_across_dst_fold(self):
        # 纽约两次 01:30 分别为 UTC 05:30 和 06:30，出生在第二次。
        chart = BirthChart.from_local_time(
            datetime(2024, 11, 3, 1, 30), Gender.Male, timezone="America/New_York", fold=1,
        )
        before = to_standard_format(chart, datetime(2024, 11, 3, 5, 30, tzinfo=UTC))
        at_birth = to_standard_format(chart, datetime(2024, 11, 3, 6, 30, tzinfo=UTC))
        self.assertIsNone(before.target_flow.minor_pillar)
        self.assertIsNotNone(at_birth.target_flow.minor_pillar)

    def check_1898_bailu(self, gender, direction, selected_jie, start_date):
        birth = datetime(1898, 9, 7, 23, 39, 25)
        # Lock the named jie and its endpoint without changing any Tyme provider.
        jie = SolarTerm.from_name(birth.year, selected_jie)
        reference = DefaultChildLimitProvider().get_info(to_solar_time(birth), jie)
        self.assertEqual(str(reference.get_end_time()), start_date)

        for factory in (BirthChart.create, BirthChart.from_normalized_time):
            with self.subTest(factory=factory.__name__):
                report = to_standard_format(factory(birth, gender), birth)
                self.assertEqual(report.personal_info.birth_term, "处暑第16天")
                self.assertEqual(report.natal_chart.four_pillars.month.pillar, "庚申")
                self.assertEqual(report.luck_cycles.direction, direction)
                self.assertEqual(report.luck_cycles.start_date, start_date)

    def test_forward_at_1898_bailu_has_zero_offset(self):
        self.check_1898_bailu(Gender.Male, "顺行", "白露", "1898年9月7日 23:39:25")

    def test_reverse_at_1898_bailu_uses_liqiu(self):
        self.check_1898_bailu(Gender.Female, "逆行", "立秋", "1909年1月19日 15:47:25")

    def test_both_methods_use_the_same_jie_at_modern_cutover(self):
        birth = datetime(2026, 2, 4, 4, 2, 8)
        for method in ("tyme_seconds", "traditional_double_hours"):
            for gender, jie in ((Gender.Female, "立春"), (Gender.Male, "惊蛰")):
                with self.subTest(method=method, gender=gender):
                    chart = BirthChart.from_normalized_time(birth, gender, rules=BirthChartRules(luck_start_method=method))
                    self.assertEqual(chart._luck.selected_jie.get_name(), jie)
                    offset = to_standard_format(chart, birth).luck_cycles.start_offset
                    self.assertEqual(all(value == 0 for value in offset.model_dump().values()), gender == Gender.Female)

    def test_january_luck_start_and_lichun_have_separate_boundaries(self):
        chart = BirthChart.from_normalized_time(datetime(2026, 2, 4, 4, 5), Gender.Male)
        # The decade table is indexed by civil years. The target uses the solar year.
        for target, year, minor in (
            (datetime(2036, 1, 2, 16, 4, 59), "乙卯", "丙子"),
            (datetime(2036, 1, 2, 16, 5), "乙卯", "丙子"),
            (datetime(2036, 2, 4, 14, 19, 56), "乙卯", "丙子"),
            (datetime(2036, 2, 4, 14, 19, 57), "丙辰", "丁丑"),
        ):
            with self.subTest(target=target):
                report = to_standard_format(chart, target)
                self.assertEqual(report.luck_cycles.start_date, "2036年1月2日 16:05:00")
                decade = report.luck_cycles.major_cycles[0]
                self.assertEqual(decade.year_range, (2036, 2045))
                row = decade.annual_details[0]
                self.assertEqual((row.gregorian_year, row.annual_pillar, row.minor_pillar), (2036, "丙辰", "丁丑"))
                self.assertEqual((report.target_flow.year_pillar, report.target_flow.minor_pillar), (year, minor))

    def test_offset_method_can_change_first_civil_year(self):
        birth = datetime(2024, 3, 6, 4, 30)
        for method, start, year, first_minor in (
            ("tyme_seconds", "2033年12月28日 21:04:00", 2033, "丙子"),
            ("traditional_double_hours", "2034年1月6日 04:30:00", 2034, "丁丑"),
        ):
            chart = BirthChart.from_normalized_time(birth, Gender.Male, rules=BirthChartRules(luck_start_method=method))
            report = to_standard_format(chart, datetime(2034, 1, 6, 4, 30))
            luck = report.luck_cycles
            self.assertEqual(luck.start_date, start)
            self.assertEqual(luck.start_age, year - birth.year + 1)
            first = luck.major_cycles[0]
            self.assertEqual(first.year_range, (year, year + 9))
            self.assertEqual(first.annual_details[0].gregorian_year, year)
            self.assertEqual(first.annual_details[0].minor_pillar, first_minor)
            self.assertEqual(report.target_flow.minor_pillar, "丙子")

    def test_default_legacy_serializers_preserve_absence_and_null(self):
        chart = BirthChart.create(datetime(2026, 2, 4, 4, 5), Gender.Male)
        # Beyond this chart's minor-fortune lookup range, minor_pillar is an existing null.
        report = to_standard_format(chart, datetime(2250, 1, 2))
        # Old records can also lack the optional term and luck start timestamps.
        record = report.model_dump()
        record["personal_info"]["birth_term_time"] = None
        record["luck_cycles"]["start_date"] = None
        restored = StandardBirthChartOutput.model_validate(record)
        for source, output in (("chart", report), ("saved_record", restored)):
            for method, data in (("python", output.model_dump()), ("json", json.loads(output.model_dump_json()))):
                with self.subTest(source=source, method=method):
                    self.assertNotIn("time_context", data["personal_info"])
                    self.assertNotIn("time_context", data["target_flow"])
                    self.assertNotIn("start_offset", data["luck_cycles"])
                    self.assertNotIn("luck_start_method", data["natal_chart"]["calc_rules"])
                    self.assertIsNone(data["target_flow"]["minor_pillar"])
                    self.assertEqual(data["personal_info"]["birth_term_time"], output.personal_info.birth_term_time)
                    self.assertEqual(data["luck_cycles"]["start_date"], output.luck_cycles.start_date)
