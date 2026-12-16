import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from tyme4py.eightchar import ChildLimit
from tyme4py.eightchar.provider.impl import DefaultChildLimitProvider
from tyme4py.lunar import LunarHour
from tyme4py.solar import SolarTerm

from divicast.birth_chart import BirthChart, BirthChartReport, BirthChartRules
from divicast.entities.misc import Gender
from divicast.time_utils import to_solar_time


class TestBirthLuckContract(unittest.TestCase):
    def test_selection_is_per_chart_and_ignores_global_providers(self):
        marker = object()
        birth = datetime(2024, 3, 6, 4, 30)
        with patch.object(ChildLimit, "provider", marker), patch.object(LunarHour, "provider", marker):
            default = BirthChart.from_normalized_time(birth, Gender.Male)
            other = BirthChart.from_normalized_time(
                birth, Gender.Male, rules=BirthChartRules(luck_start_method="traditional_double_hours")
            )
            self.assertEqual(other.luck.start_at, datetime(2034, 1, 6, 4, 30))
            self.assertEqual(default.luck.start_at, datetime(2033, 12, 28, 21, 4))
            self.assertEqual(default.luck.selected_jie, other.luck.selected_jie)
            self.assertIs(LunarHour.provider, marker)
            self.assertIs(ChildLimit.provider, marker)

    def test_no_minor_fortune_before_birth_even_in_the_same_flow_year(self):
        birth = datetime(1990, 8, 15, 14, 30)
        chart = BirthChart.from_normalized_time(birth, Gender.Male)
        before = chart.report(birth - timedelta(microseconds=1)).flow
        at_birth = chart.report(birth).flow
        self.assertEqual(before.year, at_birth.year)
        self.assertIsNone(before.minor)
        self.assertEqual(str(at_birth.minor), "戊申")

    def test_minor_fortune_compares_instants_across_dst_fold(self):
        # 纽约两次 01:30 分别为 UTC 05:30 和 06:30，出生在第二次。
        chart = BirthChart.from_local_time(
            datetime(2024, 11, 3, 1, 30),
            Gender.Male,
            timezone="America/New_York",
            fold=1,
        )
        before = chart.report(datetime(2024, 11, 3, 5, 30, tzinfo=UTC))
        at_birth = chart.report(datetime(2024, 11, 3, 6, 30, tzinfo=UTC))
        self.assertIsNone(before.flow.minor)
        self.assertIsNotNone(at_birth.flow.minor)

    def check_1898_bailu(self, gender, direction, selected_jie, start_date):
        birth = datetime(1898, 9, 7, 23, 39, 25)
        # Lock the named jie and its endpoint without changing any Tyme provider.
        jie = SolarTerm.from_name(birth.year, selected_jie)
        reference = DefaultChildLimitProvider().get_info(to_solar_time(birth), jie)
        self.assertEqual(str(reference.get_end_time()), start_date)

        chart = BirthChart.from_normalized_time(birth, gender)
        report = chart.report(birth, cycle_count=1)
        self.assertEqual(report.natal.solar_month.current_term.name, "处暑")
        self.assertEqual(report.birth.term_day, 16)
        self.assertEqual(str(report.natal.month), "庚申")
        self.assertEqual(report.luck.start.forward, direction == "顺行")
        self.assertEqual(report.luck.start.selected_jie.name, selected_jie)
        self.assertEqual(report.luck.start.start_at, datetime.strptime(start_date, "%Y年%m月%d日 %H:%M:%S"))

    def test_forward_at_1898_bailu_has_zero_offset(self):
        self.check_1898_bailu(Gender.Male, "顺行", "白露", "1898年9月7日 23:39:25")

    def test_reverse_at_1898_bailu_uses_liqiu(self):
        self.check_1898_bailu(Gender.Female, "逆行", "立秋", "1909年1月19日 15:47:25")

    def test_both_methods_use_the_same_jie_at_modern_cutover(self):
        birth = datetime(2026, 2, 4, 4, 2, 8)
        for method in ("tyme_seconds", "traditional_double_hours"):
            for gender, jie in ((Gender.Female, "立春"), (Gender.Male, "惊蛰")):
                with self.subTest(method=method, gender=gender):
                    chart = BirthChart.from_normalized_time(
                        birth, gender, rules=BirthChartRules(luck_start_method=method)
                    )
                    self.assertEqual(chart.luck.selected_jie.name, jie)
                    offset = chart.report(birth, cycle_count=1).luck.start.start_offset
                    self.assertEqual(all(value == 0 for value in offset.to_dict().values()), gender == Gender.Female)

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
                report = chart.report(target, cycle_count=1, flow_year=2036)
                self.assertEqual(report.luck.start.start_at, datetime(2036, 1, 2, 16, 5))
                decade = report.luck.major_cycles[0]
                self.assertEqual(decade.year_range, (2036, 2045))
                row = report.period.annual
                self.assertEqual((row.year, str(row.pillar), str(row.minor)), (2036, "丙辰", "丁丑"))
                self.assertEqual((str(report.flow.year), str(report.flow.minor)), (year, minor))

    def test_offset_method_can_change_first_civil_year(self):
        birth = datetime(2024, 3, 6, 4, 30)
        for method, start, year, first_minor in (
            ("tyme_seconds", "2033年12月28日 21:04:00", 2033, "丙子"),
            ("traditional_double_hours", "2034年1月6日 04:30:00", 2034, "丁丑"),
        ):
            chart = BirthChart.from_normalized_time(birth, Gender.Male, rules=BirthChartRules(luck_start_method=method))
            report = chart.report(datetime(2034, 1, 6, 4, 30), cycle_count=1, flow_year=year)
            luck = report.luck
            self.assertEqual(luck.start.start_at, datetime.strptime(start, "%Y年%m月%d日 %H:%M:%S"))
            self.assertEqual(luck.start.start_age, year - birth.year + 1)
            first = luck.major_cycles[0]
            self.assertEqual(first.year_range, (year, year + 9))
            self.assertEqual(report.period.annual.year, year)
            self.assertEqual(str(report.period.annual.minor), first_minor)
            self.assertEqual(str(report.flow.minor), "丙子")

    def test_major_cycles_and_minor_are_not_limited_to_a_century(self):
        chart = BirthChart.from_normalized_time(datetime(2026, 2, 4, 4, 5), Gender.Male)
        report = chart.report(datetime(2250, 1, 2), cycle_count=1)
        self.assertGreater(report.flow.major_cycle.number, 10)
        self.assertIsNotNone(report.flow.minor)
        self.assertEqual(report.flow.minor, chart.luck.annual(report.flow.flow_year).minor)
        self.assertEqual(BirthChartReport.model_validate_json(report.to_json()), report)
