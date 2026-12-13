"""目标时点的排盘与跨柱关系，不依赖 Pydantic 输出模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from tyme4py.solar import SolarTime

from ..entities.pillars import FourPillars
from ..time_utils import four_pillars_from_tyme
from .details import FourPillarDetails, PillarDetails
from .local_time import UTC8, resolve_local_time
from .luck import LuckPhase, MajorCycle
from .relations import NATAL_POSITIONS, PillarPosition, Relation, find_relations
from .rules import BirthChartRules
from .terms import CalendarTime, JulianLeapTime, flow_year_number, solar_month

if TYPE_CHECKING:
    from .birth import BirthChart


@dataclass(frozen=True, slots=True, kw_only=True)
class TargetFlowDetails(FourPillarDetails):
    target_datetime: CalendarTime
    flow_year: int
    phase: LuckPhase
    major_cycle: MajorCycle | None
    next_major_cycle: MajorCycle | None
    minor: PillarDetails | None
    _natal: FourPillars = field(repr=False)

    def relations(self, through: PillarPosition = PillarPosition.FLOW_MONTH) -> tuple[Relation, ...]:
        """查询至指定层级，包括原局与岁运、岁运之间的关系，排除纯原局组合。"""
        through = PillarPosition(through)
        if through in NATAL_POSITIONS:
            raise ValueError("through must be MAJOR or a flow position")
        if self.phase == LuckPhase.BEFORE_BIRTH:
            return ()
        columns = dict(zip(NATAL_POSITIONS, self._natal, strict=True))
        for pos, column in (
            (PillarPosition.MAJOR, self.major_cycle.pillar if self.major_cycle else None),
            (PillarPosition.FLOW_YEAR, self.year),
            (PillarPosition.FLOW_MONTH, self.month),
            (PillarPosition.FLOW_DAY, self.day),
            (PillarPosition.FLOW_HOUR, self.hour),
        ):
            if column is not None:
                columns[pos] = column.ganzhi
            if pos == through:
                break
        events = find_relations(
            {key: col.gan for key, col in columns.items()},
            {key: col.zhi for key, col in columns.items()},
        )
        return tuple(e for e in events if any(pos not in NATAL_POSITIONS for pos in e.positions))


def calculate_flow(chart: BirthChart, target_dt: CalendarTime) -> TargetFlowDetails:
    birth_context = chart.time_context
    context = None
    if birth_context is not None:
        if not isinstance(target_dt, datetime) or target_dt.tzinfo is None:
            raise ValueError("target_dt must be aware for a local-time chart")
        context = resolve_local_time(
            target_dt,
            birth_context.timezone,
            birth_context.day_hour_basis,
            birth_context.longitude,
        )
        target_dt = context.civil_datetime
    if isinstance(target_dt, JulianLeapTime):
        clock = target_dt.clock
        if clock.tzinfo is not None:
            raise ValueError("a normalized chart requires a naive JulianLeapTime")
        solar = SolarTime.from_ymd_hms(
            target_dt.year,
            target_dt.month,
            target_dt.day,
            clock.hour,
            clock.minute,
            clock.second,
        )
    else:
        solar = chart._calendar_time(target_dt, context)
    pillars = four_pillars_from_tyme(chart._eight_char_at(solar, context))
    year_number = flow_year_number(solar)
    luck = chart.luck
    # 按实际瞬间比较。夏令时回拨的两次同名钟面仍可分处出生前后。
    phase, major, following = luck._cycle_at(context.instant_utc.astimezone(UTC8) if context else target_dt)
    rules = chart.rules or BirthChartRules()
    return TargetFlowDetails(
        target_datetime=target_dt,
        time_context=context,
        lunar_date=str(solar.get_lunar_hour()),
        pillars=pillars,
        year=luck._describe(pillars.year),
        month=luck._describe(pillars.month),
        day=luck._describe(pillars.day),
        hour=luck._describe(pillars.hour),
        solar_month=solar_month(
            solar, pillars.month.zhi, UTC8 if context else None, rules.month_commander, rules.season,
            microsecond=target_dt.timetz().microsecond,
        ),
        flow_year=year_number,
        phase=phase,
        major_cycle=major,
        next_major_cycle=following,
        minor=None if phase == LuckPhase.BEFORE_BIRTH else luck._minor(year_number),
        _natal=chart.pillars,
    )
