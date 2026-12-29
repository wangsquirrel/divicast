"""Compare complete month intervals with point queries on both sides of each boundary."""

import json
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise
from unittest.mock import patch

from jsonschema import Draft202012Validator

from divicast.birth_chart import (
    BirthChart,
    BirthChartRules,
    Gender,
    JulianLeapTime,
    LuckPhase,
    LuckStartMethod,
    RelationBaseline,
)
from divicast.birth_chart import (
    PillarPosition as P,
)

BIRTH = datetime(1990, 8, 15, 14)
TICK = timedelta(microseconds=1)


class TestMonthSegments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = BirthChart.from_normalized_time(BIRTH, Gender.Male)

    def test_opt_in_and_no_implicit_full_timeline_or_scoring(self):
        chart = BirthChart.from_normalized_time(BIRTH, Gender.Male)
        with (
            patch("divicast.birth_chart.birth.analyze_chart", side_effect=AssertionError),
            patch("divicast.birth_chart.luck.dynamic_relations", side_effect=AssertionError),
        ):
            defaults = chart.report(cycle_count=3)
            self.assertIsNone(chart.luck.major_cycle(1).relations)
            self.assertTrue(all(c.relations is None for c in defaults.luck.major_cycles))
            self.assertTrue(all(m.segments is None for m in chart.luck.flow_months(1980)))
        period = chart.luck.period(2008)
        self.assertTrue(all(m.segments is None for m in period.months))
        self.assertTrue(all("segments" not in m for m in period.to_dict()["months"]))
        for call in (
            lambda: chart.luck.major_cycle(1, include_relations=1),
            lambda: chart.luck.major_cycles(1, include_relations="yes"),
            lambda: chart.luck.period(2008, include_month_relations=None),
        ):
            with self.assertRaises(TypeError):
                call()

    def test_each_major_cycle_matches_point_without_recursion(self):
        chart = self.chart
        cycles = chart.luck.major_cycles(8, include_relations=True)
        self.assertEqual(cycles, chart.report(cycle_count=8, include_cycle_relations=True).luck.major_cycles)
        for cycle in cycles:
            with self.subTest(number=cycle.number):
                self.assertEqual(cycle, chart.luck.major_cycle(cycle.number, include_relations=True))
                self.assertEqual(replace(cycle, relations=None), chart.luck.major_cycle(cycle.number))
                self.assertIs(cycle.relations.through, P.MAJOR)
                self.assertIs(cycle.relations.comparison.against, RelationBaseline.NATAL)
                self.assertEqual(cycle.relations.events, cycle.relations.direct)
                self.assertEqual(cycle.relations.background, ())
                for at in (cycle.start_at, cycle.end_at - TICK):
                    flow = chart.at(at)
                    self.assertEqual(cycle.relations, flow.relations(P.MAJOR))
                    self.assertIsNone(flow.major_cycle.relations)
                    self.assertIsNone(flow.next_major_cycle.relations)
        self.assertEqual(str(cycles[2].pillar), "丁亥")
        self.assertEqual([e.name for e in cycles[2].relations.events], ["天干五合", "地支六害", "地支拱合"])

    def check_year(self, chart, year):
        period = chart.luck.period(year, include_month_relations=True)
        simple = chart.luck.period(year)
        self.assertEqual(period.segments, simple.segments)
        self.assertEqual(tuple(replace(m, segments=None) for m in period.months), simple.months)
        self.assertEqual([m.index for m in period.months], list(range(1, 13)))
        for month in period.months:
            parts = month.segments
            self.assertEqual((parts[0].start_at, parts[-1].end_at), (month.start.at, month.end.at))
            for a, b in pairwise(parts):
                self.assertEqual(a.end_at, b.start_at)
            for part in parts:
                self.assertLess(part.start_at, part.end_at)
                self.assertIs(part.relations.through, P.FLOW_MONTH)
                for at in (part.start_at, part.end_at - TICK):
                    flow = chart.at(at)
                    self.assertEqual(flow.flow_year, year)
                    self.assertEqual(flow.month, month.pillar)
                    self.assertEqual((flow.phase, flow.major_cycle), (part.phase, part.major_cycle))
                    self.assertEqual(flow.relations(P.FLOW_MONTH), part.relations)
                    if part.phase == LuckPhase.BEFORE_BIRTH:
                        self.assertIsNone(part.relations.comparison)
                    else:
                        self.assertIs(part.relations.comparison.against, RelationBaseline.FLOW_YEAR)
        return period

    def test_birth_first_luck_and_transfer_within_a_month(self):
        for year, index, transition, phases in (
            (1990, 7, BIRTH, ("before_birth", "childhood")),
            (1998, 5, datetime(1998, 7, 3, 16, 56), ("childhood", "major")),
            (2008, 5, datetime(2008, 7, 3, 16, 56), ("major", "major")),
        ):
            with self.subTest(year=year):
                period = self.check_year(self.chart, year)
                self.assertEqual(sum(len(m.segments) for m in period.months), 13)
                left, right = period.months[index - 1].segments
                self.assertEqual((left.phase, right.phase), phases)
                self.assertEqual(left.end_at, transition)
                self.assertEqual(right.start_at, transition)
                if year == 2008:
                    self.assertEqual((str(left.major_cycle.pillar), str(right.major_cycle.pillar)), ("乙酉", "丙戌"))
                    self.assertEqual(left.start_at, datetime(2008, 6, 5, 15, 11, 44))
                    self.assertEqual(right.end_at, datetime(2008, 7, 7, 1, 26, 49))

    def test_january_transfer_is_in_the_previous_flow_year(self):
        chart = BirthChart.from_local_time(datetime(1995, 8, 15, 14, 30), Gender.Male, timezone="Asia/Shanghai")
        period = self.check_year(chart, 2027)
        month = period.months[-1]
        self.assertEqual((str(period.annual.pillar), str(month.pillar)), ("丁未", "癸丑"))
        left, right = month.segments
        self.assertEqual(right.start_at.isoformat(), "2028-01-18T19:02:00+08:00")
        self.assertEqual((str(left.major_cycle.pillar), str(right.major_cycle.pillar)), ("辛巳", "庚辰"))
        for part, name in ((left, "地支拱合"), (right, "地支六破")):
            self.assertEqual(len(part.relations.direct), 5)
            (pair,) = [e for e in part.relations.direct if e.positions == (P.MAJOR, P.FLOW_MONTH)]
            self.assertEqual(pair.name, name)

    def test_exchange_exactly_on_month_boundary_has_no_empty_segments(self):
        timeline = self.chart.luck
        boundary = timeline.flow_months(1998)[4].start.at
        # Isolate the intersection logic by placing the first transfer exactly on 芒种.
        period = replace(timeline, start_at=boundary).period(1998, include_month_relations=True)
        self.assertEqual([len(m.segments) for m in period.months], [1] * 12)
        self.assertEqual(period.months[3].segments[0].phase, LuckPhase.CHILDHOOD)
        self.assertEqual(period.months[4].segments[0].phase, LuckPhase.MAJOR)
        self.assertEqual(period.months[4].segments[0].start_at, boundary)

    def test_cutoff_to_microsecond_and_true_solar_time(self):
        for method in LuckStartMethod:
            with self.subTest(method=method):
                chart = BirthChart.from_local_time(
                    datetime(1995, 8, 15, 14, 30, 0, 123456),
                    Gender.Male,
                    timezone="America/New_York",
                    longitude=-74.0,
                    day_hour_basis="apparent_solar",
                    rules=BirthChartRules(luck_start_method=method),
                )
                transfer = chart.luck.major_cycle(2).start_at
                year = chart.at(transfer).flow_year
                period = self.check_year(chart, year)
                self.assertEqual(period.segments[1].start_at, transfer)
        birth = datetime(2026, 2, 4, 4, 1, 8, 500000)
        chart = BirthChart.from_normalized_time(
            birth, Gender.Female, rules=BirthChartRules(luck_start_method="lunar_minutes")
        )
        left, right = self.check_year(chart, 2025).months[-1].segments
        self.assertEqual((left.end_at, right.start_at), (birth, birth))
        self.assertEqual((left.phase, right.phase), (LuckPhase.BEFORE_BIRTH, LuckPhase.MAJOR))

    def test_julian_transfer_and_last_complete_year(self):
        chart = BirthChart.from_normalized_time(datetime(991, 10, 8, 12), Gender.Female)
        period = chart.luck.period(1000, include_month_relations=True)
        # 惊蛰和交首运发生在同一儒略历闰日，交运已经在第二节月内。
        left, right = period.months[1].segments
        self.assertEqual(left.start_at, period.months[0].end.at)
        self.assertIsInstance(left.start_at, JulianLeapTime)
        self.assertEqual(left.start_at.clock.isoformat(), "02:54:17")
        self.assertIsInstance(right.start_at, JulianLeapTime)
        self.assertEqual(left.end_at, right.start_at)
        self.assertEqual(right.start_at, chart.luck.start_at)
        self.assertEqual(right.phase, LuckPhase.MAJOR)
        self.assertEqual(json.loads(period.to_json())["months"][1]["segments"][1]["start_at"]["day"], 29)
        Draft202012Validator(period.json_schema()).validate(period.to_dict())
        upper = self.chart.luck.period(9998, include_month_relations=True)
        self.assertEqual(upper.months[-1].segments[-1].end_at, upper.end_at)
        self.assertIsNone(upper.segments[-1].major_cycle.end_at)
