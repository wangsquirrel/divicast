"""Resolve the actual instant and the civil or apparent clock for chart calculations."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from math import isfinite
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    WithJsonSchema,
    WrapSerializer,
    model_validator,
)

from .base.serialization import Serializable, computed_property, value_config, when
from .rules import DayHourBasis

UTC8 = timezone(timedelta(hours=8))


def _has_subminute_offset(dt: datetime) -> bool:
    offset = dt.utcoffset()
    return offset is not None and bool(offset % timedelta(minutes=1))


def _serialize_civil_datetime(dt: datetime, handler: SerializerFunctionWrapHandler):
    # RFC 3339 offsets only carry minutes. Preserve the instant using Z in that case.
    return handler(dt.astimezone(UTC) if _has_subminute_offset(dt) else dt)


# 归一化时间没有 UTC 偏移，不能声明为强制带偏移的 RFC 3339 date-time。
_CLOCK = r"[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](\.[0-9]{1,6})?"
CivilDateTime = Annotated[
    datetime,
    WrapSerializer(_serialize_civil_datetime, when_used="json"),
    WithJsonSchema({"type": "string", "pattern": "^" + _CLOCK + r"(Z|[+-][0-9]{2}:[0-9]{2})?$"}, mode="serialization"),
]
NaiveTime = Annotated[datetime, WithJsonSchema({"type": "string", "pattern": "^" + _CLOCK + "$"}, mode="serialization")]


@dataclass(frozen=True, slots=True)
class _ResolvedTime(Serializable):
    timezone: str
    instant_utc: datetime
    day_hour_basis: DayHourBasis
    pillar_clock: NaiveTime
    longitude: Annotated[float, Field(ge=-180, le=180)] | None
    equation_of_time_seconds: float | None


@dataclass(frozen=True, slots=True, init=False)
class TimeContext(_ResolvedTime):
    """出生地民用记录对应的 UTC 瞬间、固定东八区历法时刻和排日时柱的钟面。"""

    __pydantic_config__ = value_config(
        when("day_hour_basis", "civil", equation_of_time_seconds={"type": "null"}),
        when(
            "day_hour_basis",
            "apparent_solar",
            longitude={"type": "number"},
            equation_of_time_seconds={"type": "number"},
        ),
    )

    def __init__(self) -> None:
        raise TypeError("Use TimeContext.from_local_time()")

    @model_validator(mode="before")
    @classmethod
    def _require_context(cls, value: object) -> object:
        # Pydantic can construct a dataclass from fields without calling its __init__.
        if not isinstance(value, cls):
            raise ValueError("Use TimeContext.from_local_time()")  # noqa: TRY004 - Pydantic converts ValueError to ValidationError.
        return value

    @classmethod
    def from_local_time(
        cls,
        local_dt: datetime,
        *,
        timezone: str,
        day_hour_basis: DayHourBasis | Literal["civil", "apparent_solar"] = DayHourBasis.CIVIL,
        longitude: float | None = None,
        fold: Literal[0, 1] | None = None,
    ) -> "TimeContext":
        """按当地钟面或带偏移量的瞬间确定交节时刻、日时柱钟面。"""
        return resolve_local_time(local_dt, timezone, day_hour_basis, longitude, fold)

    def check_instant(self, value: datetime) -> None:
        """对比实际瞬间，区分夏令时回拨后的两次同名钟面。"""
        if value.tzinfo is None or value.astimezone(UTC) != self.instant_utc:
            raise ValueError("time_context and timestamp disagree")

    @property
    def civil_datetime(self) -> datetime:
        return self.instant_utc.astimezone(ZoneInfo(self.timezone))

    @computed_property
    def calendar_at(self) -> datetime:
        return self.instant_utc.astimezone(UTC8)


def _instant_utc(dt: datetime, zone: ZoneInfo, fold: int | None) -> datetime:
    if not isinstance(dt, datetime):
        raise ValueError("local time must be a datetime")  # noqa: TRY004 - 与 to_solar_time 的时间校验一致
    if fold is not None and (type(fold) is not int or fold not in (0, 1)):
        raise ValueError("fold must be 0 or 1")
    if dt.tzinfo is not None:
        if fold is not None or dt.utcoffset() is None:
            raise ValueError("an aware datetime must specify its offset and its own fold")
        instant = dt.astimezone(UTC)
        if instant.astimezone(dt.tzinfo).replace(tzinfo=None) != dt.replace(tzinfo=None):
            raise ValueError("nonexistent local time")
        return instant

    if dt.fold:
        raise ValueError("for a naive datetime, pass fold as a keyword argument")
    candidates: dict[int, datetime] = {}
    for index in (0, 1):
        candidate = dt.replace(tzinfo=zone, fold=index).astimezone(UTC)
        local = candidate.astimezone(zone)
        if local.replace(tzinfo=None) == dt and local.fold == index:
            candidates[index] = candidate
    if not candidates:
        raise ValueError("nonexistent local time")
    if len(candidates) == 2:
        if fold is None:
            raise ValueError("ambiguous local time: specify fold=0 or fold=1")
        return candidates[fold]
    if fold is not None:
        raise ValueError("fold only applies to an ambiguous local time")
    return next(iter(candidates.values()))


def _equation_of_time_seconds(instant: datetime) -> float:
    try:
        from astronomy import (
            Body,
            EquatorFromVector,
            GeoVector,
            RotateVector,
            Rotation_EQJ_EQD,
            SiderealTime,
            Time,
        )
    except ModuleNotFoundError as exc:
        if exc.name != "astronomy":
            raise
        raise ImportError("apparent_solar requires pip install 'divicast[solar-time]'") from exc
    seconds = instant.second + instant.microsecond / 1_000_000
    t = Time.Make(instant.year, instant.month, instant.day, instant.hour, instant.minute, seconds)
    sun = RotateVector(Rotation_EQJ_EQD(t), GeoVector(Body.Sun, t, True))
    apparent_hours = SiderealTime(t) - EquatorFromVector(sun).ra + 12
    utc_hours = instant.hour + instant.minute / 60 + seconds / 3600
    return ((apparent_hours - utc_hours + 12) % 24 - 12) * 3600


def resolve_local_time(
    dt: datetime,
    timezone_name: str,
    basis: DayHourBasis | Literal["civil", "apparent_solar"],
    longitude: float | None,
    fold: int | None = None,
) -> TimeContext:
    basis = DayHourBasis(basis)
    if longitude is not None and (
        isinstance(longitude, bool)
        or not isinstance(longitude, (int, float))
        or not -180 <= longitude <= 180
        or not isfinite(longitude)
    ):
        raise ValueError("longitude must be a finite number in [-180, 180]")
    zone = ZoneInfo(timezone_name)
    instant = _instant_utc(dt, zone, fold)
    civil = instant.astimezone(zone)
    clock = civil.replace(tzinfo=None, fold=0)
    equation = None
    if basis == "apparent_solar":
        if longitude is None:
            raise ValueError("longitude is required for apparent_solar")
        equation = _equation_of_time_seconds(instant)
        offset = civil.utcoffset()
        if offset is None:
            raise ValueError("cannot resolve UTC offset for apparent solar time")
        difference = 240 * longitude + equation - offset.total_seconds()
        # Select the solar date closest to the civil record, including at the date line.
        clock += timedelta(seconds=(difference + 43200) % 86400 - 43200)
    context = TimeContext.__new__(TimeContext)
    _ResolvedTime.__init__(context, timezone_name, instant, basis, clock.replace(microsecond=0), longitude, equation)
    return context
