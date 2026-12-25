import unittest
from datetime import datetime
from fractions import Fraction

from divicast.birth_chart import BirthChart, BirthChartRules, Gender, LifeStageMethod
from divicast.birth_chart.analysis import _resolve_strength
from divicast.birth_chart.analysis_enums import Strength
from tests.helpers import build_chart


class TestBirthChartAnalysis(unittest.TestCase):
    def test_day_master_strength_strong(self):
        chart = build_chart("甲寅", "甲寅", "甲寅", "乙卯")

        self.assertIn(chart.heuristic_analysis.strength.day_master_strength, ["强", "极强"])
        self.assertGreaterEqual(chart.heuristic_analysis.strength.day_master_root_count, 3)
        self.assertGreater(
            chart.heuristic_analysis.strength.support_score, chart.heuristic_analysis.strength.opposition_score
        )
        self.assertIn("木", chart.heuristic_analysis.favorability.unfavorable_elements)

    def test_day_master_strength_weak(self):
        chart = build_chart("庚申", "己亥", "丙子", "戊子")

        self.assertIn(chart.heuristic_analysis.strength.day_master_strength, ["弱", "极弱"])
        self.assertEqual(chart.heuristic_analysis.strength.day_master_root_count, 0)
        self.assertLess(chart.heuristic_analysis.strength.support_ratio, 0.35)
        self.assertIn("木", chart.heuristic_analysis.favorability.favorable_elements)

    def test_equal_element_scores_use_declaration_order_and_stable_preference_order(self):
        # 子水三次合计 0.8 + 1.1 + 0.9，未土及月令合计 1.8 + 1.0。
        for method in LifeStageMethod:
            rules = BirthChartRules(life_stage=method)
            with self.subTest(method=method):
                chart = BirthChart.from_normalized_time(datetime(1804, 7, 25, 23), Gender.Male, rules=rules)
                result = chart.heuristic_analysis
                self.assertEqual(str(chart.pillars), "甲子 辛未 丙子 庚子")
                self.assertEqual([result.wuxing.items[k].score for k in "土水"], [2.8, 2.8])
                self.assertEqual(result.wuxing.strongest, "土")
                self.assertEqual(result.favorability.unfavorable_elements, ("土", "水", "金"))

    def test_neutral_chart_uses_the_same_winner_as_the_report(self):
        chart = BirthChart.from_normalized_time(datetime(2021, 12, 12, 12), Gender.Male)
        self.assertNotIn("heuristic_analysis", chart.report().to_dict())
        result = chart.report(include_analysis=True).to_dict()["heuristic_analysis"]
        self.assertEqual(result["strength"]["day_master_strength"], "中和")
        self.assertEqual([result["wuxing"]["items"][k]["score"] for k in "金水"], [3.88, 3.88])
        self.assertEqual(result["wuxing"]["strongest"], "金")
        self.assertEqual(result["favorability"]["useful_element"], "木")
        self.assertEqual(result["favorability"]["taboo_element"], "金")

    def test_strength_thresholds_use_the_unrounded_ratio(self):
        # 财星扣 8 个百分点，通根分 1 加 8 个百分点，抵消后恰好落在分级边界。
        levels = (Strength.VERY_WEAK, Strength.WEAK, Strength.NEUTRAL, Strength.STRONG, Strength.VERY_STRONG)
        for index, threshold in enumerate((26, 42, 60, 78)):
            boundary = Fraction(threshold, 100)
            epsilon = Fraction(1, 1000000)
            for ratio, expected in (
                (boundary - epsilon, levels[index]),
                (boundary, levels[index + 1]),
                (boundary + epsilon, levels[index + 1]),
            ):
                with self.subTest(threshold=threshold, ratio=ratio):
                    self.assertIs(_resolve_strength(ratio, "财星", Fraction(1), 1), expected)


if __name__ == "__main__":
    unittest.main()
