import unittest
from datetime import UTC, datetime
from itertools import product

from divicast.birth_chart import BirthChart, Gender
from divicast.birth_chart.analysis import TEN_GOD_FAMILIES, _element_that_restrains, _family_for_element
from divicast.birth_chart.daemon import build_pillar_shensha
from divicast.birth_chart.output import to_standard_format
from divicast.entities.daemon import Daemon
from divicast.entities.ganzhi import Dizhi, SixtyJiazi, Tiangan
from divicast.entities.pillars import FourPillars
from divicast.entities.wuxing import Wuxing


class TestLifeTrigram(unittest.TestCase):
    def test_bazhai_nine_year_cycle_across_centuries(self):
        # 下元甲子（1984）起男兑女艮，男逆女顺，五黄男寄坤女寄艮。
        for year in range(1900, 2100):
            for gender, cycle in ((Gender.Male, "兑乾坤巽震坤坎离艮"), (Gender.Female, "艮离坎坤震巽艮乾兑")):
                with self.subTest(year=year, gender=gender):
                    chart = BirthChart.from_normalized_time(datetime(year, 7, 1, 12), gender)
                    self.assertEqual(chart.minggua, cycle[(year - 1984) % 9])

    def test_lunar_new_year_changes_trigram_independently_of_lichun(self):
        # 2024 年立春在 2 月 4 日，正月初一在 2 月 10 日。出生地工厂按东八区取农历年。
        for instant, expected in (
            (datetime(2024, 2, 9, 15, 59, 59, tzinfo=UTC), "巽"),
            (datetime(2024, 2, 9, 16, tzinfo=UTC), "震"),
        ):
            with self.subTest(instant=instant):
                chart = BirthChart.from_local_time(instant, Gender.Male, timezone="America/New_York")
                report = to_standard_format(chart, instant)
                self.assertEqual(report.natal_chart.four_pillars.year.pillar, "甲辰")
                self.assertEqual(report.natal_chart.life_trigram, expected)


class TestMonthCommand(unittest.TestCase):
    def test_restraining_element_is_inverse_of_restrain(self):
        for element in Wuxing:
            self.assertIs(_element_that_restrains(element).restrain(), element)

    def test_every_month_branch_agrees_with_its_main_hidden_stem(self):
        for day_master, branch in product(Tiangan, Dizhi):
            with self.subTest(day_master=day_master, branch=branch):
                ten_god = day_master.get_shishen(branch.canggan()[0].gan)
                self.assertEqual(_family_for_element(day_master.wuxing, branch.wuxing), TEN_GOD_FAMILIES[ten_god])

    def test_yi_wood_in_shen_month(self):
        dt = datetime(1990, 8, 8, 12)
        report = to_standard_format(BirthChart.from_normalized_time(dt, Gender.Male), dt)
        main = report.natal_chart.four_pillars.month.earthlyBranch.hiddenStems[0]
        self.assertEqual((report.natal_chart.day_master, main.name, main.tengod), ("乙", "庚", "正官"))
        analysis = report.heuristic_analysis
        self.assertEqual(analysis.strength.month_ling_shishen_family, "官杀")
        self.assertEqual(set(analysis.favorability.unfavorable_elements), {"金", "火", "土"})


class TestSanqi(unittest.TestCase):
    def test_actual_participants_and_chart_summary(self):
        dt = datetime(2024, 4, 11, 8)
        chart = BirthChart.from_normalized_time(dt, Gender.Male)
        self.assertEqual(str(chart.pillars), "甲辰 戊辰 乙巳 庚辰")
        natal = to_standard_format(chart, dt).natal_chart
        participants = [key for key, p in natal.four_pillars if "三奇贵人" in p.shensha]
        self.assertEqual(participants, ["year", "month", "hour"])
        self.assertEqual(natal.shensha.count("三奇贵人"), 1)

    def test_order_gaps_and_overlapping_matches(self):
        for pillars, positions in (
            ("甲辰 丁卯 戊戌 庚申", [0, 2, 3]),
            ("甲辰 戊辰 戊戌 庚申", [0, 1, 2, 3]),
            ("庚申 戊辰 甲寅 丙寅", [0, 1, 2]),
            ("甲午 乙亥 丙申 丁酉", [1, 2, 3]),
            ("辛酉 甲申 癸巳 壬戌", [0, 2, 3]),
            ("戊子 甲寅 庚申 丁丑", []),
        ):
            with self.subTest(pillars=pillars):
                chart = FourPillars(*(SixtyJiazi.parse(p) for p in pillars.split()))
                gods = build_pillar_shensha(chart, Gender.Male)
                self.assertEqual([i for i, row in enumerate(gods) if Daemon.Sanqiguiren in row], positions)
