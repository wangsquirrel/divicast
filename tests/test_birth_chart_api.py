"""Public consumers of phase-one chart data. No use of private chart fields."""

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, asdict, replace
from datetime import UTC, datetime, timedelta, timezone
from itertools import combinations, pairwise, product

from pydantic import BaseModel, TypeAdapter, ValidationError

from divicast.birth_chart import (
    BirthChart,
    BirthChartRules,
    DayHourBasis,
    DayRollover,
    Gender,
    LifeStageMethod,
    LuckPhase,
    LuckStartMethod,
    MinggongMethod,
    MingguaMethod,
    MinorFortuneMethod,
    MonthCommanderMethod,
    PillarPosition,
    SeasonalState,
    SeasonMethod,
    TaiyuanMethod,
    TianyiMethod,
)
from divicast.birth_chart.output import StandardBirthChartOutput, to_standard_format
from divicast.birth_chart.relations import find_relations
from divicast.entities.daemon import Daemon
from divicast.entities.ganzhi import CangganType, Dizhi, Shishen, Tiangan
from divicast.entities.wuxing import Wuxing

BIRTH = datetime(1990, 8, 15, 14, 30)
TARGET = datetime(2025, 3, 4, 12)
POS = PillarPosition
CN = timezone(timedelta(hours=8))


def chart_for(birth=BIRTH, **options):
    return BirthChart.from_normalized_time(birth, Gender.Male, rules=BirthChartRules(**options))


class TestNatalDetails(unittest.TestCase):
    def test_only_natals_required(self):
        chart = chart_for()
        n = chart.natal
        self.assertEqual(str(n.pillars), "庚午 甲申 壬子 丁未")
        self.assertIs(n.day_master, Tiangan.Ren)
        self.assertEqual(n.month.main_stem.stem, Tiangan.Geng)
        self.assertEqual(n.month.main_stem.ten_god, Shishen.PianYin)
        self.assertEqual(
            [str(s) for s in (n.taiyuan, n.taixi, n.minggong, n.shengong, n.minggua)],
            ["乙亥", "丁丑", "戊寅", "庚辰", "坎"],
        )
        self.assertEqual([str(c.xun) for c in (n.year, n.month, n.day, n.hour)], ["甲子", "甲申", "甲辰", "甲辰"])
        self.assertEqual([x.visible for x in n.elements], [1, 2, 1, 2, 2])
        self.assertEqual([x.hidden_stems for x in n.elements], [1, 2, 3, 1, 2])
        self.assertEqual([x.state.value for x in n.elements], ["死", "囚", "休", "旺", "相"])
        self.assertEqual(sum(x.stems for x in n.elements), 4)
        self.assertEqual(sum(x.branches for x in n.elements), 4)
        with self.assertRaises(FrozenInstanceError):
            n.month.main_stem.role = CangganType.SECONDARY
        chart.monthzhu.canggan.clear()
        self.assertEqual(len(n.month.hidden_stems), 3)

    def test_roots_exposures_and_void_references(self):
        natal = chart_for().natal
        self.assertEqual(
            [(m.stem_position, m.branch_position, m.hidden.stem) for m in natal.exposures],
            [
                (POS.YEAR, POS.MONTH, Tiangan.Geng),
                (POS.DAY, POS.MONTH, Tiangan.Ren),
                (POS.HOUR, POS.YEAR, Tiangan.Ding),
                (POS.HOUR, POS.HOUR, Tiangan.Ding),
            ],
        )
        self.assertEqual(
            [(m.stem, m.hidden.stem) for m in natal.roots if not m.exact],
            [(Tiangan.Jia, Tiangan.Yi), (Tiangan.Ren, Tiangan.Gui)],
        )
        n = chart_for(datetime(2012, 2, 4, 18, 22, 23)).natal
        self.assertEqual(n.day.xun_void, (Dizhi.Chen, Dizhi.Si))
        self.assertEqual(n.year.xun_void, (Dizhi.Wu, Dizhi.Wei))
        self.assertEqual([(h.sources, h.target, h.matched) for h in n.void_hits], [((POS.YEAR,), POS.DAY, "未")])

    def test_independent_shensha_sources_and_legacy_deduplication(self):
        chart = chart_for()
        hits = [h for h in chart.natal.shensha if h.star == Daemon.Xuetang]
        self.assertEqual(
            [(h.target, h.sources, h.matched) for h in hits],
            [(POS.MONTH, (POS.YEAR,), "申"), (POS.MONTH, (POS.DAY,), "甲申")],
        )
        self.assertEqual(chart.monthzhu.shensha.count(Daemon.Xuetang), 1)
        sanqi = chart_for(datetime(2024, 4, 11, 8)).natal.shensha
        hits = [h for h in sanqi if h.star == Daemon.Sanqiguiren]
        self.assertEqual({h.sources for h in hits}, {(POS.YEAR, POS.MONTH, POS.HOUR)})
        self.assertEqual({h.target for h in hits}, {POS.YEAR, POS.MONTH, POS.HOUR})

    def test_tianyi_variant_changes_only_its_own_rule(self):
        first = chart_for()
        other = chart_for(tianyi=TianyiMethod.GENG_YIN_WU)

        def hits(chart, tianyi):
            return [h for h in chart.natal.shensha if (h.star == Daemon.Tianyiguiren) == tianyi]

        self.assertEqual(hits(first, False), hits(other, False))
        self.assertEqual([h.target for h in hits(first, True)], [POS.HOUR])
        self.assertEqual([h.target for h in hits(other, True)], [POS.YEAR])
        self.assertIn("天乙贵人", to_standard_format(other, TARGET).natal_chart.four_pillars.year.shensha)

    def test_life_stage_minggua_minggong_taiyuan(self):
        before_new_year = datetime(2024, 2, 7, 12)
        lunar = chart_for(before_new_year)
        lichun = chart_for(before_new_year, minggua=MingguaMethod.BAZHAI_LICHUN)
        self.assertEqual((str(lunar.natal.minggua), str(lichun.natal.minggua)), ("巽", "震"))
        disabled = chart_for(minggong=None, minggua=None)
        self.assertEqual((disabled.natal.minggong, disabled.natal.minggua), (None, None))
        self.assertEqual((disabled.minggong, disabled.minggua), ("", ""))
        self.assertIs(chart_for(minggong=MinggongMethod.MONTH_HOUR_SIMPLE).natal.minggong, Dizhi.Yin)
        original = chart_for()
        other = chart_for(life_stage=LifeStageMethod.FIVE_ELEMENTS, taiyuan=TaiyuanMethod.BEFORE_300_DAYS)
        self.assertEqual((original.taiyuan, other.taiyuan), ("乙亥", "甲戌"))
        self.assertEqual((str(original.natal.hour.self_stage), str(other.natal.hour.self_stage)), ("冠带", "衰"))
        self.assertEqual(other.natal.hour.self_stage, other.bihourzhu.zizuo)
        self.assertEqual(other.natal.hour, other.at(BIRTH).hour)
        self.assertEqual(original.pillars, other.pillars)
        # 五行法水土同生申；不改变十干法查禄神的口径。
        earth = chart_for(datetime(2024, 3, 6, 4, 30), life_stage=LifeStageMethod.FIVE_ELEMENTS)
        self.assertEqual(str(earth.at(BIRTH).month.day_master_stage), "长生")


