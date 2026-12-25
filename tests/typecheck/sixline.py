"""Public six-line consumers should get typed line details without inspecting a report."""

from datetime import datetime
from typing import Any, assert_type

from divicast.entities.ganzhi import Dizhi, SixtyJiazi
from divicast.entities.wuxing import Wuxing
from divicast.sixline import (
    BranchGroup,
    BranchPoint,
    CalendarTime,
    DayRollover,
    DivinatorySymbol,
    EarthGrowthMethod,
    ElementRelation,
    JulianLeapTime,
    LineChange,
    LineInHexagram,
    MonthDay,
    SixLineReport,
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


report = record.report(yongshen=record.subject)
assert_type(report, SixLineReport)
assert_type(report.calendar.day, SixtyJiazi)
if report.calendar.solar_month is not None:
    end = report.calendar.solar_month.end.at
    assert_type(end, CalendarTime)
    if isinstance(end, JulianLeapTime):
        assert_type(end.year, int)
    else:
        assert_type(end, datetime)
assert_type(report.changes[0].transformed_point, BranchPoint)
assert_type(report.lines[1].origin.fushen, LineInHexagram | None)
assert_type(record.origin.to_dict(include={"palace"}), dict[str, Any])
assert_type(record.line(1).to_json(), str)
assert_type(report.to_dict(), dict[str, Any])
assert_type(SixLineReport.json_schema(), dict[str, Any])
if report.yongshen is not None:
    assert_type(report.yongshen.selected, BranchPoint | None)
    assert_type(report.yongshen.relations, YongshenRelations)
