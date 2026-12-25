import datetime
import unittest

from divicast.birth_chart import BirthChart, BirthChartReport, BirthChartRules, Geju, Gender, LifeStageMethod
from tests.helpers import build_chart


class TestGeju(unittest.TestCase):
    def test_public_geju_enum_and_qian_name(self):
        chart = BirthChart.from_normalized_time(datetime.datetime(2024, 2, 10, 22), Gender.Male)
        geju = chart.heuristic_analysis.geju
        self.assertIs(geju.candidate, Geju.LIU_JIA_QU_QIAN)
        self.assertEqual(geju.to_dict()["candidate"], "六甲趋乾格")
        self.assertNotIn("heuristic_analysis", chart.report().to_dict())
        data = chart.report(include_analysis=True).to_dict()
        self.assertEqual(data["heuristic_analysis"]["geju"], geju.to_dict())
        names = BirthChartReport.json_schema()["$defs"]["Geju"]["enum"]
        self.assertIn("六甲趋乾格", names)
        self.assertNotIn("六甲趋干格", names)

    def test_guilu_names_its_rule_when_life_stage_differs(self):
        for method, stage in (("ten_stems", "临官"), ("five_elements", "绝")):
            with self.subTest(method=method):
                chart = BirthChart.from_normalized_time(
                    datetime.datetime(2020, 1, 6, 10), Gender.Male, rules=BirthChartRules(life_stage=method)
                )
                self.assertEqual(str(chart.natal.hour.day_master_stage), stage)
                geju = chart.heuristic_analysis.geju
                self.assertIs(geju.candidate, Geju.GUI_LU)
                self.assertIn("按十干禄位取法，时支巳为日干戊的临官位", geju.basis)

    def test_day_and_hour_candidate_shows_the_actual_zi_pillar(self):
        for hour, pillar in ((0, "丙子"), (23, "戊子")):
            with self.subTest(hour=hour):
                chart = BirthChart.from_normalized_time(datetime.datetime(2024, 2, 11, hour), Gender.Male)
                result = chart.heuristic_analysis.geju
                self.assertIs(result.candidate, Geju.LIU_YI_SHU_GUI)
                self.assertIn(f"时柱{pillar}", result.basis[0])
                self.assertIn("仅按日干和时支筛选", result.basis[0])

    def test_tied_strongest_element_is_used_for_special_pattern(self):
        for method in LifeStageMethod:
            with self.subTest(method=method):
                chart = BirthChart.from_normalized_time(
                    datetime.datetime(1824, 11, 25), Gender.Male, rules=BirthChartRules(life_stage=method)
                )
                self.assertEqual(str(chart.pillars), "甲申 乙亥 甲子 甲子")
                analysis = chart.heuristic_analysis
                self.assertEqual([analysis.wuxing.items[k].score for k in "木水"], [5.88, 5.88])
                self.assertEqual(analysis.wuxing.strongest, "木")
                self.assertEqual(analysis.geju.candidate, Geju.QU_ZHI)
                self.assertIn("按本库专旺评分规则", analysis.geju.basis[0])
                self.assertIn("木、水并列最高", "".join(analysis.geju.basis))
                self.assertIn("45.79%", "".join(analysis.geju.basis))

    def test_evidence_uses_the_matched_stem_and_actual_positions(self):
        for birth, expected, pillar, god in [
            ("1924-02-24T04", Geju.SHANG_GUAN, "月支寅的本气甲透于年干、时干", "日干癸以甲为伤官"),
            ("1924-08-15T16", Geju.QI_SHA, "月支申的中气壬透于月干", "日干丙以壬为七杀"),
            ("1804-05-22T16", Geju.QI_SHA, "月支巳的余气戊透于时干", "日干壬以戊为七杀"),
        ]:
            with self.subTest(birth=birth):
                chart = BirthChart.from_normalized_time(datetime.datetime.fromisoformat(birth), Gender.Male)
                geju = chart.heuristic_analysis.geju
                self.assertEqual(geju.candidate, expected)
                self.assertEqual(geju.basis[0], pillar)
                self.assertIn(god, geju.basis[1])

    def test_evidence_matches_each_rule_family(self):
        for birth, expected, facts in [
            ("1928-08-28T08", Geju.JING_LAN_CHA, ("庚子日", "3个庚", "申、子、辰", "不见丙丁")),
            ("1924-02-23T04", Geju.LIU_REN_QU_GEN, ("日干为壬", "时支为寅")),
            ("1807-05-23T22", Geju.HUA_WU, ("日干戊与时干癸", "化神为火", "33.21%")),
            ("1804-05-24T08", Geju.HUA_JIA, ("日干甲与月干己", "化神为土", "0.6275")),
            ("1864-03-15T00", Geju.CONG_SHA, ("无根", "官杀", "52.13%", "财星")),
            ("1924-08-22T16", Geju.CONG_QIANG, ("通根3处", "83.74%")),
            ("1804-03-20T23", Geju.LIANG_SHEN_CHENG_XIANG, ("木（37.57%）", "火（30.22%）", "7.35个百分点")),
            ("1804-05-13T23", Geju.BAN_BI_JIANG_SHAN, ("甲子出现2次",)),
            ("1984-06-23T00", Geju.REGULAR, ("月支午", "均未透出", "普通格局")),
        ]:
            with self.subTest(birth=birth):
                chart = BirthChart.from_normalized_time(
                    datetime.datetime.fromisoformat(birth),
                    Gender.Male,
                    rules=BirthChartRules(life_stage="five_elements"),
                )
                geju = chart.heuristic_analysis.geju
                self.assertEqual(geju.candidate, expected)
                for fact in facts:
                    self.assertIn(fact, "".join(geju.basis))

    def test_kuigang_real_birth_charts(self):
        cases = [
            (datetime.datetime(2024, 5, 28, 12, 0, 0), "壬辰"),
            (datetime.datetime(2024, 1, 17, 12, 0, 0), "庚辰"),
            (datetime.datetime(2024, 2, 16, 12, 0, 0), "庚戌"),
            (datetime.datetime(2024, 2, 4, 12, 0, 0), "戊戌"),
        ]

        for dt, pillar in cases:
            with self.subTest(pillar=pillar):
                chart = BirthChart.from_normalized_time(dt, Gender.Male)
                self.assertEqual(str(chart.natal.day), pillar)
                self.assertEqual(chart.heuristic_analysis.geju.candidate, Geju.KUIGANG)

    def test_hard_special_geju_cases(self):
        cases = [
            ("归禄格", ("壬午", "癸卯", "甲戌", "丙寅"), Geju.GUI_LU),
            ("壬骑龙背格", ("甲辰", "癸酉", "壬辰", "甲辰"), Geju.QI_QIANG_BEI),
            ("井栏叉格", ("庚辰", "甲申", "庚子", "庚辰"), Geju.JING_LAN_CHA),
            ("六甲趋乾格", ("庚申", "丙子", "甲午", "乙亥"), Geju.LIU_JIA_QU_QIAN),
            ("六乙鼠贵格", ("庚申", "丙子", "乙卯", "丙子"), Geju.LIU_YI_SHU_GUI),
            ("六阴朝阳格", ("庚申", "丙子", "辛巳", "丁丑"), Geju.LIU_YIN_CHAO_YANG),
            ("六壬趋艮格", ("甲辰", "丙寅", "壬寅", "壬寅"), Geju.LIU_REN_QU_GEN),
            ("勾陈得位格", ("庚辰", "戊寅", "己亥", "庚午"), Geju.GOU_CHEN_DE_WEI),
            ("玄武当权格", ("辛丑", "丁酉", "壬午", "庚子"), Geju.XUAN_WU_DANG_QUAN),
        ]

        for label, pillars, expected in cases:
            with self.subTest(geju=label):
                chart = build_chart(*pillars)
                self.assertEqual(chart.heuristic_analysis.geju.candidate, expected)

    def test_missing_special_pattern_conditions(self):
        for pillars, excluded in (
            ("庚申 庚申 庚申 辛酉", Geju.GUI_LU),  # 日支临官，时支不临官
            ("壬午 癸卯 甲戌 丁卯", Geju.GUI_LU),  # 甲禄在寅
            ("庚申 癸卯 甲戌 丙寅", Geju.GUI_LU),  # 七杀透干
            ("甲子 丙寅 庚子 丁卯", Geju.JING_LAN_CHA),  # 缺申、辰
            ("庚辰 甲申 庚子 辛酉", Geju.JING_LAN_CHA),  # 申子辰全但不透三庚
            ("丁酉 庚申 庚子 庚辰", Geju.JING_LAN_CHA),  # 透丁火
            ("庚午 庚申 庚子 庚辰", Geju.JING_LAN_CHA),  # 有午火
            ("庚申 丙子 壬寅 丁卯", Geju.LIU_REN_QU_GEN),  # 壬寅日，非寅时
            ("戊午 丙辰 己未 戊子", Geju.GOU_CHEN_DE_WEI),  # 财官不得月令
        ):
            with self.subTest(pillars=pillars):
                chart = build_chart(*pillars.split())
                self.assertNotEqual(chart.heuristic_analysis.geju.candidate, excluded)

    def test_liu_ren_qu_gen_uses_hour_not_day_branch(self):
        for day, hour, day_pillar, hour_pillar, matches in (
            (8, 4, "壬寅", "壬寅", True),
            (8, 12, "壬寅", "丙午", False),
            (18, 4, "壬子", "壬寅", True),
        ):
            with self.subTest(day=day, hour=hour):
                chart = BirthChart.from_normalized_time(datetime.datetime(2024, 2, day, hour), Gender.Male)
                self.assertEqual((str(chart.pillars.day), str(chart.pillars.hour)), (day_pillar, hour_pillar))
                self.assertEqual(chart.heuristic_analysis.geju.candidate == Geju.LIU_REN_QU_GEN, matches)

    def test_ren_day_with_hai_hour_matches_guilu_before_other_candidates(self):
        for pillars in ("庚申 壬子 壬午 辛亥", "辛酉 庚申 壬子 辛亥"):
            with self.subTest(pillars=pillars):
                self.assertEqual(build_chart(*pillars.split()).heuristic_analysis.geju.candidate, Geju.GUI_LU)

    def test_zhengge_cases(self):
        cases = [
            ("正官格", ("癸亥", "辛未", "壬申", "己卯"), Geju.ZHENG_GUAN),
            ("七杀格", ("乙巳", "丙戌", "壬子", "戊申"), Geju.QI_SHA),
            ("正财格", ("己巳", "戊戌", "乙卯", "庚申"), Geju.ZHENG_CAI),
            ("偏财格", ("己巳", "甲午", "乙丑", "戊寅"), Geju.PIAN_CAI),
            ("正印格", ("乙亥", "乙卯", "丙申", "甲午"), Geju.ZHENG_YIN),
            ("偏印格", ("辛未", "丙申", "甲子", "壬寅"), Geju.PIAN_YIN),
            ("食神格", ("戊申", "甲辰", "丙寅", "壬寅"), Geju.SHI_SHEN),
            ("伤官格", ("甲子", "丁巳", "丁酉", "戊辰"), Geju.SHANG_GUAN),
            ("比肩格", ("壬辰", "己未", "己亥", "戊午"), Geju.BI_JIAN),
            ("劫财格", ("甲午", "己亥", "乙巳", "戊午"), Geju.JIE_CAI),
        ]

        for label, pillars, expected in cases:
            with self.subTest(geju=label):
                chart = build_chart(*pillars)
                self.assertEqual(chart.heuristic_analysis.geju.candidate, expected)

    def test_soft_special_and_regular_cases(self):
        cases = [
            ("两神成象格", ("庚申", "癸酉", "癸亥", "丙寅"), Geju.LIANG_SHEN_CHENG_XIANG),
            ("半壁江山格", ("辛丑", "丙辰", "庚寅", "辛丑"), Geju.BAN_BI_JIANG_SHAN),
            ("普通格局", ("壬申", "庚子", "戊午", "乙卯"), Geju.REGULAR),
        ]

        for label, pillars, expected in cases:
            with self.subTest(geju=label):
                chart = build_chart(*pillars)
                self.assertEqual(chart.heuristic_analysis.geju.candidate, expected)

    def test_zhuanwang_and_cong_cases(self):
        cases = [
            ("曲直格", ("甲寅", "甲寅", "甲寅", "乙卯"), Geju.QU_ZHI),
            ("炎上格", ("甲寅", "甲午", "丙午", "甲寅"), Geju.YAN_SHANG),
            ("稼穑格", ("戊午", "丙辰", "己未", "戊子"), Geju.JIA_SE),
            ("润下格", ("己亥", "丙子", "壬子", "癸亥"), Geju.RUN_XIA),
            ("从革格", ("壬子", "辛酉", "辛丑", "戊寅"), Geju.CONG_GE),
            ("从财格", ("己丑", "戊戌", "乙酉", "己丑"), Geju.CONG_CAI),
            ("从杀格", ("壬子", "癸亥", "丙子", "壬申"), Geju.CONG_SHA),
            ("从儿格", ("丁卯", "乙未", "癸卯", "甲寅"), Geju.CONG_ER),
            ("从强格", ("庚子", "乙酉", "壬申", "庚子"), Geju.CONG_QIANG),
        ]

        for label, pillars, expected in cases:
            with self.subTest(geju=label):
                chart = build_chart(*pillars)
                self.assertEqual(chart.heuristic_analysis.geju.candidate, expected)

    def test_huaqi_cases(self):
        cases = [
            ("化甲格", ("戊申", "己丑", "甲申", "庚戌"), Geju.HUA_JIA),
            ("化乙格", ("戊申", "癸酉", "乙未", "庚戌"), Geju.HUA_YI),
            ("化丙格", ("乙亥", "甲子", "丙子", "辛亥"), Geju.HUA_BING),
        ]

        for label, pillars, expected in cases:
            with self.subTest(geju=label):
                chart = build_chart(*pillars)
                self.assertEqual(chart.heuristic_analysis.geju.candidate, expected)

    def test_qiqiang_bei_takes_priority_over_kuigang(self):
        chart = BirthChart.from_normalized_time(datetime.datetime(2024, 9, 25, 8), Gender.Male)
        self.assertEqual(str(chart.pillars), "甲辰 癸酉 壬辰 甲辰")
        self.assertEqual(chart.heuristic_analysis.geju.candidate, Geju.QI_QIANG_BEI)

    def test_chen_month_is_not_a_resource_for_ren_water(self):
        chart = build_chart("甲辰", "庚辰", "壬辰", "壬辰")
        self.assertEqual(chart.heuristic_analysis.strength.month_ling_shishen_family, "官杀")
        self.assertEqual(chart.heuristic_analysis.geju.candidate, Geju.KUIGANG)

    def test_soft_special_is_checked_before_regular_fallback(self):
        chart = build_chart("庚申", "癸酉", "癸亥", "丙寅")
        self.assertEqual(chart.heuristic_analysis.geju.candidate, Geju.LIANG_SHEN_CHENG_XIANG)

    def test_regular_real_birth_chart_is_not_forced_to_kuigang(self):
        chart = BirthChart.from_normalized_time(datetime.datetime(2024, 1, 1, 12, 0, 0), Gender.Male)
        self.assertNotEqual(chart.heuristic_analysis.geju.candidate, Geju.KUIGANG)

    def test_invalid_ganzhi_is_rejected_before_geju_analysis(self):
        for invalid_day in ("甲卯", "戊丑", "戊未"):
            with self.subTest(day=invalid_day), self.assertRaises(ValueError):
                build_chart("庚申", "丙子", invalid_day, "丁卯")


if __name__ == "__main__":
    unittest.main()