class TestFlowDetails(unittest.TestCase):
    def test_age_labels_and_transfer_boundary_are_independent(self):
        birth = datetime(2026, 2, 4, 4, 5)
        chart = chart_for(birth)
        luck = chart.luck
        self.assertTrue(luck.forward)
        self.assertEqual(luck.selected_jie.name, "惊蛰")
        self.assertEqual(luck.selected_jie.at, datetime(2026, 3, 5, 21, 59))
        self.assertEqual(luck.start_age, 11)
        self.assertEqual(luck.start_at, datetime(2036, 1, 2, 16, 5))
        first, second = luck.major_cycles(2)
        self.assertEqual((first.number, str(first.pillar), first.year_range), (1, "辛卯", (2036, 2045)))
        self.assertEqual(first.end_at, second.start_at)
        self.assertEqual(chart.at(birth - timedelta(seconds=1)).phase, LuckPhase.BEFORE_BIRTH)
        self.assertIsNone(chart.at(birth - timedelta(seconds=1)).minor)
        before = chart.at(luck.start_at - timedelta(microseconds=1))
        self.assertIs(before.phase, LuckPhase.CHILDHOOD)
        self.assertIsNone(before.major_cycle)
        self.assertEqual(before.next_major_cycle, first)
        at = chart.at(luck.start_at)
        self.assertEqual((at.phase, at.major_cycle, at.next_major_cycle), (LuckPhase.MAJOR, first, second))
        self.assertEqual((str(at.year), str(at.minor)), ("乙卯", "丙子"))
        self.assertEqual(chart.at(first.end_at - timedelta(seconds=1)).major_cycle, first)
        self.assertEqual(chart.at(first.end_at).major_cycle, second)
        self.assertEqual(chart.at(luck.major_cycle(11).start_at).major_cycle.number, 11)
        self.assertEqual((str(luck.annual(2036).pillar), str(luck.annual(2036).minor)), ("丙辰", "丁丑"))

    def test_childhood_is_clipped_at_both_ends(self):
        birth = datetime(2026, 1, 1, 9, 30)
        for method, expected in (
            (MinorFortuneMethod.CHILD_LIMIT, ("辛巳", "庚辰")),
            (MinorFortuneMethod.HOUR_PILLAR, ("庚辰", "己卯")),
            (MinorFortuneMethod.FIXED_START, ("丙寅", "丁卯")),
        ):
            chart = chart_for(birth, minor_fortune=method)
            rows = chart.luck.childhood_years()
            self.assertEqual(rows[0].start_at, birth)
            self.assertEqual(rows[0].end_at, datetime(2026, 2, 4, 4, 2, 8))
            self.assertEqual(rows[-1].end_at, chart.luck.start_at)
            self.assertEqual(tuple(str(r.annual.minor) for r in rows[:2]), expected)
            for left, right in pairwise(rows):
                self.assertEqual(left.end_at, right.start_at)
                self.assertEqual(chart.at(right.start_at).minor, right.annual.minor)
            report = to_standard_format(chart, birth)
            self.assertEqual(report.target_flow.minor_pillar, expected[0])
            self.assertEqual(report.natal_chart.calc_rules["minor_fortune"], method.value)
            row = report.luck_cycles.major_cycles[0].annual_details[0]
            self.assertEqual(row.minor_pillar, str(chart.luck.annual(row.gregorian_year).minor))
        zero = BirthChart.from_normalized_time(datetime(2026, 2, 4, 4, 2, 8), Gender.Female)
        self.assertEqual(zero.luck.childhood_years(), ())
        self.assertIs(zero.at(zero.birth_datetime).phase, LuckPhase.MAJOR)

    def test_three_luck_start_methods(self):
        birth = datetime(2024, 3, 6, 4, 30)
        target = datetime(2034, 1, 2, 12)
        for method, start, phase in (
            (LuckStartMethod.TYME_SECONDS, datetime(2033, 12, 28, 21, 4), LuckPhase.MAJOR),
            (LuckStartMethod.LUNAR_MINUTES, datetime(2033, 12, 28, 20, 30), LuckPhase.MAJOR),
            (LuckStartMethod.TRADITIONAL_DOUBLE_HOURS, datetime(2034, 1, 6, 4, 30), LuckPhase.CHILDHOOD),
        ):
            chart = chart_for(birth, luck_start_method=method)
            self.assertEqual(chart.luck.start_at, start)
            self.assertEqual(chart.at(target).phase, phase)
            self.assertEqual(chart.luck.selected_jie.name, "清明")
            report = to_standard_format(chart, target)
            self.assertEqual(report.natal_chart.calc_rules["luck_start_method"], method.value)
            self.assertEqual(StandardBirthChartOutput.model_validate_json(report.model_dump_json()), report)

    def test_leap_day_anniversary_is_anchored_to_first_transfer(self):
        luck = replace(chart_for().luck, start_at=datetime(2000, 2, 29, 15))
        self.assertEqual(luck.major_cycle(2).start_at, datetime(2010, 2, 28, 15))
        self.assertEqual(luck.major_cycle(3).start_at, datetime(2020, 2, 29, 15))

    def test_far_future_queries_do_not_require_an_unrepresentable_next_cycle(self):
        chart = chart_for()
        when = datetime(9999, 1, 1)
        flow = chart.at(when)
        self.assertIsNone(flow.major_cycle.end_at)
        self.assertIsNone(flow.next_major_cycle)
        self.assertEqual(to_standard_format(chart, when).target_flow.year_pillar, str(flow.year))

    def test_flow_matches_natal_reference_and_month_instants(self):
        chart = chart_for()
        f = chart.at(TARGET)
        self.assertEqual(str(f.major_cycle.pillar), "丁亥")
        self.assertEqual(f.major_cycle.pillar.ten_god, Shishen.ZhengCai)
        self.assertEqual([h.ten_god for h in f.major_cycle.pillar.hidden_stems], [Shishen.BiJian, Shishen.ShiShen])
        self.assertEqual(str(f.pillars), "乙巳 戊寅 壬申 丙午")
        self.assertEqual(f.month.ten_god, Shishen.QiSha)
        months = chart.luck.flow_months(2025)
        self.assertEqual(len(months), 12)
        self.assertEqual(months[0].end.at, datetime(2025, 3, 5, 16, 7, 18))
        self.assertEqual(months[-1].start.name, "小寒")
        for m in months:
            self.assertEqual(chart.at(m.start.at).month, m.pillar)
            self.assertEqual(chart.at(m.end.at - timedelta(seconds=1)).month, m.pillar)
            self.assertNotEqual(chart.at(m.end.at).month, m.pillar)

    def test_local_and_normalized_timeline(self):
        born = datetime(2026, 2, 3, 20, 5, tzinfo=UTC)
        chart = BirthChart.from_local_time(
            born,
            Gender.Male,
            timezone="Asia/Shanghai",
            day_hour_basis=DayHourBasis.APPARENT_SOLAR,
            longitude=87.62,
        )
        self.assertEqual(chart.luck.birth_at, born)
        self.assertEqual(chart.luck.start_at, datetime(2036, 1, 2, 16, 5, tzinfo=CN))
        self.assertEqual(chart.at(born).pillars, chart.pillars)
        self.assertEqual(chart.at(born).solar_month, chart.natal.solar_month)
        self.assertEqual(chart.at(chart.luck.start_at.astimezone(UTC)).major_cycle.number, 1)
        with self.assertRaises(ValueError):
            chart.at(TARGET)
        with self.assertRaises(ValueError):
            chart_for().at(born)


