"""目标时点的排盘与跨柱关系，不依赖 Pydantic 输出模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from tyme4py.solar import SolarTime

from ..entities.pillars import FourPillars
from ..time_utils import four_pillars_from_tyme
from .details import FourPillarDetails, PillarDetails, PillarGroup
from .local_time import UTC8, TimeContext, resolve_local_time
from .luck import CycleReference, LuckPhase
from .relations import FlowRelations, PillarPosition, RelationScope, dynamic_relations
from .serialization import value_config, when
from .terms import CalendarInstant, CalendarTime, JulianLeapTime, flow_year_number, solar_month

if TYPE_CHECKING:
    from .birth import BirthChart


@dataclass(frozen=True, slots=True, kw_only=True)
class FlowData(FourPillarDetails):
    __pydantic_config__ = value_config(
        when(
            "phase",
            "before_birth",
            major_cycle={"type": "null"},
            next_major_cycle={"type": "null"},
            minor={"type": "null"},
        ),
        when(
            "phase",
            "childhood",
            major_cycle={"type": "null"},
            next_major_cycle={"type": "object"},
            minor={"type": "object"},
        ),
        when("phase", "major", major_cycle={"type": "object"}, minor={"type": "object"}),
    )
    target_at: CalendarInstant
    time_context: TimeContext | None
    lunar_date: str
    flow_year: int
    phase: LuckPhase
    major_cycle: CycleReference
    next_major_cycle: CycleReference
    minor: PillarDetails | None

    def __post_init__(self) -> None:
        if any(c is not None and c.relations is not None for c in (self.major_cycle, self.next_major_cycle)):
            raise ValueError("a flow cannot embed major cycle relations")
        if (self.phase == LuckPhase.MAJOR) != (self.major_cycle is not None):
            raise ValueError("major_cycle disagrees with phase")
        if (self.phase == LuckPhase.BEFORE_BIRTH) != (self.minor is None):
            raise ValueError("minor disagrees with phase")
        if self.phase == LuckPhase.CHILDHOOD and self.next_major_cycle is None:
            raise ValueError("childhood requires the first major cycle")
        if self.phase == LuckPhase.BEFORE_BIRTH and self.next_major_cycle is not None:
            raise ValueError("no next major cycle before birth")
        if self.time_context is not None:
            if not isinstance(self.target_at, datetime):
                raise ValueError("local flow requires a datetime")
            self.time_context.check_instant(self.target_at)
        elif self.target_at.timetz().tzinfo is not None:
            raise ValueError("normalized flow must be naive")


@dataclass(frozen=True, slots=True, kw_only=True)
class TargetFlowDetails(FlowData):
    """指定时刻的盘面状态，动态关系可通过 relations 方法另查。"""

    _natal: FourPillars = field(repr=False)

    def relations(self, through: RelationScope = PillarPosition.FLOW_MONTH) -> FlowRelations:
        """返回指定层级的动态关系、整柱匹配和相对上一有效层级的组合变化。"""
        if self.phase == LuckPhase.BEFORE_BIRTH:
            return FlowRelations(through, ())
        return dynamic_relations(
            self._natal,
            self.major_cycle.pillar.ganzhi if self.major_cycle else None,
            self.year.ganzhi,
            through=through,
            month=self.month.ganzhi,
            day=self.day.ganzhi,
            hour=self.hour.ganzhi,
        )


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
    rules = chart.rules
    return TargetFlowDetails(
        target_at=target_dt,
        time_context=context,
        lunar_date=str(solar.get_lunar_hour()),
        pillars=PillarGroup.describe(pillars, chart.pillars.day.gan, rules.life_stage),
        solar_month=solar_month(
            solar,
            pillars.month.zhi,
            UTC8 if context else None,
            rules.month_commander,
            rules.season,
            microsecond=target_dt.timetz().microsecond,
        ),
        flow_year=year_number,
        phase=phase,
        major_cycle=major,
        next_major_cycle=following,
        minor=None if phase == LuckPhase.BEFORE_BIRTH else luck._minor(year_number),
        _natal=chart.pillars,
    )
