from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime, time, timezone
from typing import Annotated, Any, Literal, TypedDict, cast

from pydantic import (
    ConfigDict,
    PlainSerializer,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    WrapSerializer,
    model_serializer,
    model_validator,
)
from pydantic_core import to_jsonable_python
from tyme4py import eightchar, solar  # type: ignore
from tyme4py.eightchar.provider import EightCharProvider
from tyme4py.eightchar.provider.impl import (
    DefaultEightCharProvider,
    LunarSect2EightCharProvider,
)

from divicast.base.serialization import Serializable, serialize_union_member
from divicast.entities.ganzhi import Dizhi, SixtyJiazi
from divicast.entities.pillars import FourPillars
from divicast.entities.protocols import HasGanzhi
from divicast.local_time import CivilDateTime

ZiHourRule = Literal["default_next_day", "lunar_sect2_day_same"]
TimeBasis = Literal["caller_normalized_naive", "system_clock_utc8"]
_EIGHT_CHAR_PROVIDERS = {
    "default_next_day": DefaultEightCharProvider,
    "lunar_sect2_day_same": LunarSect2EightCharProvider,
}
_CALENDAR_RULE_FIELDS = ("solar_terms", "year_boundary", "month_boundary", "day_boundary", "zi_hour")


class CalendarRules(TypedDict):
    zi_hour: ZiHourRule


def normalize_calc_rules(calc_rules: Mapping[str, str] | None = None) -> CalendarRules:
    """Copy and validate per-call rules, without reading or changing a global provider."""
    if calc_rules is not None and not isinstance(calc_rules, Mapping):
        raise ValueError("calc_rules must be a mapping")
    rules = dict(calc_rules) if calc_rules is not None else {}
    if rules.keys() - {"zi_hour"}:
        raise ValueError("the only supported calendar rule is 'zi_hour'")
    rule = rules.get("zi_hour", "default_next_day")
    if not isinstance(rule, str) or rule not in _EIGHT_CHAR_PROVIDERS:
        raise ValueError("zi_hour must be 'default_next_day' or 'lunar_sect2_day_same'")
    return {"zi_hour": cast(ZiHourRule, rule)}


def _calendar_schema(schema: dict[str, Any]) -> None:
    # Older Pydantic releases omit the dataclass docstring here. Keep the legacy contract stable.
    schema.pop("description", None)
    # A rule with an unknown default for supplied pillars has no universal JSON default.
    for name in _CALENDAR_RULE_FIELDS:
        schema["properties"][name].pop("default", None)


@dataclass(frozen=True)
class CalendarConvention:
    """Actual per-call calendar conventions; unknown rules remain absent for supplied pillars."""

    __pydantic_config__ = ConfigDict(json_schema_extra=_calendar_schema)

    time_basis: TimeBasis = field(
        default="caller_normalized_naive",
        metadata={
            "description": (
                "caller_normalized_naive 表示调用方传入的无时区时间，"
                "system_clock_utc8 表示库读取的北京时间（UTC+08:00）"
            )
        },
    )
    solar_terms: Literal["tyme_UTC+08:00"] | None = field(
        default="tyme_UTC+08:00", metadata={"description": "节气时刻采用tyme的UTC+08:00基准；显式四柱时未知"}
    )
    year_boundary: Literal["lichun"] | None = field(
        default="lichun", metadata={"description": "按立春交接时刻换年；显式四柱时未知"}
    )
    month_boundary: Literal["jie"] | None = field(
        default="jie", metadata={"description": "按十二节交接时刻换月，不按公历或农历月初；显式四柱时未知"}
    )
    day_boundary: Literal["23:00", "00:00"] | None = field(
        default="23:00", metadata={"description": "本次日柱换日时刻；时柱算法由zi_hour标识；显式四柱时未知"}
    )
    zi_hour: ZiHourRule | None = field(
        default="default_next_day", metadata={"description": "本次实际采用的Tyme晚子时算法；显式四柱时未知"}
    )
    pillar_source: Literal["time", "provided"] = field(
        default="time", metadata={"description": "time=按显示时间推算；provided=调用方提供，不保证与显示时间一致"}
    )

    @model_validator(mode="before")
    @classmethod
    def _restore_provided_pillar_defaults(cls, data: object) -> object:
        # exclude_none=True omits unknown conventions of caller-supplied pillars.
        if isinstance(data, Mapping) and data.get("pillar_source") == "provided":
            return {**asdict(cls.for_provided_pillars()), **data}
        return data

    @model_serializer(mode="wrap")
    def _serialize_calendar(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo):
        result = handler(self)
        if info.exclude_defaults and self.pillar_source == "provided":
            # Time-derived defaults are meaningful evidence when supplied by an external record.
            known_rules = {
                name: value
                for name, value in asdict(self).items()
                if name in _CALENDAR_RULE_FIELDS and value is not None
            }
            result.update(
                to_jsonable_python(known_rules, include=cast(Any, info.include), exclude=cast(Any, info.exclude))
            )
        return result

    @classmethod
    def from_rules(
        cls, calc_rules: Mapping[str, str] | None = None, *, time_basis: TimeBasis = "caller_normalized_naive"
    ) -> CalendarConvention:
        rule = normalize_calc_rules(calc_rules)["zi_hour"]
        return cls(time_basis=time_basis, day_boundary="23:00" if rule == "default_next_day" else "00:00", zi_hour=rule)

    @classmethod
    def for_provided_pillars(cls, *, time_basis: TimeBasis = "caller_normalized_naive") -> CalendarConvention:
        # Caller-supplied pillars have no provable relationship to the displayed time.
        return cls(
            time_basis=time_basis,
            solar_terms=None,
            year_boundary=None,
            month_boundary=None,
            day_boundary=None,
            zi_hour=None,
            pillar_source="provided",
        )


