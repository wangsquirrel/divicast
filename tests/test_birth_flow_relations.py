"""岁运层级、整柱匹配和前后两层组合变化的回归。"""

import unittest
from collections import Counter
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta
from itertools import combinations, product

from divicast.birth_chart import (
    BirthChart,
    FlowRelations,
    Gender,
    PillarMatch,
    PillarMatchParticipant,
    PillarMatchPattern,
    RelationBaseline,
    RelationChangeKind,
    RelationPattern,
)
from divicast.birth_chart import (
    PillarPosition as P,
)
from divicast.birth_chart.relations import NATAL_POSITIONS, dynamic_relations, find_pillar_matches
from divicast.entities.ganzhi import SixtyJiazi
from divicast.entities.pillars import FourPillars
from tests.test_birth_reference_tables import CYCLE

BIRTH = datetime(1990, 8, 15, 14)
SCOPES = (P.MAJOR, P.FLOW_YEAR, P.FLOW_MONTH, P.FLOW_DAY, P.FLOW_HOUR)


def pillar(branch):
    return SixtyJiazi.parse(next(name for name in CYCLE if name[1] == branch))


class TestPillarMatches(unittest.TestCase):
    def test_every_ordered_pair_of_sixty_jiazi(self):
        # 独立核对两柱的干、支，排除只满足一项或仅五行相克的情况。
        combine = {frozenset(pair) for pair in ["甲己", "乙庚", "丙辛", "丁壬", "戊癸"]}
        harmonize = {frozenset(pair) for pair in ["子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未"]}
        clash = {frozenset(pair) for pair in ["甲庚", "乙辛", "丙壬", "丁癸"]}
        opposite = {frozenset(pair) for pair in ["子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥"]}
        counts = Counter()
        for a, b in product(CYCLE, repeat=2):
            stems, branches = frozenset((a[0], b[0])), frozenset((a[1], b[1]))
            if a == b:
                expected = PillarMatchPattern.SAME_GANZHI
            elif stems in combine and branches in harmonize:
                expected = PillarMatchPattern.STEM_BRANCH_COMBINATION
            elif stems in clash and branches in opposite:
                expected = PillarMatchPattern.STEM_BRANCH_CLASH
            else:
                expected = None
            columns = {P.MAJOR: SixtyJiazi.parse(a), P.FLOW_YEAR: SixtyJiazi.parse(b)}
            result = find_pillar_matches(columns)
            self.assertEqual(len(result), int(expected is not None), (a, b))
            if result:
                (match,) = result
                self.assertIs(match.pattern, expected)
                self.assertEqual(match.positions, (P.MAJOR, P.FLOW_YEAR))
                self.assertEqual(match.values, tuple(columns.values()))
                counts[match.name] += 1
        self.assertEqual(counts, {"干支相同": 60, "天合地合": 60, "天冲地冲": 48})

    def test_natal_and_dynamic_matches_have_distinct_owners(self):
        chart = BirthChart.from_normalized_time(datetime(1993, 8, 15, 14), Gender.Male)
        (match,) = chart.natal.pillar_matches
        self.assertEqual(
            match.to_dict(),
            {
                "pattern": "天合地合",
                "participants": [{"position": "year", "value": "癸酉"}, {"position": "day", "value": "戊辰"}],
            },
        )
        self.assertEqual(chart.report().to_dict()["natal"]["pillar_matches"], [match.to_dict()])
        self.assertNotIn(match, chart.at(datetime(2026, 6, 1)).relations().pillar_matches)

        chart = BirthChart.from_normalized_time(BIRTH, Gender.Male)
        for year, position, name in (
            (2004, P.MONTH, "干支相同"),
            (2010, P.MONTH, "天冲地冲"),
            (2015, P.YEAR, "天合地合"),
        ):
            with self.subTest(year=year):
                relations = chart.luck.period(year).segments[0].relations
                (match,) = relations.direct_matches
                self.assertEqual((match.name, match.positions), (name, (position, P.FLOW_YEAR)))

    def test_same_pair_can_combine_and_break_without_coalescing_repeated_positions(self):
        natal = FourPillars(*map(SixtyJiazi.parse, ("乙丑", "辛酉", "癸巳", "丁未")))
        major = SixtyJiazi.parse("癸巳")
        result = dynamic_relations(natal, major, SixtyJiazi.parse("戊申"), through=P.FLOW_YEAR)
        self.assertEqual(
            [(m.name, m.positions) for m in result.background_matches],
            [
                ("干支相同", (P.DAY, P.MAJOR)),
            ],
        )
        self.assertEqual([m.positions for m in result.direct_matches], [(P.DAY, P.FLOW_YEAR), (P.MAJOR, P.FLOW_YEAR)])
        for match in result.direct_matches:
            self.assertEqual(match.name, "天合地合")
            self.assertEqual(
                {r.name for r in result.direct if r.positions == match.positions}, {"天干五合", "地支六合", "地支六破"}
            )
        self.assertEqual(result.comparison.changes, ())
        same = dynamic_relations(natal, major, major, through=P.FLOW_YEAR)
        self.assertIn((P.MAJOR, P.FLOW_YEAR), [m.positions for m in same.direct_matches])

    def test_pillar_match_requires_two_actual_positions_and_matching_values(self):
        left = PillarMatchParticipant(P.YEAR, SixtyJiazi.parse("甲子"))
        right = PillarMatchParticipant(P.MAJOR, SixtyJiazi.parse("己亥"))
        with self.assertRaises(ValueError):
            PillarMatch(PillarMatchPattern.SAME_GANZHI, (left, left))
        with self.assertRaises(ValueError):
            PillarMatch(PillarMatchPattern.STEM_BRANCH_COMBINATION, (left, right))


