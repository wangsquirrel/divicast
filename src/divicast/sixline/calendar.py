"""六爻的时间依据。古例可只提供月建和日柱。"""

from dataclasses import dataclass
from datetime import datetime

from tyme4py.solar import SolarTerm

from ..base.serialization import Serializable, Symbol
from ..entities.ganzhi import Dizhi, SixtyJiazi
from ..local_time import UTC8, CivilDateTime, TimeContext
from ..time_utils import current_solar_term, to_solar_time

type CastTime = datetime | TimeContext


@dataclass(frozen=True, slots=True, init=False)
class MonthDay(Serializable):
    """月建和日柱。不推断年、月干、时柱或公历日期。"""

    month_branch: Symbol[Dizhi]
    day: Symbol[SixtyJiazi]

    def __init__(self, month_branch: Dizhi | str, day: SixtyJiazi | str):
        if isinstance(month_branch, str):
            try:
                month_branch = Dizhi[month_branch]
            except KeyError as exc:
                raise ValueError("unknown month branch") from exc
        if isinstance(day, str):
            day = SixtyJiazi.parse(day)
        if not isinstance(month_branch, Dizhi) or not isinstance(day, SixtyJiazi):
            raise TypeError("expected a month branch and a sexagenary day")
        object.__setattr__(self, "month_branch", month_branch)
        object.__setattr__(self, "day", day)


@dataclass(frozen=True, slots=True)
class TermBoundary(Serializable):
    name: str
    at: CivilDateTime


@dataclass(frozen=True, slots=True)
class SolarMonth(Serializable):
    """本月起节至下月起节，左闭右开。当地时间起卦时采用带偏移量的东八区时间。"""

    start: TermBoundary
    end: TermBoundary
    current_term: TermBoundary


def solar_month(at: datetime, *, local: bool) -> SolarMonth:
    def instant(term: SolarTerm) -> TermBoundary:
        t = term.get_julian_day().get_solar_time()
        return TermBoundary(
            term.get_name(),
            datetime(
                t.get_year(),
                t.get_month(),
                t.get_day(),
                t.get_hour(),
                t.get_minute(),
                t.get_second(),
                tzinfo=UTC8 if local else None,
            ),
        )

    current = current_solar_term(to_solar_time(at))
    start = current if current.is_jie() else current.next(-1)
    return SolarMonth(instant(start), instant(start.next(2)), instant(current))