def check_naive_datetime(dt: datetime) -> datetime:
    if not isinstance(dt, datetime):
        raise ValueError("chart time must be a datetime")  # noqa: TRY004 - 保持输入校验约定。
    if dt.tzinfo is not None:
        raise ValueError(f"{dt} must be a naive datetime that has already been normalized ")
    return dt


def to_solar_time(dt: datetime) -> solar.SolarTime:
    """Convert the caller's normalized clock time to Tyme at its supported second precision."""
    check_naive_datetime(dt)
    return solar.SolarTime.from_ymd_hms(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


def _julian_only_leap_year(year: int) -> bool:
    return 0 < year < 1582 and year % 100 == 0 and year % 400 != 0


@dataclass(frozen=True, slots=True)
class JulianLeapTime(Serializable):
    """儒略历有、Python datetime 无法表示的世纪闰日。保留原日期和钟面，不移到相邻日期。"""

    year: int
    clock: Annotated[time, PlainSerializer(time.isoformat, return_type=str, when_used="json")]
    calendar: Literal["julian"] = "julian"
    month: Literal[2] = 2
    day: Literal[29] = 29

    def __post_init__(self) -> None:
        if not _julian_only_leap_year(self.year) or (self.calendar, self.month, self.day) != ("julian", 2, 29):
            raise ValueError("expected a Julian-only leap day")

    def timetz(self) -> time:
        return self.clock

    def __str__(self) -> str:
        return f"{self.year:04d}-02-29 {self.clock} (Julian)"


CalendarTime = datetime | JulianLeapTime
CalendarInstant = Annotated[CivilDateTime | JulianLeapTime, WrapSerializer(serialize_union_member)]


def calendar_clock(year: int, month: int, day: int, clock: time) -> CalendarTime:
    if month == 2 and day == 29 and _julian_only_leap_year(year):
        return JulianLeapTime(year, clock)
    return datetime(year, month, day, clock.hour, clock.minute, clock.second, clock.microsecond, tzinfo=clock.tzinfo)


def calendar_datetime(value: solar.SolarTime, zone: timezone | None, *, microsecond: int = 0) -> CalendarTime:
    return calendar_clock(
        value.get_year(),
        value.get_month(),
        value.get_day(),
        time(value.get_hour(), value.get_minute(), value.get_second(), microsecond, tzinfo=zone),
    )


def eight_char_provider(zi_hour: str) -> EightCharProvider:
    return _EIGHT_CHAR_PROVIDERS[zi_hour]()


def four_pillars_from_tyme(eight_char: eightchar.EightChar) -> FourPillars:
    """将已有的 Tyme 四柱转为领域值，不重新计算历法或选择流派。"""
    return FourPillars(
        year=SixtyJiazi.parse(eight_char.get_year().get_name()),
        month=SixtyJiazi.parse(eight_char.get_month().get_name()),
        day=SixtyJiazi.parse(eight_char.get_day().get_name()),
        hour=SixtyJiazi.parse(eight_char.get_hour().get_name()),
    )


def current_solar_term(time: solar.SolarTime) -> solar.SolarTerm:
    """Use Tyme's transition instant even if its date lookup still returns the preceding term."""
    term = time.get_term()
    following = term.next(1)
    if not following.get_julian_day().get_solar_time().is_after(time):
        return following
    return term


def create_four_pillars(
    dt: datetime, *, calc_rules: Mapping[str, str] | None = None, pillar_clock: datetime | None = None
) -> FourPillars:
    """按东八区瞬间取年月，按指定钟面取日时。默认 23 点换日。"""
    time = to_solar_time(dt)
    rule = normalize_calc_rules(calc_rules)["zi_hour"]
    provider = eight_char_provider(rule)
    calendar = provider.get_eight_char(time.get_lunar_hour())
    local = calendar
    if pillar_clock is not None and pillar_clock != dt:
        local = provider.get_eight_char(to_solar_time(pillar_clock).get_lunar_hour())
    # Tyme 1.5.1 can assign a late-night jie to the following civil day.
    # Take only year and month from the first day recognized by its provider.
    term = current_solar_term(time)
    if term.is_jie() and term.get_solar_day().is_after(time.get_solar_day()):
        next_day = term.get_solar_day()
        midnight = solar.SolarTime.from_ymd_hms(next_day.get_year(), next_day.get_month(), next_day.get_day(), 0, 0, 0)
        calendar = provider.get_eight_char(midnight.get_lunar_hour())
    if calendar is not local:
        calendar = eightchar.EightChar(calendar.get_year(), calendar.get_month(), local.get_day(), local.get_hour())
    return four_pillars_from_tyme(calendar)


def create_kongwang(day_ganzhi: HasGanzhi) -> tuple[Dizhi, Dizhi]:
    """按日柱求旬空；接受任何提供天干、地支的对象。"""
    return SixtyJiazi(day_ganzhi.gan, day_ganzhi.zhi).get_kongwang()