class TestMonthAndSeason(unittest.TestCase):
    def test_current_qi_is_not_month_start(self):
        n = chart_for(datetime(1990, 8, 25, 14, 30)).natal
        month = n.solar_month
        self.assertEqual((month.start.name, month.current_term.name, month.end.name), ("立秋", "处暑", "白露"))
        self.assertEqual(month.start.at, datetime(1990, 8, 8, 2, 45, 32))
        self.assertEqual(month.end.at, datetime(1990, 9, 8, 5, 37, 28))
        self.assertEqual(month.elapsed + month.remaining, month.end.at - month.start.at)
        self.assertIsNone(month.commander)

    def test_commander_tables_and_exact_boundary(self):
        birth = datetime(2024, 2, 16, 12)
        a = chart_for(birth, month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI)
        b = chart_for(birth, month_commander=MonthCommanderMethod.ZI_PING_ZHEN_QUAN_PING_ZHU)
        self.assertEqual(a.pillars, b.pillars)
        self.assertEqual(a.natal.month.main_stem, b.natal.month.main_stem)
        self.assertEqual(a.natal.solar_month.commander.stems, (Tiangan.Jia,))
        self.assertEqual(b.natal.solar_month.commander.stems, (Tiangan.Bing,))
        d = datetime(2024, 2, 4, 16, 27, 7) + timedelta(days=5)
        self.assertEqual(a.at(d - timedelta(seconds=1)).solar_month.commander.name, "艮土")
        self.assertEqual(a.at(d).solar_month.commander.stems, (Tiangan.Bing,))
        self.assertEqual(a.at(d).solar_month.commander.start_at, d)
        shen = b.at(datetime(2024, 8, 10)).solar_month.commander
        self.assertEqual(shen.stems, (Tiangan.Wu, Tiangan.Ji))
        self.assertEqual(shen.element, Wuxing.Earth)
        # 人元司令不改动月支本气或旧报告的加权结果。
        self.assertEqual(to_standard_format(a, TARGET), to_standard_format(b, TARGET))

    def test_earth_period_and_historical_anomaly(self):
        chart = chart_for(season=SeasonMethod.EARTH_LAST_18_DAYS)
        end = chart.at(datetime(2024, 4, 26)).solar_month.end.at
        at = end - timedelta(days=18)
        self.assertEqual(chart.at(at - timedelta(seconds=1)).solar_month.dominant_element, Wuxing.Wood)
        self.assertEqual(chart.at(at).solar_month.state_of(Wuxing.Earth), SeasonalState.WANG)
        self.assertEqual(chart.at(end).solar_month.dominant_element, Wuxing.Fire)
        self.assertEqual(chart_for().at(at).solar_month.dominant_element, Wuxing.Wood)
        old = chart_for(datetime(1898, 9, 7, 23, 45), month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI)
        self.assertFalse(old.natal.solar_month.within_bounds)
        self.assertIsNone(old.natal.solar_month.commander)
        month = old.luck.flow_months(1898)[7]
        self.assertEqual((month.start.at.day, month.calendar_start.day), (7, 8))


