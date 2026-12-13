"""Regress public output sets, retaining only representative birth instants."""

import unittest
from collections import defaultdict
from datetime import datetime, timedelta
from itertools import permutations, product

from divicast.birth_chart import (
    BirthChart,
    BirthChartRules,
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
)
from divicast.birth_chart.analysis_enums import Geju, Strength
from divicast.birth_chart.output import _wuxing_balance_label, to_standard_format
from divicast.birth_chart.relation_models import RelationPattern
from divicast.entities.ganzhi import CangganType, Nayin, Shishen, TwelveZhangsheng
from divicast.entities.wuxing import Wuxing
from tests.bazi_output_audit import coverage, read_cases
from tests.test_birth_reference_tables import BRANCHES, CYCLE, MONTHS, STEMS
from tests.test_birth_shensha_audit import COLUMNS, birth_samples

# Independent of the relation tables used by find_relations. Order within a pair
# or triad is irrelevant to identification, but each value must match its position.
PAIRS = {
    "天干冲": "甲庚 乙辛 丙壬 丁癸",
    "地支六冲": "子午 丑未 寅申 卯酉 辰戌 巳亥",
    "地支六害": "子未 丑午 寅巳 卯辰 申亥 酉戌",
    "地支六破": "子酉 卯午 辰丑 未戌 寅亥 巳申",
}
ELEMENT_GROUPS = {
    "天干五合": "甲己土 乙庚金 丙辛水 丁壬木 戊癸火",
    "地支六合": "子丑土 寅亥木 卯戌火 辰酉金 巳申水 午未土",
    "地支三合": "申子辰水 亥卯未木 寅午戌火 巳酉丑金",
    "地支三会": "寅卯辰木 巳午未火 申酉戌金 亥子丑水",
}
PUNISHMENTS = {
    "地支相刑": {"子卯": "无礼之刑"},
    "地支三刑": {"寅巳申": "无恩之刑", "丑戌未": "恃势之刑"},
    "地支自刑": {b * 2: "自刑" for b in "辰午酉亥"},
}
ELEMENTS = "木火土金水"
LABELS = ("明显偏弱", "偏弱", "均衡", "偏旺", "明显偏旺")
FAMILIES = {"比劫", "食伤", "财星", "官杀", "印星"}
TERMS = [
    "立春",
    "雨水",
    "惊蛰",
    "春分",
    "清明",
    "谷雨",
    "立夏",
    "小满",
    "芒种",
    "夏至",
    "小暑",
    "大暑",
    "立秋",
    "处暑",
    "白露",
    "秋分",
    "寒露",
    "霜降",
    "立冬",
    "小雪",
    "大雪",
    "冬至",
    "小寒",
    "大寒",
]


# 寅至丑，记录每段用事的干及天数。最后一段按真实的下一个交节时刻结算。
# 月支本气不能代替分日表。原文链接见 docs/bazi_output_coverage.md。
MONTH_SEGMENTS = {
    MonthCommanderMethod.SAN_MING_TONG_HUI: (
        "艮土5 丙5 甲",
        "甲7 乙",
        "乙7 壬5 戊",
        "戊7 庚5 丙",
        "丙7 丁",
        "丁7 甲5 己",
        "坤土5 壬5 庚",
        "庚7 辛",
        "辛7 丙5 戊",
        "戊5 甲5 壬",
        "壬7 癸",
        "癸7 庚5 己",
    ),
    MonthCommanderMethod.ZI_PING_ZHEN_QUAN_PING_ZHU: (
        "戊7 丙7 甲",
        "甲10 乙",
        "乙9 癸3 戊",
        "戊5 庚9 丙",
        "丙10 己9 丁",
        "丁9 乙3 己",
        "戊己10 壬3 庚",
        "庚10 辛",
        "辛9 丁3 戊",
        "戊7 甲5 壬",
        "壬10 癸",
        "癸9 辛3 己",
    ),
}

# 旺、相、休、囚、死依次对应的五行。
SEASONS = {"木": "木火水金土", "火": "火土木水金", "土": "土金火木水", "金": "金水土火木", "水": "水木金土火"}


