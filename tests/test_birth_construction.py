import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime
from unittest.mock import patch

from divicast.birth_chart import BirthChart, BirthChartRules, Gender, LifeStageMethod
from divicast.birth_chart.details import describe
from divicast.entities.ganzhi import CangganType, Dizhi, Nayin, Shishen, SixtyJiazi, Tiangan, TwelveZhangsheng


class TestPillarDetails(unittest.TestCase):
    def test_all_pillar_information_is_available_immediately(self):
        value = SixtyJiazi.parse("甲子")
        pillar = describe(value, Tiangan.Bing, LifeStageMethod.TEN_STEMS)
        self.assertEqual(value, pillar.ganzhi)
        self.assertIs(Tiangan.Jia, pillar.gan)
        self.assertIs(Dizhi.Zi, pillar.zhi)
        self.assertIs(Shishen.PianYin, pillar.ten_god)
        self.assertEqual([(Tiangan.Gui, CangganType.MAIN)], [(h.stem, h.role) for h in pillar.hidden_stems])
        self.assertIs(Shishen.ZhengGuan, pillar.main_stem.ten_god)
        self.assertIs(TwelveZhangsheng.Tai, pillar.day_master_stage)
        self.assertIs(TwelveZhangsheng.MuYu, pillar.self_stage)
        self.assertIs(Nayin.HaiZhongJin, pillar.nayin)
        self.assertEqual((Dizhi.Xu, Dizhi.Hai), pillar.xun_void)

    def test_cached_values_are_immutable_and_depend_on_master(self):
        value = SixtyJiazi.parse("甲子")
        first = describe(value, Tiangan.Jia, LifeStageMethod.TEN_STEMS)
        second = describe(value, Tiangan.Bing, LifeStageMethod.TEN_STEMS)
        self.assertIs(Shishen.BiJian, first.ten_god)
        self.assertIs(Shishen.ZhengYin, first.main_stem.ten_god)
        self.assertIs(TwelveZhangsheng.MuYu, first.day_master_stage)
        self.assertIs(Shishen.PianYin, second.ten_god)
        self.assertIs(Shishen.ZhengGuan, second.main_stem.ten_god)
        self.assertEqual(first.self_stage, second.self_stage)
        with self.assertRaises(FrozenInstanceError):
            first.main_stem.role = CangganType.SECONDARY

    def test_day_master_required(self):
        for master in (None, "甲", 0, False, Dizhi.Zi):
            with self.subTest(master=master), self.assertRaises(TypeError):
                describe(SixtyJiazi.parse("甲子"), master, LifeStageMethod.TEN_STEMS)


class TestBirthChartConstruction(unittest.TestCase):
    def test_factories_produce_ready_values_and_reject_invalid_inputs(self):
        dt = datetime(2024, 1, 15, 23)
        for entry, kw in (
            (BirthChart.from_normalized_time, {}),
            (BirthChart.from_local_time, {"timezone": "Asia/Shanghai"}),
        ):
            for gender in (None, "男", 1, False, Tiangan.Yi):
                with self.subTest(entry=entry, gender=gender), self.assertRaises(TypeError):
                    entry(dt, gender, **kw)
            for rules in (None, BirthChartRules(day_rollover="23:00"), BirthChartRules(minggong="month_hour_simple")):
                chart = entry(dt, Gender.Male, rules=rules, **kw)
                self.assertIsNotNone(chart.report(include_analysis=True).heuristic_analysis.geju.candidate)
                self.assertIsNotNone(chart.heuristic_analysis.strength.day_master_strength)
                self.assertEqual(chart.report().rules, rules or BirthChartRules())

    def test_natal_does_not_require_luck_or_scoring(self):
        with (
            patch("divicast.birth_chart.birth.analyze_chart", side_effect=AssertionError),
            patch("divicast.birth_chart.luck.LuckSchedule.calculate", side_effect=AssertionError),
        ):
            c = BirthChart.from_normalized_time(datetime(1990, 8, 15, 14), Gender.Male)
            self.assertEqual(c.report().natal.day_master, Tiangan.Ren)
            self.assertIs(c.natal, c.report().natal)
