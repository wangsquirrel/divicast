import datetime
import unittest

from divicast.birth_chart import BirthChartRules, HeuristicAnalysis
from divicast.birth_chart.birth import BirthChart, Gender


class TestBirthChart(unittest.TestCase):
    def test_term_day_label_and_flow_month_list_at_lichun(self):
        for dt, term_day, first_date, last_date in (
            (datetime.datetime(2026, 2, 4, 4, 2, 7), "大寒第16天", "2025-02-03", "2026-01-05"),
            (datetime.datetime(2026, 2, 4, 4, 2, 8), "立春第1天", "2026-02-04", "2027-01-05"),
            (datetime.datetime(2026, 2, 5), "立春第2天", "2026-02-04", "2027-01-05"),
        ):
            with self.subTest(dt=dt):
                chart = BirthChart.from_normalized_time(dt, Gender.Male)
                output = chart.report(dt, flow_year=chart.at(dt).flow_year)
                self.assertEqual(f"{output.natal.solar_month.current_term.name}第{output.birth.term_day}天", term_day)
                months = output.period.months
                self.assertEqual((months[0].start.name, months[0].calendar_start.isoformat()), ("立春", first_date))
                self.assertEqual((months[-1].start.name, months[-1].calendar_start.isoformat()), ("小寒", last_date))

    def test_flow_month_uses_tyme_month_start_when_term_falls_on_previous_date(self):
        dt = datetime.datetime(1898, 9, 8, 12)
        output = BirthChart.from_normalized_time(dt, Gender.Male).report(flow_year=1898)
        bailu = next(month for month in output.period.months if month.start.name == "白露")
        self.assertEqual((str(bailu.pillar), bailu.calendar_start.isoformat()), ("辛酉", "1898-09-08"))
        self.assertEqual((output.natal.solar_month.current_term.name, output.birth.term_day), ("白露", 1))
        self.assertEqual(output.natal.solar_month.current_term.at, datetime.datetime(1898, 9, 7, 23, 39, 25))

    def test_output(self):
        chart = BirthChart.from_normalized_time(datetime.datetime(2025, 10, 10, 15, 39), Gender.Male)
        output = chart.report(datetime.datetime(2026, 3, 21, 12, 30), flow_year=2026, include_analysis=True)
        self.assertEqual(12, len(output.period.months))
        self.assertEqual("立春", output.period.months[0].start.name)
        self.assertIsNotNone(output.flow.minor)
        self.assertEqual(output.rules.day_rollover, "00:00")
        self.assertEqual(output.rules.minor_fortune, "child_limit")
        self.assertEqual(output.heuristic_analysis.method, "heuristic_scoring_v1")
        self.assertIsInstance(output.heuristic_analysis, HeuristicAnalysis)
        self.assertEqual("土", output.heuristic_analysis.wuxing.month_zhi_wuxing)
        # 壬日戌月，土为官杀，月令加权 1.8。木分为 1，总分为 14.525。
        self.assertEqual("官杀", output.heuristic_analysis.strength.month_ling_shishen_family)
        self.assertEqual(14.525, output.heuristic_analysis.wuxing.total_score)
        self.assertEqual(6.88, output.heuristic_analysis.wuxing.items["木"].percentage)
        self.assertEqual("明显偏弱", output.heuristic_analysis.wuxing.items["木"].balance_label)
        self.assertEqual("明显偏旺", output.heuristic_analysis.wuxing.items["土"].balance_label)
        self.assertIn("比劫", output.heuristic_analysis.ten_god.family_scores)
        self.assertIsInstance(output.natal.relations, tuple)
        self.assertNotIn("relations", output.heuristic_analysis.to_dict())

    def test_zi_hour_rule_can_switch_back_to_next_day(self):
        default_chart = BirthChart.from_normalized_time(datetime.datetime(2024, 1, 15, 23, 0), Gender.Male)
        next_day_chart = BirthChart.from_normalized_time(
            datetime.datetime(2024, 1, 15, 23, 0),
            Gender.Male,
            rules=BirthChartRules(day_rollover="23:00"),
        )

        self.assertEqual("戊", str(default_chart.natal.day.gan))
        self.assertEqual("己", str(next_day_chart.natal.day.gan))

    def test_zodiac_switches_at_lichun_with_year_pillar(self):
        # Tyme 1.5.1 的 2020 年立春为北京时间 17:03:19。
        before_lichun = BirthChart.from_normalized_time(datetime.datetime(2020, 2, 4, 17, 3, 18), Gender.Male)
        at_lichun = BirthChart.from_normalized_time(datetime.datetime(2020, 2, 4, 17, 3, 19), Gender.Male)

        self.assertEqual("己亥", f"{before_lichun.natal.year.gan}{before_lichun.natal.year.zhi}")
        self.assertEqual("猪", before_lichun.birth.zodiac)
        self.assertEqual("庚子", f"{at_lichun.natal.year.gan}{at_lichun.natal.year.zhi}")
        self.assertEqual("鼠", at_lichun.birth.zodiac)

    def test_taiyuan_uses_month_pillar_next_stem_and_third_branch(self):
        # 胎元通行口径：月干进一位、月支进三位，依赖当前八字月柱。
        chart = BirthChart.from_normalized_time(datetime.datetime(2020, 2, 4, 17, 3, 19), Gender.Male)

        self.assertEqual("戊寅", f"{chart.natal.month.gan}{chart.natal.month.zhi}")
        self.assertEqual("己巳", str(chart.natal.taiyuan))