def _signature(name, symbols, element=None, qualifier=None, missing=None):
    if name == "地支自刑":
        # Repeated positions of the same branch are a single self-punishment event.
        symbols = symbols[0] * 2
    return name, "".join(sorted(symbols)), element, qualifier, missing


def relation_cases():
    cases = {_signature(name, pair) for name, pairs in PAIRS.items() for pair in pairs.split()}
    for name, groups in ELEMENT_GROUPS.items():
        for group in groups.split():
            values, element = group[:-1], group[-1]
            cases.add(_signature(name, values, element))
            if name == "地支三合":
                for missing in values:
                    partial = "地支拱合" if missing == values[1] else "地支半合"
                    cases.add(_signature(partial, values.replace(missing, ""), element, missing=missing))
    for name, groups in PUNISHMENTS.items():
        cases.update(_signature(name, values, qualifier=q) for values, q in groups.items())
    return cases


def preference_cases():
    # Category membership follows the documented relationships; ranking is
    # separate. Cover every order, including neutral cases with only two picks.
    for i in range(5):
        same, produced, wealth, officer, resource = (ELEMENTS * 2)[i : i + 5]
        support = same + resource
        opposing = produced + wealth + officer
        for good, bad in (
            (opposing, support),
            (support, opposing),
            (produced + wealth, support),
            (support, wealth + officer),
        ):
            for a, b in product(permutations(good), permutations(bad)):
                yield "".join(a), "".join(b)


class TestAnalysisOutputs(unittest.TestCase):
    def test_reviewed_outputs_through_public_report(self):
        # Freeze observed candidates, not a claim of classical validity. The
        # optional offline audit checks the full reachable set against this CSV.
        rows = read_cases()
        strengths, roots, strongest, useful, taboo, labels = (set() for _ in range(6))
        for row in rows:
            with self.subTest(birth=row["birth"], method=row["life_stage"], expected=row["pattern"]):
                birth = datetime.fromisoformat(row["birth"])
                rules = BirthChartRules(life_stage=LifeStageMethod(row["life_stage"]))
                chart = BirthChart.from_normalized_time(birth, Gender.Male, rules=rules)
                self.assertEqual(str(chart.pillars), row["pillars"])
                report = to_standard_format(chart, birth)
                analysis = report.heuristic_analysis
                self.assertEqual(analysis.geju.geju, row["pattern"])
                self.assertEqual(chart.chart_analysis.geju.geju.value, row["pattern"])
                self.assertEqual(analysis.strength.day_master_strength, row["strength"])
                self.assertEqual(analysis.strength.day_master_root_count, int(row["root_count"]))
                self.assertEqual(len(analysis.strength.day_master_roots), int(row["root_count"]))
                self.assertEqual(analysis.strength.day_master_has_root, int(row["root_count"]) > 0)
                self.assertEqual(analysis.wuxing.strongest, row["strongest"])
                self.assertEqual(set(analysis.ten_god.ten_god_scores), set(map(str, Shishen)))
                self.assertEqual(set(analysis.ten_god.ten_god_family_scores), FAMILIES)
                f = analysis.favorability
                self.assertEqual(f.favorable_elements, list(row["favorable"]))
                self.assertEqual(f.unfavorable_elements, list(row["unfavorable"]))
                self.assertEqual(f.useful_element, row["favorable"][0])
                self.assertEqual(f.taboo_element, row["unfavorable"][0])
                # Five independently rounded percentages, each within 0.005 percentage points.
                self.assertAlmostEqual(sum(x.percentage for x in analysis.wuxing.items.values()), 100, delta=0.02501)
                self.assertAlmostEqual(
                    sum(x.score for x in analysis.wuxing.items.values()), analysis.wuxing.total_score
                )
                self.assertAlmostEqual(
                    sum(analysis.ten_god.ten_god_scores.values()), sum(analysis.ten_god.ten_god_family_scores.values())
                )
                strengths.add(analysis.strength.day_master_strength)
                roots.add(analysis.strength.day_master_root_count)
                strongest.add(analysis.wuxing.strongest)
                useful.add(f.useful_element)
                taboo.add(f.taboo_element)
                labels.update(x.balance_label for x in analysis.wuxing.items.values())
        self.assertSetEqual(strengths, set(map(str, Strength)))
        self.assertSetEqual(roots, set(range(5)))
        self.assertSetEqual(labels, set(LABELS))
        for observed in (strongest, useful, taboo):
            self.assertSetEqual(observed, set(ELEMENTS))
        observed = coverage(rows)
        for stage in LifeStageMethod:
            absent = {Geju.SHU_GUI, Geju.NO_GEJU, Geju.CONG_YIN, Geju.HUA_JI, Geju.HUA_GENG}
            if stage == LifeStageMethod.TEN_STEMS:
                absent.add(Geju.HUA_WU)
            self.assertSetEqual(
                {p for s, p in observed.patterns if s == stage}, {g.value for g in Geju if g not in absent}
            )
            self.assertSetEqual({(a, b) for s, a, b in observed.preferences if s == stage}, set(preference_cases()))

    def test_balance_thresholds(self):
        for i, boundary in enumerate((12, 16, 24, 30)):
            self.assertEqual(_wuxing_balance_label(boundary - 0.01, 100), LABELS[i])
            self.assertEqual(_wuxing_balance_label(boundary, 100), LABELS[i if boundary == 24 else i + 1])
            self.assertEqual(_wuxing_balance_label(boundary + 0.01, 100), LABELS[i + 1])