class TestCrossRelations(unittest.TestCase):
    def test_each_pair_of_a_triad_and_no_duplicate_when_complete(self):
        for triad, element in (("申子辰", "水"), ("寅午戌", "火"), ("巳酉丑", "金"), ("亥卯未", "木")):
            for size in (2, 3):
                for selected in combinations(triad, size):
                    positions = (POS.YEAR, POS.MONTH, POS.FLOW_YEAR)[:size]
                    branches = {pos: Dizhi[branch] for pos, branch in zip(positions, selected, strict=True)}
                    events = find_relations({}, branches)
                    self.assertEqual(len(events), 1)
                    event = events[0]
                    self.assertEqual(str(event.element), element)
                    self.assertEqual(event.positions, positions)
                    if size == 3:
                        self.assertEqual(event.name, "地支三合")
                        self.assertIsNone(event.missing_branch)
                    else:
                        self.assertEqual(event.name, "地支半合" if triad[1] in selected else "地支拱合")
                        self.assertEqual(str(event.missing_branch), next(x for x in triad if x not in selected))

    def test_scope_and_repeated_branches(self):
        chart = chart_for()
        f = chart.at(TARGET)
        natal = (POS.YEAR, POS.MONTH, POS.DAY, POS.HOUR)
        keys = {(e.name, e.positions) for e in f.relations()}
        self.assertIn(("地支六冲", (POS.MAJOR, POS.FLOW_YEAR)), keys)
        self.assertIn(("地支三刑", (POS.MONTH, POS.FLOW_YEAR, POS.FLOW_MONTH)), keys)
        self.assertNotIn(("地支六冲", (POS.YEAR, POS.DAY)), keys)
        self.assertTrue(all(set(e.positions).difference(natal) for e in f.relations()))
        self.assertTrue(all(POS.FLOW_MONTH not in e.positions for e in f.relations(POS.FLOW_YEAR)))
        self.assertTrue(any(POS.FLOW_HOUR in e.positions for e in f.relations(POS.FLOW_HOUR)))
        self.assertEqual(chart.at(BIRTH).relations(POS.MAJOR), ())
        self.assertEqual(chart.at(BIRTH - timedelta(seconds=1)).relations(), ())
        with self.assertRaises(ValueError):
            f.relations(POS.DAY)


