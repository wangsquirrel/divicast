"""Downstream type checks. Use only documented imports; this module is not executed by unittest."""

from collections.abc import Mapping
from datetime import datetime
from typing import assert_type

from divicast.birth_chart import (
    BirthChart,
    BirthChartReport,
    BirthChartRules,
    BirthInfo,
    CalendarTime,
    DayHourBasis,
    DayRollover,
    FlowMonth,
    FlowRelations,
    Geju,
    Gender,
    LuckPhase,
    LuckStart,
    LuckStartMethod,
    LuckTimeline,
    MajorCycle,
    MinggongMethod,
    MingguaMethod,
    MinorFortuneMethod,
    MonthCommanderMethod,
    NatalDetails,
    PeriodDetails,
    PeriodSegment,
    PillarDetails,
    PillarMatch,
    PillarMatchParticipant,
    PillarMatchPattern,
    PillarPosition,
    Relation,
    RelationBaseline,
    RelationChange,
    RelationChangeKind,
    RelationComparison,
    RelationScope,
    TargetFlowDetails,
)
from divicast.entities.ganzhi import SixtyJiazi, Tiangan

birth = datetime(1990, 8, 15, 14, 30)
when = datetime(2025, 3, 4, 12)
rules = BirthChartRules(
    day_rollover=DayRollover.MIDNIGHT,
    luck_start_method=LuckStartMethod.LUNAR_MINUTES,
    minor_fortune=MinorFortuneMethod.HOUR_PILLAR,
    month_commander=MonthCommanderMethod.SAN_MING_TONG_HUI,
)
chart = BirthChart.from_normalized_time(birth, Gender.Male, rules=rules)
assert_type(chart, BirthChart)
assert_type(chart.natal, NatalDetails)
assert_type(chart.natal.month.ganzhi, SixtyJiazi)
assert_type(chart.luck.major_cycle(1).pillar.ganzhi, SixtyJiazi)
assert_type(chart.natal.month.main_stem.stem, Tiangan)
assert_type(chart.luck, LuckTimeline)
assert_type(chart.luck.start_at, CalendarTime)
assert_type(chart.at(chart.luck.start_at), TargetFlowDetails)
assert_type(chart.luck.major_cycles(), tuple[MajorCycle, ...])
assert_type(chart.luck.flow_months(2025), tuple[FlowMonth, ...])
flow = chart.at(when)
assert_type(flow, TargetFlowDetails)
assert_type(flow.phase, LuckPhase)
assert_type(flow.major_cycle, MajorCycle | None)
assert_type(flow.minor, PillarDetails | None)
relations = flow.relations(through=PillarPosition.FLOW_YEAR)
assert_type(relations, FlowRelations)
assert_type(relations.events, tuple[Relation, ...])
assert_type(relations.direct, tuple[Relation, ...])
assert_type(relations.background, tuple[Relation, ...])
assert_type(chart.natal.pillar_matches, tuple[PillarMatch, ...])
assert_type(relations.pillar_matches, tuple[PillarMatch, ...])
assert_type(relations.direct_matches, tuple[PillarMatch, ...])
assert_type(relations.background_matches, tuple[PillarMatch, ...])
for match in relations.pillar_matches:
    assert_type(match.pattern, PillarMatchPattern)
    assert_type(match.participants[0], PillarMatchParticipant)
    assert_type(match.values, tuple[SixtyJiazi, SixtyJiazi])
assert_type(relations.comparison, RelationComparison | None)
if relations.comparison is not None:
    assert_type(relations.comparison.against, RelationBaseline)
    for change in relations.comparison.changes:
        assert_type(change, RelationChange)
        assert_type(change.kind, RelationChangeKind)
        assert_type(change.before, Relation)
        assert_type(change.after, Relation)
assert_type(chart.luck.major_cycle(2, include_relations=True).relations, FlowRelations | None)
assert_type(chart.luck.major_cycles(3, include_relations=True), tuple[MajorCycle, ...])
months = chart.luck.period(2026, include_month_relations=True).months
assert_type(months[0].segments, tuple[PeriodSegment, ...] | None)
assert_type(
    chart.report(cycle_count=3, flow_year=2026, include_cycle_relations=True, include_month_relations=True),
    BirthChartReport,
)
scope: RelationScope = PillarPosition.FLOW_DAY
point = chart.report(when, relations_through=scope)
if point.flow is not None:
    assert_type(point.flow.relations.through, RelationScope)
assert_type(chart.heuristic_analysis.geju.candidate, Geju | None)
assert_type(chart.heuristic_analysis.geju.basis, tuple[str, ...])
assert_type(chart.heuristic_analysis.ten_god.scores, Mapping[str, float])
assert_type(chart.heuristic_analysis.ten_god.family_scores, Mapping[str, float])
assert_type(chart.report(when), BirthChartReport)
assert_type(chart.birth, BirthInfo)
assert_type(chart.luck.period(2026), PeriodDetails)
assert_type(chart.luck.start, LuckStart)
assert_type(chart.natal.month.to_json(), str)
assert_type(chart.report().to_json(indent=2), str)
legacy_strings = BirthChartRules(day_rollover="23:00", luck_start_method="traditional_double_hours")
local = BirthChart.from_local_time(
    birth,
    Gender.Female,
    timezone="Asia/Shanghai",
    day_hour_basis=DayHourBasis.CIVIL,
    rules=legacy_strings,
)
assert_type(local, BirthChart)
assert_type(legacy_strings.day_rollover, DayRollover)
assert_type(legacy_strings.luck_start_method, LuckStartMethod)
assert_type(legacy_strings.minggong, MinggongMethod | None)
assert_type(legacy_strings.minggua, MingguaMethod | None)
assert_type(BirthChartRules(minor_fortune="fixed_start").minor_fortune, MinorFortuneMethod)
assert_type(rules.minor_fortune, MinorFortuneMethod)
saved_settings: dict[str, str] = {
    "day_rollover": legacy_strings.day_rollover.value,
    "luck_start_method": rules.luck_start_method.value,
    "minor_fortune": rules.minor_fortune.value,
}
if local.time_context is not None:
    assert_type(local.time_context.day_hour_basis, DayHourBasis)
    saved_settings["day_hour_basis"] = local.time_context.day_hour_basis.value
