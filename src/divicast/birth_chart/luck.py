"""选节、交运和按立春编排的小运。表内公历年编号不决定交运瞬间。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from enum import StrEnum
from typing import TYPE_CHECKING

from tyme4py.eightchar import ChildLimit, ChildLimitInfo
from tyme4py.eightchar.provider.impl import (
    DefaultChildLimitProvider,
    LunarSect1ChildLimitProvider,
    LunarSect2ChildLimitProvider,
)
from tyme4py.sixtycycle import SixtyCycleYear
from tyme4py.solar import SolarTerm, SolarTime, SolarYear

from ..entities.ganzhi import SixtyJiazi
from ..entities.misc import Gender
from ..entities.pillars import FourPillars
from .details import PillarDetails, describe
from .local_time import UTC8
from .rules import BirthChartRules, LifeStageMethod, LuckStartMethod, MinorFortuneMethod
from .terms import (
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
        method: LuckStartMethod | None,
        *,
        microsecond: int,
    ) -> LuckSchedule:
        forward = gender.yinyang == pillars.year.gan.yinyang
        jie = preceding_jie(birth.get_term())
        if forward:
            jie = jie.next(2)
        if method == LuckStartMethod.LUNAR_MINUTES:
            return cls(forward, _minute_timing(birth, jie, microsecond), jie)
        if method is None:
            # 旧构造入口仍允许外部定制起运器，无需为 ChildLimit 重新排盘或写入全局日界。
            provider = ChildLimit.provider
        else:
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
class LuckOffset:
    years: int
    months: int
    days: int
    hours: int
    minutes: int


@dataclass(frozen=True, slots=True)
class MajorCycle:
    """第 number 步为 [start_at, end_at)。表内年份和年龄为首末编号，均含端点。"""

    number: int
    pillar: PillarDetails
    start_at: CalendarTime
    end_at: CalendarTime | None
    year_range: tuple[int, int]
    age_range: tuple[int, int]


@dataclass(frozen=True, slots=True)
class FlowYear:
    year: int
    pillar: PillarDetails
    minor: PillarDetails
    table_age: int


@dataclass(frozen=True, slots=True)
class ChildhoodYear:
    annual: FlowYear
    start_at: CalendarTime
    end_at: CalendarTime


@dataclass(frozen=True, slots=True)
class FlowMonth:
    index: int
    pillar: PillarDetails
    start: TermInstant
    end: TermInstant
    calendar_start: date


def _clock_key(value: CalendarTime) -> tuple[int, int, int, time]:
    """仅比较同盘的历法钟面，均无时区或均为固定东八区。"""
    return value.year, value.month, value.day, value.timetz()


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
    start_at: CalendarTime
    start_offset: LuckOffset
    gender: Gender
    pillars: FourPillars
    rules: BirthChartRules | None = field(repr=False)

    @classmethod
    def _from_chart(cls, chart: BirthChart) -> LuckTimeline:
        schedule = chart._luck
        timing = schedule.timing
        zone = UTC8 if chart.time_context else None
        birth = chart.time_context.instant_utc.astimezone(UTC8) if chart.time_context else chart.birth_datetime
        # 分钟法折算的是整小时偏移，叠加后出生时刻的微秒保持不变。
        by_minutes = chart.rules is not None and chart.rules.luck_start_method == LuckStartMethod.LUNAR_MINUTES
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

    def _describe(self, pillar: SixtyJiazi) -> PillarDetails:
        method = self.rules.life_stage if self.rules else LifeStageMethod.TEN_STEMS
        return describe(pillar, self.pillars.day.gan, method)

    def _step(self, pillar: SixtyJiazi, step: int) -> PillarDetails:
        step = step if self.forward else -step
        return self._describe(SixtyJiazi(pillar.gan.next(step), pillar.zhi.next(step)))

    def major_cycle(self, number: int) -> MajorCycle:
        if type(number) is not int or number < 1:
            raise ValueError("major cycle number starts at 1")
        years = (number - 1) * 10
        start = _anniversary(self.start_at, years)
        age = self.start_age + years
        # 已经开始的最后一步仍能查询，超出 datetime 上界的终点不虚构时间。
        end = _anniversary(self.start_at, years + 10) if start.year + 10 <= datetime.max.year else None
        return MajorCycle(
            number,
            self._step(self.pillars.month, number),
            start,
            end,
            (start.year, start.year + 9),
            (age, age + 9),
        )

    def major_cycles(self, count: int = 10) -> tuple[MajorCycle, ...]:
        if type(count) is not int or count < 1:
            raise ValueError("count must be a positive integer")
        return tuple(self.major_cycle(i) for i in range(1, count + 1))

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
        method = self.rules.minor_fortune if self.rules else MinorFortuneMethod.CHILD_LIMIT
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