class TestRulesAPI(unittest.TestCase):
    def test_pydantic_consumers_can_load_partial_and_legacy_rules(self):
        class Config(BaseModel):
            rules: BirthChartRules

        adapter = TypeAdapter(BirthChartRules)
        schema = adapter.json_schema()
        self.assertFalse(schema.get("required"))
        defaults = json.loads(json.dumps(asdict(BirthChartRules())))
        self.assertEqual({k: v["default"] for k, v in schema["properties"].items()}, defaults)
        legacy = {"day_rollover": "23:00", "luck_start_method": "tyme_seconds", "minggong": None, "minggua": "bazhai"}
        for saved in ({}, {"day_rollover": "23:00"}, legacy):
            with self.subTest(saved=saved):
                expected = BirthChartRules(**saved)
                config = Config.model_validate({"rules": saved})
                for rules in (config.rules, adapter.validate_json(json.dumps(saved))):
                    self.assertEqual(rules, expected)
                    for name in defaults:
                        self.assertIs(getattr(rules, name), getattr(expected, name))
                self.assertEqual(Config.model_validate_json(config.model_dump_json()), config)
        for invalid in ({"season": None}, {"day_rollover": "noon"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                Config.model_validate({"rules": invalid})

    def test_read_only_chart_views_cannot_mix_two_charts(self):
        chart = chart_for()
        other = chart_for(datetime(2024, 3, 6, 4, 30))
        for name in ("luck", "natal"):
            with self.subTest(name=name):
                view = getattr(chart, name)
                with self.assertRaises(AttributeError):
                    setattr(chart, name, getattr(other, name))
                with self.assertRaises(AttributeError):
                    delattr(chart, name)
                self.assertIs(view, getattr(chart, name))
        flow = chart.at(TARGET)
        self.assertEqual(flow.day.ten_god, Shishen.BiJian)
        self.assertIs(flow.phase, LuckPhase.MAJOR)
        self.assertEqual(chart.natal.month.ganzhi, chart.pillars.month)
        self.assertEqual(flow.year.ganzhi, flow.pillars.year)
        self.assertEqual(str(flow.major_cycle.pillar.ganzhi), "丁亥")
        self.assertEqual(str(chart.luck.annual(2025).pillar.ganzhi), "乙巳")
        self.assertEqual(str(chart.luck.flow_months(2025)[0].pillar.ganzhi), "戊寅")
        report = to_standard_format(chart, TARGET)
        self.assertEqual(report.luck_cycles.major_cycles[0].year_range, (1998, 2007))
        self.assertEqual(report.natal_chart.four_pillars.month.pillar, "甲申")

    def test_enum_reads_and_legacy_json_round_trip(self):
        for basis in DayHourBasis:
            for argument in (basis, basis.value):
                chart = BirthChart.from_local_time(
                    BIRTH,
                    Gender.Male,
                    timezone="Asia/Shanghai",
                    day_hour_basis=argument,
                    longitude=121.47,
                )
                target = TARGET.replace(tzinfo=UTC)
                report = to_standard_format(chart, target)
                restored = StandardBirthChartOutput.model_validate_json(report.model_dump_json())
                for context in (
                    chart.time_context,
                    chart.at(target).time_context,
                    restored.personal_info.time_context,
                    restored.target_flow.time_context,
                ):
                    self.assertIs(context.day_hour_basis, basis)
                    self.assertEqual(context.day_hour_basis.value, basis.value)
                for section in ("personal_info", "target_flow"):
                    raw = report.model_dump()[section]["time_context"]["day_hour_basis"]
                    self.assertIs(type(raw), str)
                    self.assertEqual(raw, basis.value)
        for mode in ("validation", "serialization"):
            schema = StandardBirthChartOutput.model_json_schema(mode=mode)
            self.assertEqual(
                schema["$defs"]["TimeContext"]["properties"]["day_hour_basis"],
                {"type": "string", "title": "Day Hour Basis", "enum": ["civil", "apparent_solar"]},
            )

    def test_rules_restore_strings_to_enums_and_allow_replace(self):
        rules = BirthChartRules(day_rollover="23:00", minor_fortune="fixed_start", month_commander="san_ming_tong_hui")
        saved = json.loads(json.dumps(asdict(rules)))
        restored = BirthChartRules(**saved)
        for field, value in saved.items():
            self.assertEqual(getattr(restored, field).value, value)
        changed = replace(restored, day_rollover=DayRollover.MIDNIGHT, minggua=None)
        self.assertIsNone(changed.minggua)
        self.assertIs(changed.day_rollover, DayRollover.MIDNIGHT)
        self.assertIs(restored.day_rollover, DayRollover.ZI_HOUR)
        with self.assertRaises(FrozenInstanceError):
            restored.taiyuan = TaiyuanMethod.BEFORE_300_DAYS

    def test_validation_and_compatibility(self):
        rules = BirthChartRules(day_rollover="23:00", luck_start_method="traditional_double_hours")
        self.assertIs(rules.day_rollover, DayRollover.ZI_HOUR)
        self.assertIs(rules.luck_start_method, LuckStartMethod.TRADITIONAL_DOUBLE_HOURS)
        for field in (
            "day_rollover",
            "luck_start_method",
            "minggua",
            "minggong",
            "minor_fortune",
            "season",
            "life_stage",
            "taiyuan",
            "tianyi",
            "sanqi",
            "month_commander",
        ):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                BirthChartRules(**{field: "invalid"})
        chart = chart_for()
        for value in (True, "1", -1, 0, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                chart.luck.major_cycle(value)
        with self.assertRaises(ValueError):
            chart.luck.annual(1985)
        self.assertEqual(str(chart.natal.pillars), str(chart.at(BIRTH).pillars))
        record = json.loads(to_standard_format(chart, TARGET).model_dump_json())
        self.assertNotIn("month_commander", record["natal_chart"]["calc_rules"])
        self.assertNotIn("natal", record)

    def test_rules_are_isolated_across_concurrent_queries(self):
        def calculate(args):
            luck, minor, tianyi, stage = args
            chart = chart_for(luck_start_method=luck, minor_fortune=minor, tianyi=tianyi, life_stage=stage)
            return chart.natal, chart.luck.major_cycle(1), chart.at(TARGET)

        cases = list(product(LuckStartMethod, MinorFortuneMethod, TianyiMethod, LifeStageMethod))
        expected = [calculate(args) for args in cases]
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(expected, list(pool.map(calculate, cases)))
