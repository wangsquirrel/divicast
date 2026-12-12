"""Downstream type checks. Use only documented imports; this module is not executed by unittest."""

from datetime import datetime
from typing import assert_type

from divicast.birth_chart import (
    BirthChart,
    BirthChartRules,
    DayHourBasis,
    DayRollover,
    FlowMonth,
    Gender,
    LuckPhase,
    LuckStartMethod,
    LuckTimeline,
    MajorCycle,
    MinorFortuneMethod,
    MonthCommanderMethod,
    NatalDetails,
    PillarDetails,
    PillarPosition,
    Relation,
    TargetFlowDetails,
)
from divicast.birth_chart.output import StandardBirthChartOutput, to_standard_format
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
assert_type(chart.natal.month.pillar, SixtyJiazi)
assert_type(chart.natal.month.main_stem.stem, Tiangan)
assert_type(chart.luck, LuckTimeline)
assert_type(chart.luck.major_cycles(), tuple[MajorCycle, ...])
assert_type(chart.luck.flow_months(2025), tuple[FlowMonth, ...])
flow = chart.at(when)
assert_type(flow, TargetFlowDetails)
assert_type(flow.phase, LuckPhase)
assert_type(flow.major_cycle, MajorCycle | None)
assert_type(flow.minor, PillarDetails | None)
assert_type(flow.relations(through=PillarPosition.FLOW_YEAR), tuple[Relation, ...])
assert_type(to_standard_format(chart, when), StandardBirthChartOutput)
legacy_strings = BirthChartRules(day_rollover="23:00", luck_start_method="traditional_double_hours")
local = BirthChart.from_local_time(
    birth,
    Gender.Female,
    timezone="Asia/Shanghai",
    day_hour_basis=DayHourBasis.CIVIL,
    rules=legacy_strings,
)
assert_type(local, BirthChart)
