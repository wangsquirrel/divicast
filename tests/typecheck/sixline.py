"""Public six-line consumers should get typed line details without inspecting a report."""

from datetime import datetime
from typing import assert_type

from divicast.entities.ganzhi import Dizhi, SixtyJiazi
from divicast.entities.wuxing import Wuxing
from divicast.sixline import (
    BranchGroup,
    BranchPoint,
    DayRollover,
    DivinatorySymbol,
    EarthGrowthMethod,
    ElementRelation,
    LineChange,
    LineInHexagram,
    MonthDay,
    SixLineRules,
    TimeContext,
    YongshenRelations,
)

rules = SixLineRules(day_rollover="00:00", earth_growth="fire")
assert_type(rules.day_rollover, DayRollover)
assert_type(rules.earth_growth, EarthGrowthMethod)
at = TimeContext.from_local_time(datetime(2026, 6, 8, 23), timezone="Asia/Shanghai")
chart = DivinatorySymbol.from_hexagram("乾", moving_lines=(1,), now=at, rules=rules)
assert_type(chart.month_branch, Dizhi)
assert_type(chart.day, SixtyJiazi)
assert_type(chart.line(1).transformed, LineInHexagram | None)
assert_type(chart.changes, tuple[LineChange, ...])
assert_type(chart.changes[0].back.element, ElementRelation)
assert_type(chart.relations.groups, tuple[BranchGroup, ...])
assert_type(chart.shensha[0].hits, tuple[BranchPoint, ...])
assert_type(chart.for_yongshen(chart.subject).yuanshen.element, Wuxing)

record = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=MonthDay("卯", "丙辰"))
assert_type(record.lines[1].origin.fushen, LineInHexagram | None)
for hit in record.matching_lines(Dizhi.Mou, Dizhi.Yin):
    assert_type(record.resolve_line(hit), LineInHexagram)
    assert_type(record.for_yongshen(hit), YongshenRelations)