class TestPublicOutputSets(unittest.TestCase):
    def check_report_relations(self, chart):
        # Verify the actual serialized fields, including the duplicate by-pillar
        # index. Old reports don't include 半合/拱合.
        report = to_standard_format(chart, chart.birth_datetime)
        relations = report.heuristic_analysis.relations
        events = relations.events
        raw = [r for r in chart.natal.relations if r.missing_branch is None]
        self.assertEqual(len(events), len(raw))
        for row, event in zip(events, raw, strict=True):
            self.assertEqual(row.name, event.name)
            self.assertEqual([p.value for p in row.participants], list(map(str, event.values)))
            self.assertEqual(row.qualifier, str(event.qualifier) if event.qualifier else None)
            result = None
            if event.element:
                result = f"{event.element}局" if len(event.values) == 3 else f"{event.element}（成化未判定）"
            self.assertEqual(row.result, result)
        for _, pillar in relations.by_pillar:
            for entry in pillar.stem + pillar.branch:
                original = events[entry.event_index]
                self.assertEqual(
                    (entry.name, entry.result, entry.qualifier), (original.name, original.result, original.qualifier)
                )

    def test_natal_and_flow_fields(self):
        seen = defaultdict(set)
        relations = set()
        for instant, gender in birth_samples():
            chart = BirthChart.from_normalized_time(instant, gender)
            natal = chart.natal
            flow = chart.at(instant)
            for slot, col in zip(COLUMNS, (natal.year, natal.month, natal.day, natal.hour), strict=True):
                key = slot.value
                seen[key].add(str(col.ganzhi))
                seen[key + "_ten_god"].add(str(col.ten_god))
                seen[key + "_hidden"].update(str(h.ten_god) for h in col.hidden_stems)
                seen[key + "_stage"].add(str(col.day_master_stage))
                seen[key + "_self"].add(str(col.self_stage))
                seen["nayin"].add(str(col.nayin))
                seen["xun"].add(str(col.xun))
                seen["xun_void"].add("".join(map(str, col.xun_void)))
                seen["hidden"].add((str(col.zhi), tuple((str(h.stem), h.role) for h in col.hidden_stems)))
                self.assertEqual(getattr(flow, key), col)
            for key in ("taiyuan", "taixi", "minggong", "shengong", "minggua", "zodiac", "constellation"):
                seen[key].add(str(getattr(natal, key)))
            seen["current_term"].add(natal.solar_month.current_term.name)
            seen["day_master"].add(str(natal.day_master))
            seen["roots"].update((r.stem_position, r.branch_position, r.exact) for r in natal.roots)
            seen["root_roles"].update((r.hidden.role, r.exact) for r in natal.roots)
            self.assertEqual(natal.exposures, tuple(r for r in natal.roots if r.stem == r.hidden.stem))
            self.assertEqual(sum(item.visible for item in natal.elements), 8)
            self.assertEqual(
                sum(item.hidden_stems for item in natal.elements),
                sum(len(getattr(natal, slot.value).hidden_stems) for slot in COLUMNS),
            )
            seen["major"].update(str(c.pillar) for c in chart.luck.major_cycles())
            seen["minor"].add(str(flow.minor))
            seen["forward"].add(chart.luck.forward)
            seen["jie"].add(chart.luck.selected_jie.name)
            seen["family"].add(chart.chart_analysis.strength.month_ling_shishen_family)
            current = set()
            for event in natal.relations:
                values = "".join(map(str, event.values))
                if event.name == "地支自刑":
                    self.assertGreaterEqual(len(values), 2)
                    self.assertEqual(len(set(values)), 1)
                self.assertEqual(len(event.values), len(event.positions))
                for pos, value in zip(event.positions, event.values, strict=True):
                    p = getattr(natal, pos.value)
                    self.assertIn(value, (p.gan, p.zhi))
                current.add(
                    _signature(
                        event.name,
                        values,
                        str(event.element) if event.element else None,
                        str(event.qualifier) if event.qualifier else None,
                        str(event.missing_branch) if event.missing_branch else None,
                    )
                )

            # One report per newly encountered combination is sufficient here.
            if current - relations or not current and not seen["empty"]:
                self.check_report_relations(chart)
            if not current:
                seen["empty"].add(instant)
            relations.update(current)

        for slot in COLUMNS:
            key = slot.value
            gods = {"比肩"} if slot == PillarPosition.DAY else set(map(str, Shishen))
            self.assertSetEqual(seen[key + "_ten_god"], gods, key)
            self.assertSetEqual(seen[key + "_hidden"], set(map(str, Shishen)), key)
            for kind in ("_stage", "_self"):
                self.assertSetEqual(seen[key + kind], set(map(str, TwelveZhangsheng)), key)
        for key in ("year", "month", "day", "hour", "taiyuan", "taixi", "minggong", "shengong", "major", "minor"):
            self.assertSetEqual(seen[key], set(CYCLE), key)
        self.assertSetEqual(seen["day_master"], set(STEMS))
        self.assertSetEqual(seen["nayin"], set(map(str, Nayin)))
        self.assertSetEqual(seen["xun"], set(CYCLE[::10]))
        self.assertSetEqual(seen["xun_void"], {"戌亥", "申酉", "午未", "辰巳", "寅卯", "子丑"})
        roles = (CangganType.MAIN, CangganType.MIDDLE, CangganType.SECONDARY)
        hidden = (
            "癸",
            "己癸辛",
            "甲丙戊",
            "乙",
            "戊乙癸",
            "丙庚戊",
            "丁己",
            "己丁乙",
            "庚壬戊",
            "辛",
            "戊辛丁",
            "壬甲",
        )
        self.assertSetEqual(
            seen["hidden"],
            {(b, tuple(zip(stems, roles, strict=False))) for b, stems in zip(BRANCHES, hidden, strict=True)},
        )
        self.assertSetEqual(seen["zodiac"], set("鼠牛虎兔龙蛇马羊猴鸡狗猪"))
        self.assertSetEqual(
            seen["constellation"],
            {"白羊", "金牛", "双子", "巨蟹", "狮子", "处女", "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼"},
        )
        self.assertSetEqual(seen["minggua"], set("乾兑离震巽坎艮坤"))
        self.assertSetEqual(seen["current_term"], set(TERMS))
        self.assertSetEqual(seen["jie"], set(TERMS[::2]))
        self.assertSetEqual(seen["family"], FAMILIES)
        self.assertSetEqual(seen["forward"], {True, False})
        self.assertSetEqual(seen["roots"], set(product(COLUMNS, COLUMNS, (True, False))))
        self.assertSetEqual(seen["root_roles"], set(product(CangganType, (True, False))))
        self.assertSetEqual(relations, relation_cases())
        self.assertTrue(seen["empty"], "missing an empty relation list")
        self.assertSetEqual({sig[0] for sig in relations}, set(map(str, RelationPattern)))

    def test_alternative_methods_and_disabled_states(self):
        rules = BirthChartRules(
            minggong=MinggongMethod.MONTH_HOUR_SIMPLE,
            minggua=MingguaMethod.BAZHAI_LICHUN,
            taiyuan=TaiyuanMethod.BEFORE_300_DAYS,
            life_stage=LifeStageMethod.FIVE_ELEMENTS,
        )
        seen = defaultdict(set)
        for instant, gender in birth_samples():
            n = BirthChart.from_normalized_time(instant, gender, rules=rules).natal
            for name in ("minggong", "minggua", "taiyuan"):
                seen[name].add(str(getattr(n, name)))
            for slot in COLUMNS:
                column = getattr(n, slot.value)
                seen[slot, "stage"].add(str(column.day_master_stage))
                seen[slot, "self"].add(str(column.self_stage))
        for slot, kind in product(COLUMNS, ("stage", "self")):
            self.assertSetEqual(seen[slot, kind], set(map(str, TwelveZhangsheng)))
        self.assertSetEqual(seen["minggong"], set(BRANCHES))
        self.assertSetEqual(seen["minggua"], set("乾兑离震巽坎艮坤"))
        self.assertSetEqual(seen["taiyuan"], set(CYCLE))
        disabled = BirthChartRules(minggong=None, minggua=None)
        instant = datetime(2000, 1, 1)
        c = BirthChart.from_normalized_time(instant, Gender.Male, rules=disabled)
        self.assertIsNone(c.natal.minggua)
        self.assertIsNone(c.natal.minggong)
        self.assertIsNone(c.natal.solar_month.commander)
        report = to_standard_format(c, instant)
        self.assertEqual((report.natal_chart.life_trigram, report.natal_chart.life_pillar), ("", ""))

    def test_60_annual_monthly_and_minor_pillars(self):
        for gender, method in product(Gender, MinorFortuneMethod):
            chart = BirthChart.from_normalized_time(
                datetime(1984, 2, 16, 12), gender, rules=BirthChartRules(minor_fortune=method)
            )
            years = [chart.luck.annual(y) for y in range(1984, 2044)]
            self.assertEqual([str(y.pillar) for y in years], CYCLE)
            minors = [str(y.minor) for y in years]
            self.assertSetEqual(set(minors), set(CYCLE))
            step = 1 if gender == Gender.Male else -1
            if method == MinorFortuneMethod.FIXED_START:
                start = "丙寅" if gender == Gender.Male else "壬申"
            else:
                start = CYCLE[(CYCLE.index(str(chart.pillars.hour)) + step) % 60]
            self.assertEqual(minors, [CYCLE[(CYCLE.index(start) + i * step) % 60] for i in range(60)])
        timeline = BirthChart.from_normalized_time(datetime(1984, 2, 16), Gender.Male).luck
        months = [m for year in range(1984, 1989) for m in timeline.flow_months(year)]
        self.assertEqual([str(m.pillar) for m in months], CYCLE[2:] + CYCLE[:2])
        self.assertEqual([m.start.name for m in months], TERMS[::2] * 5)

    def test_fixed_minor_direction_is_independent_of_major_direction(self):
        # 乙丑年阴干，固定起法与从时柱起小运的方向相反。
        for gender, fixed in ((Gender.Male, ("丙寅", "丁卯")), (Gender.Female, ("壬申", "辛未"))):
            rules = BirthChartRules(minor_fortune=MinorFortuneMethod.FIXED_START)
            timeline = BirthChart.from_normalized_time(datetime(1985, 5, 1), gender, rules=rules).luck
            self.assertEqual(timeline.forward, gender == Gender.Female)
            self.assertEqual(tuple(str(timeline.annual(y).minor) for y in (1985, 1986)), fixed)

    def test_transfer_offset_components_and_phase(self):
        # Use an early summer jie. For a reverse-running chart, the time
        # since this jie selects the individual offset components to exercise.
        jie = datetime(2024, 7, 6, 22, 20, 3)
        for method in LuckStartMethod:
            rules = BirthChartRules(luck_start_method=method)
            ages = set()
            for i in range(30):
                y = i % 11
                m = i % 12 if y != 10 else 0
                if method == LuckStartMethod.TRADITIONAL_DOUBLE_HOURS:
                    d, h, minute = 10 * (i % 3), 0, 0
                elif method == LuckStartMethod.LUNAR_MINUTES:
                    d, h, minute = i, (i % 12) * 2, 0
                else:
                    d, h, minute = i, i % 24, i * 2
                # Three days of distance represent a 360-day nominal year.
                units = (((12 * y + m) * 30 + d) * 24 + h) * 60 + minute
                birth = jie + timedelta(seconds=units // 2)
                timeline = BirthChart.from_normalized_time(birth, Gender.Female, rules=rules).luck
                offset = timeline.start_offset
                self.assertEqual(timeline.selected_jie.at, jie)
                self.assertEqual(
                    (offset.years, offset.months, offset.days, offset.hours, offset.minutes),
                    (y, m, d, h, minute),
                    (method, birth),
                )
                ages.add(timeline.start_age)
            # A summer transfer crossing January can reach table age 12.
            late = BirthChart.from_normalized_time(datetime(1984, 8, 7, 16, 17, 52), Gender.Female, rules=rules)
            ages.add(late.luck.start_age)
            self.assertSetEqual(ages, set(range(1, 13)))
            start = late.luck.start_at
            phases = {
                late.at(when).phase for when in (late.birth_datetime - timedelta(seconds=1), late.birth_datetime, start)
            }
            self.assertSetEqual(phases, set(LuckPhase))

    def test_commander_segments_and_boundaries(self):
        self.assertSetEqual(set(MONTH_SEGMENTS), set(MonthCommanderMethod))
        for method, expected in MONTH_SEGMENTS.items():
            chart = BirthChart.from_normalized_time(
                datetime(1990, 1, 1),
                Gender.Female,
                rules=BirthChartRules(month_commander=method),
            )
            for month, branch, row in zip(chart.luck.flow_months(2024), MONTHS, expected, strict=True):
                self.assertEqual(str(month.pillar.zhi), branch)
                start = month.start.at
                for part in row.split():
                    name = part.rstrip("0123456789")
                    days = part[len(name) :]
                    end = start + timedelta(days=int(days)) if days else month.end.at
                    with self.subTest(method=method, month=branch, name=name):
                        segment = chart.at(start).solar_month.commander
                        self.assertEqual(segment.method, method)
                        self.assertEqual(segment.name, name)
                        self.assertEqual((segment.start_at, segment.end_at), (start, end))
                        self.assertGreater(end, start)
                        stems = "" if name.endswith("土") else name
                        self.assertEqual("".join(map(str, segment.stems)), stems)
                        element = ELEMENTS[STEMS.index(stems[0]) // 2] if stems else "土"
                        self.assertEqual(str(segment.element), element)
                        self.assertEqual(chart.at(end - timedelta(seconds=1)).solar_month.commander, segment)
                        self.assertNotEqual(chart.at(end).solar_month.commander, segment)
                    start = end
                self.assertEqual(start, month.end.at)

    def test_seasonal_states(self):
        for method in SeasonMethod:
            chart = BirthChart.from_normalized_time(
                datetime(1990, 1, 1),
                Gender.Female,
                rules=BirthChartRules(season=method),
            )
            for month in chart.luck.flow_months(2024):
                season = "木火金水"[(month.index - 1) // 3]
                boundary = month.end.at - timedelta(days=18)
                late = "土" if method == SeasonMethod.EARTH_LAST_18_DAYS and month.index % 3 == 0 else season
                for dt, expected in ((boundary - timedelta(seconds=1), season), (boundary, late)):
                    with self.subTest(method=method, instant=dt):
                        solar = chart.at(dt).solar_month
                        self.assertEqual(str(solar.dominant_element), expected)
                        states = {str(element): solar.state_of(element).value for element in Wuxing}
                        self.assertEqual(states, dict(zip(SEASONS[expected], "旺相休囚死", strict=True)))
                        self.assertSetEqual(set(states.values()), set(SeasonalState))
