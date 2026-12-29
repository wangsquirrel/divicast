"""选节、交运和按立春编排的小运。表内公历年编号不决定交运瞬间。"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timezone
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated

from pydantic import ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer
from tyme4py.eightchar import ChildLimitInfo
from tyme4py.eightchar.provider.impl import (
    DefaultChildLimitProvider,
    LunarSect1ChildLimitProvider,
    LunarSect2ChildLimitProvider,
)
from tyme4py.sixtycycle import SixtyCycleYear
from tyme4py.solar import SolarTerm, SolarTime, SolarYear

from ..base.serialization import optional_section
from ..entities.ganzhi import SixtyJiazi
from ..entities.misc import Gender
from ..entities.pillars import FourPillars
from .details import PillarDetails, describe
from .local_time import UTC8
from .relation_models import RelationBaseline
from .relations import FlowRelations, PillarPosition, RelationScope, dynamic_relations
from .rules import BirthChartRules, LuckStartMethod, MinorFortuneMethod
from .serialization import Serializable, value_config, when
from .terms import (
    CalendarInstant,
    CalendarTime,
    TermInstant,
    calendar_clock,
    calendar_datetime,
    flow_year_number,
    preceding_jie,
    term_instant,
)

if TYPE_CHECKING:
    from .birth import BirthChart


def _minute_timing(birth: SolarTime, jie: SolarTerm, microsecond: int) -> ChildLimitInfo:
    """按实际间隔取整分钟，折算和历法加法均由 Tyme 完成。"""
    provider = LunarSect2ChildLimitProvider()
    if microsecond:
        seconds = jie.get_julian_day().get_solar_time().subtract(birth)
        # 只有未来节距整秒钟面恰为整分钟时，舍掉出生微秒才会多算一分钟。
        # 向节令方向取整只用于求间隔，交运终点仍从原出生钟面起算。
        if seconds > 0 and seconds % 60 == 0:
            offset = provider.get_info(birth.next(1), jie)
            return provider.next(
                birth,
                offset.get_year_count(),
                offset.get_month_count(),
                offset.get_day_count(),
                offset.get_hour_count(),
                offset.get_minute_count(),
                0,
            )
    return provider.get_info(birth, jie)


@dataclass(frozen=True, slots=True)
class LuckSchedule:
    """Internal Tyme boundary. The provider belongs to this calculation only."""

    forward: bool
    timing: ChildLimitInfo
    selected_jie: SolarTerm

    @classmethod
    def calculate(
        cls,
        birth: SolarTime,
        pillars: FourPillars,
        gender: Gender,
        method: LuckStartMethod,
        *,
        microsecond: int,
    ) -> LuckSchedule:
        forward = gender.yinyang == pillars.year.gan.yinyang
        jie = preceding_jie(birth.get_term())
        if forward:
            jie = jie.next(2)
        if method == LuckStartMethod.LUNAR_MINUTES:
            return cls(forward, _minute_timing(birth, jie, microsecond), jie)
        provider = {
            LuckStartMethod.TYME_SECONDS: DefaultChildLimitProvider,
            LuckStartMethod.TRADITIONAL_DOUBLE_HOURS: LunarSect1ChildLimitProvider,
        }[method]()
        return cls(forward, provider.get_info(birth, jie), jie)


class LuckPhase(StrEnum):
    BEFORE_BIRTH = "before_birth"
    CHILDHOOD = "childhood"
    MAJOR = "major"


@dataclass(frozen=True, slots=True)
class LuckOffset(Serializable):
    years: int
    months: int
    days: int
    hours: int
    minutes: int


def _relation_scope_schema(through: RelationScope) -> dict:
    fields = {"through": {"const": through.value}}
    if through == PillarPosition.MAJOR:
        fields["comparison"] = {"type": "object"}
    return {"properties": {"relations": {"properties": fields}}}


@dataclass(frozen=True, slots=True)
class MajorCycle(Serializable):
    """第 number 步为 [start_at, end_at)。表内年份和年龄为首末编号，均含端点。"""

    __pydantic_config__ = ConfigDict(
        extra="forbid",
        json_schema_extra={"allOf": [_relation_scope_schema(PillarPosition.MAJOR)]},
    )
    number: Annotated[int, Field(ge=1)]
    pillar: PillarDetails
    start_at: CalendarInstant
    end_at: CalendarInstant | None
    year_range: tuple[int, int]
    age_range: tuple[int, int]
    relations: Annotated[FlowRelations | None, Field(json_schema_extra=optional_section)] = None

    def __post_init__(self) -> None:
        if self.relations is not None and (
            self.relations.through != PillarPosition.MAJOR or self.relations.comparison is None
        ):
            raise ValueError("major cycle relations must compare the active major cycle with the natal chart")

    @model_serializer(mode="wrap")
    def _omit_unrequested(self, handler: SerializerFunctionWrapHandler):
        result = handler(self)
        if self.relations is None:
            result.pop("relations", None)
        return result


# 时点和分段内的大运只描述该步本身，动态关系由上层计算。
CycleReference = Annotated[
    MajorCycle | None, Field(json_schema_extra={"not": {"type": "object", "required": ["relations"]}})
]


@dataclass(frozen=True, slots=True)
class FlowYear(Serializable):
    """按立春年编号的流年柱、小运与表龄。出生当年的小运只在出生后生效。"""

    year: int
    pillar: PillarDetails
    minor: PillarDetails
    table_age: int


@dataclass(frozen=True, slots=True)
class ChildhoodYear(Serializable):
    """出生至首运间按立春切分的一个区间。"""

    annual: FlowYear
    start_at: CalendarInstant
    end_at: CalendarInstant


@dataclass(frozen=True, slots=True)
class LuckStart(Serializable):
    """起运顺逆、所选节令、折算间隔、实际交首运时刻与表龄。"""

    forward: bool
    birth_flow_year: int
    selected_jie: TermInstant
    start_offset: LuckOffset
    start_at: CalendarInstant
    start_age: int


def _segment_phase(phase: LuckPhase) -> dict:
    if phase == LuckPhase.BEFORE_BIRTH:
        return when(
            "phase",
            phase.value,
            major_cycle={"type": "null"},
            relations={"properties": {"comparison": {"type": "null"}}},
        )
    # 童限的流年直接与原局比较。流月的上一层固定为流年。
    baseline = RelationBaseline.MAJOR if phase == LuckPhase.MAJOR else RelationBaseline.NATAL
    return when(
        "phase",
        phase.value,
        major_cycle={"type": "object" if phase == LuckPhase.MAJOR else "null"},
        relations={
            "properties": {"comparison": {"type": "object"}},
            "allOf": [when("through", "flow_year", comparison={"properties": {"against": {"const": baseline.value}}})],
        },
    )


@dataclass(frozen=True, slots=True)
class PeriodSegment(Serializable):
    """左闭右开的流年或节月分段，major_cycle 保留该步大运的真实交运边界。"""

    __pydantic_config__ = value_config(
        *(_segment_phase(phase) for phase in LuckPhase),
        {"properties": {"relations": {"properties": {"through": {"enum": ["flow_year", "flow_month"]}}}}},
    )
    start_at: CalendarInstant
    end_at: CalendarInstant
    phase: LuckPhase
    major_cycle: CycleReference
    relations: FlowRelations

    def __post_init__(self) -> None:
        if (self.phase == LuckPhase.MAJOR) != (self.major_cycle is not None):
            raise ValueError("major_cycle disagrees with phase")
        if self.major_cycle is not None and self.major_cycle.relations is not None:
            raise ValueError("a segment cannot embed major cycle relations")
        if self.relations.through not in (PillarPosition.FLOW_YEAR, PillarPosition.FLOW_MONTH):
            raise ValueError("segment relations must stop at flow_year or flow_month")
        if (self.phase == LuckPhase.BEFORE_BIRTH) != (self.relations.comparison is None):
            raise ValueError("only a segment before birth has no comparison")
        if self.relations.through == PillarPosition.FLOW_YEAR and self.relations.comparison is not None:
            baseline = RelationBaseline.MAJOR if self.major_cycle else RelationBaseline.NATAL
            if self.relations.comparison.against != baseline:
                raise ValueError("flow year baseline disagrees with the active major cycle")


def _segment_scope(through: RelationScope) -> dict:
    return {"properties": {"segments": {"items": _relation_scope_schema(through)}}}


@dataclass(frozen=True, slots=True)
class FlowMonth(Serializable):
    """十二节月之一。按 start.at 至 end.at 判断归属，calendar_start 是历日。"""

    __pydantic_config__ = ConfigDict(
        extra="forbid", json_schema_extra={"allOf": [_segment_scope(PillarPosition.FLOW_MONTH)]}
    )
    index: Annotated[int, Field(ge=1, le=12)]
    pillar: PillarDetails
    start: TermInstant
    end: TermInstant
    calendar_start: date
    segments: Annotated[
        Annotated[tuple[PeriodSegment, ...], Field(min_length=1)] | None,
        Field(json_schema_extra=optional_section),
    ] = None

    def __post_init__(self) -> None:
        if self.segments is not None:
            _check_segments(self.segments, self.start.at, self.end.at, PillarPosition.FLOW_MONTH)

    @model_serializer(mode="wrap")
    def _omit_unrequested(self, handler: SerializerFunctionWrapHandler):
        result = handler(self)
        if self.segments is None:
            result.pop("segments", None)
        return result


@dataclass(frozen=True, slots=True)
class PeriodDetails(Serializable):
    """从本年立春到下年立春的全年排盘，按出生和交运时刻分段，并列十二流月。"""

    __pydantic_config__ = value_config(_segment_scope(PillarPosition.FLOW_YEAR))
    annual: FlowYear
    start_at: CalendarInstant
    end_at: CalendarInstant
    segments: Annotated[tuple[PeriodSegment, ...], Field(min_length=1)]
    months: Annotated[tuple[FlowMonth, ...], Field(min_length=12, max_length=12)]

    def __post_init__(self) -> None:
        _check_segments(self.segments, self.start_at, self.end_at, PillarPosition.FLOW_YEAR)


def _clock_key(value: CalendarTime) -> tuple[int, int, int, time]:
    """仅比较同盘的历法钟面，均无时区或均为固定东八区。"""
    return value.year, value.month, value.day, value.timetz()


def _check_segments(
    segments: tuple[PeriodSegment, ...], start: CalendarTime, end: CalendarTime, through: RelationScope
) -> None:
    left = start
    for segment in segments:
        if segment.relations.through != through:
            raise ValueError(f"expected relations through {through}")
        if segment.start_at != left or _clock_key(segment.end_at) <= _clock_key(left):
            raise ValueError("segments must be contiguous and nonempty")
        left = segment.end_at
    if not segments or left != end:
        raise ValueError("segments must cover the entire period")


def _anniversary(first: CalendarTime, years: int) -> CalendarTime:
    if years == 0:
        return first
    year = first.year + years
    if year > datetime.max.year:
        raise ValueError("major cycle extends beyond datetime year 9999")
    # 始终以首次交运为基准。2 月 29 日在平年取 2 月末，之后的闰年仍取 29 日。
    _, month, day, clock = _clock_key(first)
    if month == 2 and day == 29 and not SolarYear.from_year(year).is_leap():
        day = 28
    # 改历缺失的周年顺延到首个有效历日，保留钟点，不移动后续周年。
    if year == 1582 and month == 10 and 5 <= day <= 14:
        day = 15
    return calendar_clock(year, month, day, clock)


@dataclass(frozen=True, slots=True, kw_only=True)
class LuckTimeline:
    """按需查询运表。year 参数表示立春所在公历年。"""

    birth_at: datetime
    birth_flow_year: int
    forward: bool
    selected_jie: TermInstant
    start_at: CalendarInstant
    start_offset: LuckOffset
    gender: Gender
    pillars: FourPillars
    rules: BirthChartRules = field(repr=False)

    @classmethod
    def _from_chart(cls, chart: BirthChart) -> LuckTimeline:
        schedule = LuckSchedule.calculate(
            chart._solar_time,
            chart.pillars,
            chart.gender,
            chart.rules.luck_start_method,
            microsecond=chart.birth_datetime.microsecond,
        )
        timing = schedule.timing
        zone = UTC8 if chart.time_context else None
        birth = chart.time_context.calendar_at if chart.time_context else chart.birth_datetime
        # 分钟法折算的是整小时偏移，叠加后出生时刻的微秒保持不变。
        by_minutes = chart.rules.luck_start_method == LuckStartMethod.LUNAR_MINUTES
        start = calendar_datetime(timing.get_end_time(), zone, microsecond=birth.microsecond if by_minutes else 0)
        # 其他折算法的零间隔也从实际出生瞬间起算。
        if start == birth.replace(microsecond=0):
            start = birth
        return cls(
            birth_at=birth,
            birth_flow_year=flow_year_number(chart._solar_time),
            forward=schedule.forward,
            selected_jie=term_instant(schedule.selected_jie, zone),
            start_at=start,
            start_offset=LuckOffset(
                timing.get_year_count(),
                timing.get_month_count(),
                timing.get_day_count(),
                timing.get_hour_count(),
                timing.get_minute_count(),
            ),
            gender=chart.gender,
            pillars=chart.pillars,
            rules=chart.rules,
        )

    @property
    def start_age(self) -> int:
        """表龄。实际折算间隔见 start_offset。"""
        return self.start_at.year - self.birth_at.year + 1

    @property
    def start(self) -> LuckStart:
        return LuckStart(
            self.forward, self.birth_flow_year, self.selected_jie, self.start_offset, self.start_at, self.start_age
        )

    def _describe(self, pillar: SixtyJiazi) -> PillarDetails:
        return describe(pillar, self.pillars.day.gan, self.rules.life_stage)

    def _step(self, pillar: SixtyJiazi, step: int) -> PillarDetails:
        step = step if self.forward else -step
        return self._describe(SixtyJiazi(pillar.gan.next(step), pillar.zhi.next(step)))

    def major_cycle(self, number: int, *, include_relations: bool = False) -> MajorCycle:
        if type(number) is not int or number < 1:
            raise ValueError("major cycle number starts at 1")
        if type(include_relations) is not bool:
            raise TypeError("include_relations must be a bool")
        years = (number - 1) * 10
        start = _anniversary(self.start_at, years)
        age = self.start_age + years
        # 已经开始的最后一步仍能查询，超出 datetime 上界的终点不虚构时间。
        end = _anniversary(self.start_at, years + 10) if start.year + 10 <= datetime.max.year else None
        pillar = self._step(self.pillars.month, number)
        relations = (
            dynamic_relations(self.pillars, pillar.ganzhi, through=PillarPosition.MAJOR) if include_relations else None
        )
        return MajorCycle(
            number,
            pillar,
            start,
            end,
            (start.year, start.year + 9),
            (age, age + 9),
            relations,
        )

    def major_cycles(self, count: int = 10, *, include_relations: bool = False) -> tuple[MajorCycle, ...]:
        if type(count) is not int or count < 1:
            raise ValueError("count must be a positive integer")
        return tuple(self.major_cycle(i, include_relations=include_relations) for i in range(1, count + 1))

    def _cycle_at(self, instant: CalendarTime) -> tuple[LuckPhase, MajorCycle | None, MajorCycle | None]:
        if _clock_key(instant) < _clock_key(self.birth_at):
            return LuckPhase.BEFORE_BIRTH, None, None
        if _clock_key(instant) < _clock_key(self.start_at):
            return LuckPhase.CHILDHOOD, None, self.major_cycle(1)
        index = (instant.year - self.start_at.year) // 10
        if _clock_key(instant) < _clock_key(_anniversary(self.start_at, 10 * index)):
            index -= 1
        current = self.major_cycle(index + 1)
        following = self.major_cycle(index + 2) if current.end_at is not None else None
        return LuckPhase.MAJOR, current, following

    def _minor(self, year: int) -> PillarDetails:
        method = self.rules.minor_fortune
        if method == MinorFortuneMethod.CHILD_LIMIT:
            return self._step(self.pillars.hour, year - self.birth_at.year + 1)
        elapsed = year - self.birth_flow_year
        if method == MinorFortuneMethod.HOUR_PILLAR:
            return self._step(self.pillars.hour, elapsed + 1)
        # 男从丙寅顺行，女从壬申逆行，独立于大运顺逆。
        start = SixtyJiazi.parse("丙寅" if self.gender == Gender.Male else "壬申")
        delta = elapsed if self.gender == Gender.Male else -elapsed
        return self._describe(SixtyJiazi(start.gan.next(delta), start.zhi.next(delta)))

    def annual(self, year: int) -> FlowYear:
        """按立春年份查年柱、小运。出生前的整个流年不排小运。"""
        if type(year) is not int or not self.birth_flow_year <= year <= datetime.max.year:
            raise ValueError("year must be between birth_flow_year and 9999")
        pillar = SixtyCycleYear.from_year(year).get_sixty_cycle().get_name()
        return FlowYear(
            year, self._describe(SixtyJiazi.parse(pillar)), self._minor(year), year - self.birth_at.year + 1
        )

    def childhood_years(self) -> tuple[ChildhoodYear, ...]:
        """出生到交首运按立春分段。恰在出生时交运返回空序列。"""
        result = []
        start: CalendarTime = self.birth_at
        year = self.birth_flow_year
        while _clock_key(start) < _clock_key(self.start_at):
            end = self.start_at
            if year < self.start_at.year:
                boundary = term_instant(SolarTerm.from_name(year + 1, "立春"), self._zone).at
                end = min(boundary, self.start_at, key=_clock_key)
            if _clock_key(end) > _clock_key(start):
                result.append(ChildhoodYear(self.annual(year), start, end))
                start = end
            year += 1
        return tuple(result)

    @property
    def _zone(self) -> timezone | None:
        return UTC8 if self.birth_at.tzinfo else None

    def flow_months(self, year: int) -> tuple[FlowMonth, ...]:
        """从本年立春到下一年立春。公历月首日另外按 Tyme 日历提供。"""
        if type(year) is not int or not 1 <= year < datetime.max.year:
            raise ValueError("flow months require a year between 1 and 9998")
        first = SolarTerm.from_name(year, "立春")
        start = term_instant(first, self._zone)
        results = []
        for index, month in enumerate(SixtyCycleYear.from_year(year).get_months(), start=1):
            end = term_instant(first.next(index * 2), self._zone)
            calendar_day = month.get_first_day().get_solar_day()
            results.append(
                FlowMonth(
                    index,
                    self._describe(SixtyJiazi.parse(month.get_sixty_cycle().get_name())),
                    start,
                    end,
                    date(calendar_day.get_year(), calendar_day.get_month(), calendar_day.get_day()),
                )
            )
            start = end
        return tuple(results)

    def period(self, year: int, *, include_month_relations: bool = False) -> PeriodDetails:
        """按立春取全年，按出生、交运时刻分段。按需将分段与每个节月取交集。"""
        if type(year) is not int or not max(1, self.birth_flow_year) <= year < datetime.max.year:
            raise ValueError("flow_year must be between max(1, birth_flow_year) and 9998")
        if type(include_month_relations) is not bool:
            raise TypeError("include_month_relations must be a bool")
        annual = self.annual(year)
        months = self.flow_months(year)
        begin, end = months[0].start.at, months[-1].end.at
        segments = []
        left = begin
        while _clock_key(left) < _clock_key(end):
            phase, active, _ = self._cycle_at(left)
            if phase == LuckPhase.BEFORE_BIRTH:
                boundary: CalendarTime | None = self.birth_at
            else:
                boundary = active.end_at if active else self.start_at
            right = min(boundary, end, key=_clock_key) if boundary is not None else end
            segments.append(self._segment(left, right, phase, active, annual))
            left = right
        if include_month_relations:
            months = tuple(self._with_segments(month, annual, segments) for month in months)
        return PeriodDetails(annual, begin, end, tuple(segments), months)

    def _segment(
        self,
        left: CalendarTime,
        right: CalendarTime,
        phase: LuckPhase,
        active: MajorCycle | None,
        annual: FlowYear,
        month: FlowMonth | None = None,
    ) -> PeriodSegment:
        through: RelationScope = PillarPosition.FLOW_MONTH if month else PillarPosition.FLOW_YEAR
        if phase == LuckPhase.BEFORE_BIRTH:
            relations = FlowRelations(through, ())
        else:
            relations = dynamic_relations(
                self.pillars,
                active.pillar.ganzhi if active else None,
                annual.pillar.ganzhi,
                through=through,
                month=month.pillar.ganzhi if month else None,
            )
        return PeriodSegment(left, right, phase, active, relations)

    def _with_segments(self, month: FlowMonth, annual: FlowYear, segments: list[PeriodSegment]) -> FlowMonth:
        parts = []
        for segment in segments:
            left = max(month.start.at, segment.start_at, key=_clock_key)
            right = min(month.end.at, segment.end_at, key=_clock_key)
            if _clock_key(left) < _clock_key(right):
                parts.append(self._segment(left, right, segment.phase, segment.major_cycle, annual, month))
        return replace(month, segments=tuple(parts))
