"""节令、节月和分日用事。交节归属始终由本盘使用的 Tyme 决定。"""

from dataclasses import dataclass
from datetime import timedelta, timezone
from enum import StrEnum

from tyme4py.solar import SolarTerm, SolarTime

from ..entities.ganzhi import Dizhi, Tiangan
from ..entities.wuxing import Wuxing
from ..time_utils import (
    CalendarInstant,
    CalendarTime,
    JulianLeapTime,
    calendar_clock,
    calendar_datetime,
)
from .rules import MonthCommanderMethod, SeasonMethod
from .serialization import Serializable, Symbol, computed_property

__all__ = [
    "CalendarInstant",
    "CalendarTime",
    "JulianLeapTime",
    "MonthCommander",
    "SeasonalState",
    "SolarMonth",
    "TermInstant",
    "calendar_clock",
    "calendar_datetime",
    "flow_year_number",
    "preceding_jie",
    "solar_month",
    "term_instant",
]


@dataclass(frozen=True, slots=True)
class TermInstant(Serializable):
    name: str
    at: CalendarInstant


@dataclass(frozen=True, slots=True)
class MonthCommander(Serializable):
    """原表的用事段。艮土、坤土只定五行，戊己土同时保留两干。"""

    method: MonthCommanderMethod
    name: str
    element: Symbol[Wuxing]
    stems: tuple[Symbol[Tiangan], ...]
    start_at: CalendarInstant
    end_at: CalendarInstant


class SeasonalState(StrEnum):
    WANG = "旺"
    XIANG = "相"
    XIU = "休"
    QIU = "囚"
    SI = "死"


@dataclass(frozen=True, slots=True)
class SolarMonth(Serializable):
    """十二节划分的月令及查询时刻在其中的位置。end 为下月起点。"""

    start: TermInstant
    end: TermInstant
    current_term: TermInstant
    elapsed_seconds: float
    remaining_seconds: float
    commander: MonthCommander | None
    dominant_element: Symbol[Wuxing]

    @property
    def elapsed(self) -> timedelta:
        return timedelta(seconds=self.elapsed_seconds)

    @property
    def remaining(self) -> timedelta:
        return timedelta(seconds=self.remaining_seconds)

    @computed_property
    def within_bounds(self) -> bool:
        """历史历日和交节秒偶有偏差，此时不将司令强行归入某一段。"""
        return self.elapsed >= timedelta() and self.remaining > timedelta()

    def state_of(self, element: Wuxing) -> SeasonalState:
        if not isinstance(element, Wuxing):
            raise TypeError("element must be a Wuxing")
        if element == self.dominant_element:
            return SeasonalState.WANG
        if element == self.dominant_element.generate():
            return SeasonalState.XIANG
        if element.generate() == self.dominant_element:
            return SeasonalState.XIU
        if element.restrain() == self.dominant_element:
            return SeasonalState.QIU
        return SeasonalState.SI


# 寅月开始。每段给出起始整日数及原表用字，尾段延续至下一节。
# 版本、对照表与交接约定见 docs/bazi_chart_api.md。
_COMMANDERS = {
    MonthCommanderMethod.SAN_MING_TONG_HUI: (
        ((0, "艮土"), (5, "丙"), (10, "甲")),
        ((0, "甲"), (7, "乙")),
        ((0, "乙"), (7, "壬"), (12, "戊")),
        ((0, "戊"), (7, "庚"), (12, "丙")),
        ((0, "丙"), (7, "丁")),
        ((0, "丁"), (7, "甲"), (12, "己")),
        ((0, "坤土"), (5, "壬"), (10, "庚")),
        ((0, "庚"), (7, "辛")),
        ((0, "辛"), (7, "丙"), (12, "戊")),
        ((0, "戊"), (5, "甲"), (10, "壬")),
        ((0, "壬"), (7, "癸")),
        ((0, "癸"), (7, "庚"), (12, "己")),
    ),
    MonthCommanderMethod.ZI_PING_ZHEN_QUAN_PING_ZHU: (
        ((0, "戊"), (7, "丙"), (14, "甲")),
        ((0, "甲"), (10, "乙")),
        ((0, "乙"), (9, "癸"), (12, "戊")),
        ((0, "戊"), (5, "庚"), (14, "丙")),
        ((0, "丙"), (10, "己"), (19, "丁")),
        ((0, "丁"), (9, "乙"), (12, "己")),
        ((0, "戊己"), (10, "壬"), (13, "庚")),
        ((0, "庚"), (10, "辛")),
        ((0, "辛"), (9, "丁"), (12, "戊")),
        ((0, "戊"), (7, "甲"), (12, "壬")),
        ((0, "壬"), (10, "癸")),
        ((0, "癸"), (9, "辛"), (12, "己")),
    ),
}


def term_instant(term: SolarTerm, zone: timezone | None) -> TermInstant:
    return TermInstant(term.get_name(), calendar_datetime(term.get_julian_day().get_solar_time(), zone))


def preceding_jie(term: SolarTerm) -> SolarTerm:
    return term if term.is_jie() else term.next(-1)


def flow_year_number(time: SolarTime) -> int:
    day = time.get_sixty_cycle_hour().get_sixty_cycle_day()
    return int(day.get_sixty_cycle_month().get_sixty_cycle_year().get_year())


def _commander(
    method: MonthCommanderMethod,
    index: int,
    start: SolarTime,
    end: SolarTime,
    elapsed: timedelta,
    zone: timezone | None,
) -> MonthCommander:
    segments = _COMMANDERS[method][index]
    stop = end
    for offset, name in reversed(segments):
        begin = start.next(offset * 86400)
        if elapsed.days >= offset:
            stems = () if name.endswith("土") else tuple(Tiangan[char] for char in name)
            return MonthCommander(
                method,
                name,
                stems[0].wuxing if stems else Wuxing.Earth,
                stems,
                calendar_datetime(begin, zone),
                calendar_datetime(stop, zone),
            )
        if begin.is_before(end):
            stop = begin
    raise ValueError("instant precedes the first month segment")


def solar_month(
    time: SolarTime,
    branch: Dizhi,
    zone: timezone | None,
    commander: MonthCommanderMethod | None,
    season: SeasonMethod,
    *,
    microsecond: int,
) -> SolarMonth:
    term = time.get_term()
    jie = preceding_jie(term)
    next_jie = jie.next(2)
    start = jie.get_julian_day().get_solar_time()
    end = next_jie.get_julian_day().get_solar_time()
    # Tyme 时间差遵守 1582 年的历法切换，直接用 datetime 相减会多算十天。
    elapsed = timedelta(seconds=time.subtract(start), microseconds=microsecond)
    remaining = timedelta(seconds=end.subtract(time), microseconds=-microsecond)
    index = (branch.num - Dizhi.Yin.num) % 12
    dominant = (Wuxing.Wood, Wuxing.Fire, Wuxing.Metal, Wuxing.Water)[index // 3]
    if season == SeasonMethod.EARTH_LAST_18_DAYS and index % 3 == 2 and remaining <= timedelta(days=18):
        dominant = Wuxing.Earth
    segment = None
    if commander is not None and elapsed >= timedelta() and remaining > timedelta():
        segment = _commander(commander, index, start, end, elapsed, zone)
    return SolarMonth(
        TermInstant(jie.get_name(), calendar_datetime(start, zone)),
        TermInstant(next_jie.get_name(), calendar_datetime(end, zone)),
        term_instant(term, zone),
        elapsed.total_seconds(),
        remaining.total_seconds(),
        segment,
        dominant,
    )