class TestFlowRelations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = BirthChart.from_normalized_time(BIRTH, Gender.Male)

    def test_every_scope_and_partition(self):
        for dt in (datetime(1991, 7, 6), datetime(2026, 3, 10, 12)):
            flow = self.chart.at(dt)
            baseline = RelationBaseline.NATAL
            for scope in SCOPES:
                with self.subTest(dt=dt, scope=scope):
                    result = flow.relations(scope)
                    self.assertIsInstance(result, FlowRelations)
                    self.assertIs(result.through, scope)
                    self.assertEqual(self.chart.report(dt, relations_through=scope).flow.relations, result)
                    if scope == P.MAJOR and not flow.major_cycle:
                        self.assertEqual(
                            result.to_dict(),
                            {
                                "through": "major",
                                "events": [],
                                "pillar_matches": [],
                                "comparison": None,
                            },
                        )
                        continue
                    self.assertIs(result.comparison.against, baseline)
                    if scope != P.FLOW_HOUR:
                        baseline = RelationBaseline(scope.value)
                    for whole, direct, background in (
                        (result.events, result.direct, result.background),
                        (result.pillar_matches, result.direct_matches, result.background_matches),
                    ):
                        self.assertEqual(direct, tuple(e for e in whole if scope in e.positions))
                        self.assertEqual(background, tuple(e for e in whole if scope not in e.positions))
                        self.assertCountEqual(whole, direct + background)
                        self.assertFalse(set(direct) & set(background))
                        for e in whole:
                            self.assertFalse(set(e.positions).issubset(NATAL_POSITIONS))
                            self.assertFalse(set(e.positions).intersection(SCOPES[SCOPES.index(scope) + 1 :]))
                            if not flow.major_cycle:
                                self.assertNotIn(P.MAJOR, e.positions)
                    self.assertEqual(set(result.to_dict()), {"through", "events", "pillar_matches", "comparison"})
                    for change in result.comparison.changes:
                        self.assertIn(change.after, result.direct)
                        self.assertNotIn(change.before, result.events)
        for scope in SCOPES:
            value = self.chart.at(BIRTH - timedelta(microseconds=1)).relations(scope)
            self.assertEqual((value.events, value.pillar_matches, value.comparison), ((), (), None))

    def test_all_twelve_partial_groups_at_all_five_layers(self):
        for group in ("申子辰", "亥卯未", "寅午戌", "巳酉丑"):
            filler = pillar(next(branch for branch in "子卯" if branch not in group))
            for left, right in combinations(group, 2):
                (missing,) = set(group) - {left, right}
                natal = FourPillars(pillar(left), pillar(right), filler, filler)
                for i, scope in enumerate(SCOPES):
                    with self.subTest(group=group, missing=missing, scope=scope):
                        layers = [filler] * i + [pillar(missing)] + [None] * (4 - i)
                        major, year, month, day, hour = layers
                        result = dynamic_relations(natal, major, year, through=scope, month=month, day=day, hour=hour)
                        (change,) = result.comparison.changes
                        self.assertIs(change.kind, RelationChangeKind.COMPLETED)
                        self.assertEqual(change.before.name, "地支拱合" if missing == group[1] else "地支半合")
                        self.assertEqual(change.before.positions, (P.YEAR, P.MONTH))
                        self.assertEqual(str(change.before.missing_branch), missing)
                        self.assertEqual(change.after.positions, (P.YEAR, P.MONTH, scope))
                        self.assertEqual(change.after.name, "地支三合")
                        self.assertIn(change.after, result.direct)

    def test_completion_keeps_pure_natal_and_repeated_pairs(self):
        natal = FourPillars(*map(SixtyJiazi.parse, ("甲申", "丙申", "戊子", "乙未")))
        major, year = SixtyJiazi.parse("壬子"), SixtyJiazi.parse("甲辰")
        result = dynamic_relations(natal, major, year, through=P.FLOW_YEAR)
        changes = result.comparison.changes
        self.assertEqual(len(changes), 4)
        self.assertEqual({c.before.positions for c in changes}, set(product((P.YEAR, P.MONTH), (P.DAY, P.MAJOR))))
        self.assertEqual({c.after for c in changes}, {e for e in result.direct if e.name == "地支三合"})
        self.assertFalse(any(c.before in result.background for c in changes))
        # A second 辰 gives further positional triples without completing the same pairs again.
        month = dynamic_relations(natal, major, year, month=year, through=P.FLOW_MONTH)
        self.assertEqual(month.comparison.changes, ())
        self.assertEqual(sum(e.name == "地支三合" for e in month.events), 8)

    def test_completion_and_expansion_use_the_previous_layer_only(self):
        spring = self.chart.at(datetime(2026, 3, 10, 12))
        year = spring.relations(P.FLOW_YEAR)
        month = spring.relations()
        self.assertEqual((len(year.events), len(month.events), len(month.direct), len(month.background)), (7, 11, 5, 6))
        (change,) = month.comparison.changes
        self.assertEqual(change.before.positions, (P.HOUR, P.MAJOR))
        self.assertIn(change.before, year.events)
        self.assertEqual(change.after.positions, (P.HOUR, P.MAJOR, P.FLOW_MONTH))
        self.assertEqual(change.after.element, change.before.element)
        self.assertEqual(str(change.before.missing_branch), "卯")
        self.assertNotIn(change, spring.relations(P.FLOW_DAY).comparison.changes)
        june = self.chart.at(datetime(2026, 6, 20, 12)).relations()
        (expansion,) = june.comparison.changes
        self.assertIs(expansion.kind, RelationChangeKind.EXPANDED)
        self.assertEqual(expansion.before.positions, (P.YEAR, P.FLOW_YEAR))
        self.assertEqual(expansion.after.positions, (P.YEAR, P.FLOW_YEAR, P.FLOW_MONTH))
        self.assertEqual(expansion.after.pattern, RelationPattern.DIZHI_ZI_XING)
        with self.assertRaises(FrozenInstanceError):
            june.events = ()
        with self.assertRaises(ValueError):
            replace(change, kind=RelationChangeKind.EXPANDED)
        with self.assertRaises(ValueError):
            replace(month, comparison=replace(month.comparison, against=RelationBaseline.MAJOR))

    def test_self_punishment_grows_by_position_for_each_supported_branch(self):
        for branch in "辰午酉亥":
            repeat = pillar(branch)
            natal = FourPillars(repeat, repeat, repeat, repeat)
            for i, scope in enumerate(SCOPES):
                result = dynamic_relations(natal, repeat, repeat, through=scope, month=repeat, day=repeat, hour=repeat)
                (change,) = result.comparison.changes
                self.assertIs(change.kind, RelationChangeKind.EXPANDED)
                self.assertEqual(change.before.positions, NATAL_POSITIONS + SCOPES[:i])
                self.assertEqual(change.after.positions, NATAL_POSITIONS + SCOPES[: i + 1])
                self.assertEqual(len(result.direct_matches), 4 + i)
