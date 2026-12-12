import datetime
import unittest

from divicast.birth_chart.birth import BirthChart, Gender
from divicast.birth_chart.output import ChartAnalysisOutput, to_standard_format


class TestBirthChart(unittest.TestCase):
    def test_term_day_label_and_flow_month_list_at_lichun(self):
        for dt, term_day, first_date, last_date in (
            (datetime.datetime(2026, 2, 4, 4, 2, 7), "大寒第16天", "2025-02-03", "2026-01-05"),
            (datetime.datetime(2026, 2, 4, 4, 2, 8), "立春第1天", "2026-02-04", "2027-01-05"),
            (datetime.datetime(2026, 2, 5), "立春第2天", "2026-02-04", "2027-01-05"),
        ):
            with self.subTest(dt=dt):
                output = to_standard_format(BirthChart.create(dt, Gender.Male), dt)
                self.assertEqual(output.personal_info.birth_term, term_day)
                months = output.target_flow.flow_months
                self.assertEqual((months[0].solar_term, months[0].start_date), ("立春", first_date))
                self.assertEqual((months[-1].solar_term, months[-1].start_date), ("小寒", last_date))

    def test_flow_month_uses_tyme_month_start_when_term_falls_on_previous_date(self):
        dt = datetime.datetime(1898, 9, 8, 12)
        output = to_standard_format(BirthChart.create(dt, Gender.Male), dt)
        bailu = next(month for month in output.target_flow.flow_months if month.solar_term == "白露")
        self.assertEqual((bailu.month_pillar, bailu.start_date), ("辛酉", "1898-09-08"))
        self.assertEqual(output.personal_info.birth_term, "白露第1天")
        self.assertEqual(output.personal_info.birth_term_time, "1898年9月7日 23:39:25")

    def test_flow_metadata_reports_the_rules_used_by_tyme(self):
        dt = datetime.datetime(2026, 2, 4, 12)
        labels = {"flow_year": "custom", "flow_months": "custom", "minor_fortune": "custom"}
        rules = to_standard_format(BirthChart.create(dt, Gender.Male, labels), dt).natal_chart.calc_rules
        self.assertEqual(rules["flow_year"], "lichun_boundary")
        self.assertEqual(rules["flow_months"], "solar_term_month_start")
        self.assertEqual(rules["minor_fortune"], "child_limit")

    def test_output(self):
        output = to_standard_format(
            BirthChart.create(datetime.datetime(2025, 10, 10, 15, 39), Gender.Male),
            datetime.datetime(2026, 3, 21, 12, 30),
        )
        self.assertEqual(12, len(output.target_flow.flow_months))
        self.assertEqual("立春", output.target_flow.flow_months[0].solar_term)
        self.assertTrue(output.target_flow.minor_pillar)
        self.assertEqual(
            "solar_term_month_start",
            output.natal_chart.calc_rules.get("flow_months"),
        )
        self.assertEqual(
            "heuristic_scoring_v1",
            output.natal_chart.calc_rules.get("analysis_framework"),
        )
        self.assertEqual(
            "lunar_sect2_day_same",
            output.natal_chart.calc_rules.get("zi_hour"),
        )
        self.assertEqual(
            "strength_balance_heuristic",
            output.natal_chart.calc_rules.get("favorability"),
        )
        self.assertEqual(
            "rule_based_candidate_match",
            output.natal_chart.calc_rules.get("geju"),
        )
        self.assertEqual(
            "core_relations_v2",
            output.natal_chart.calc_rules.get("relations"),
        )
        self.assertEqual(
            "child_limit",
            output.natal_chart.calc_rules.get("minor_fortune"),
        )
        self.assertEqual(
            "lichun_boundary",
            output.natal_chart.calc_rules.get("flow_year"),
        )
        self.assertIsInstance(output.heuristic_analysis, ChartAnalysisOutput)
        self.assertEqual("土", output.heuristic_analysis.wuxing.month_zhi_wuxing)
        # 壬日戌月，土为官杀，月令加权 1.8。木分为 1，总分为 14.525。
        self.assertEqual("官杀", output.heuristic_analysis.strength.month_ling_shishen_family)
        self.assertEqual(14.525, output.heuristic_analysis.wuxing.total_score)
        self.assertEqual(6.88, output.heuristic_analysis.wuxing.items["木"].percentage)
        self.assertEqual("明显偏弱", output.heuristic_analysis.wuxing.items["木"].balance_label)
        self.assertEqual("明显偏旺", output.heuristic_analysis.wuxing.items["土"].balance_label)
        self.assertIn("比劫", output.heuristic_analysis.ten_god.ten_god_family_scores)
        self.assertIsInstance(output.heuristic_analysis.relations.events, list)
        self.assertTrue(output.heuristic_analysis.relations.by_pillar.model_dump())

    def test_zi_hour_rule_can_switch_back_to_next_day(self):
        default_chart = BirthChart.create(datetime.datetime(2024, 1, 15, 23, 0), Gender.Male)
        next_day_chart = BirthChart.create(
            datetime.datetime(2024, 1, 15, 23, 0),
            Gender.Male,
            calc_rules={"zi_hour": "default_next_day"},
        )

        self.assertEqual("戊", str(default_chart.dayzhu.gan))
        self.assertEqual("己", str(next_day_chart.dayzhu.gan))

    def test_zodiac_switches_at_lichun_with_year_pillar(self):
        # Tyme 1.5.1 的 2020 年立春为北京时间 17:03:19。
        before_lichun = BirthChart.create(datetime.datetime(2020, 2, 4, 17, 3, 18), Gender.Male)
        at_lichun = BirthChart.create(datetime.datetime(2020, 2, 4, 17, 3, 19), Gender.Male)

        self.assertEqual("己亥", f"{before_lichun.yearzhu.gan}{before_lichun.yearzhu.zhi}")
        self.assertEqual("猪", before_lichun.chinese_zodiac)
        self.assertEqual("庚子", f"{at_lichun.yearzhu.gan}{at_lichun.yearzhu.zhi}")
        self.assertEqual("鼠", at_lichun.chinese_zodiac)

    def test_taiyuan_uses_month_pillar_next_stem_and_third_branch(self):
        # 胎元通行口径：月干进一位、月支进三位，依赖当前八字月柱。
        chart = BirthChart.create(datetime.datetime(2020, 2, 4, 17, 3, 19), Gender.Male)

        self.assertEqual("戊寅", f"{chart.monthzhu.gan}{chart.monthzhu.zhi}")
        self.assertEqual("己巳", chart.taiyuan)
