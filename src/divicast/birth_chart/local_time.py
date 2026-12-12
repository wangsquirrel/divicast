"""Interpret local birth records and resolve the two clocks used for the pillars."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone
from math import isfinite
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo

from pydantic import PlainSerializer, SerializerFunctionWrapHandler, WithJsonSchema, WrapSerializer, model_validator

from .rules import DayHourBasis

UTC8 = timezone(timedelta(hours=8))


def _has_subminute_offset(dt: datetime) -> bool:
    offset = dt.utcoffset()
    return offset is not None and bool(offset % timedelta(minutes=1))


def _serialize_civil_datetime(dt: datetime, handler: SerializerFunctionWrapHandler):
    # RFC 3339 offsets only carry minutes. Preserve the instant using Z in that case.
    return handler(dt.astimezone(UTC) if _has_subminute_offset(dt) else dt)


CivilDateTime = Annotated[datetime, WrapSerializer(_serialize_civil_datetime, when_used="json")]


def restore_historical_clock(value: datetime, local: datetime) -> datetime:
    """Recognize the UTC wire value or an older copy of the wall time with truncated offset."""
    offset = value.utcoffset()
    local_offset = local.utcoffset()
    minute = timedelta(minutes=1)
    if offset is None or local_offset is None or not local_offset % minute:
        return value
    if value.astimezone(UTC) == local.astimezone(UTC):
        return local
    if (
        not offset % minute
        and value.replace(tzinfo=None) == local.replace(tzinfo=None)
        and abs(offset - local_offset) < minute
    ):
        return local
    return value


@dataclass(frozen=True, slots=True)
class TimeContext:
    timezone: str
    civil_datetime: CivilDateTime
    instant_utc: datetime
    # 读取为枚举，旧报告和 JSON Schema 仍使用内联字符串枚举。
    day_hour_basis: Annotated[
        DayHourBasis,
        PlainSerializer(lambda value: str(value), return_type=str),
        WithJsonSchema({"type": "string", "title": "Day Hour Basis", "enum": [basis.value for basis in DayHourBasis]}),
    ]
    pillar_clock: datetime
    longitude: float | None
    equation_of_time_seconds: float | None

    @model_validator(mode="after")
    def _restore_historical_civil_time(self) -> Self:
        zone = self.civil_datetime.tzinfo
        if (isinstance(zone, ZoneInfo) and zone.key == self.timezone) or self.instant_utc.utcoffset() is None:
            return self
        # instant_utc also survives in older records with a truncated civil offset.
        local = self.instant_utc.astimezone(ZoneInfo(self.timezone))
        restored = restore_historical_clock(self.civil_datetime, local)
        if restored is not self.civil_datetime:
            return replace(self, civil_datetime=restored)
        return self


def _instant_utc(dt: datetime, zone: ZoneInfo, fold: int | None) -> datetime:
    if not isinstance(dt, datetime):
        raise ValueError("local time must be a datetime")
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
        from astronomy import Body, EquatorFromVector, GeoVector, RotateVector, Rotation_EQJ_EQD, SiderealTime, Time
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
    dt: datetime, timezone_name: str, basis: DayHourBasis | Literal["civil", "apparent_solar"],
    longitude: float | None, fold: int | None = None,
) -> TimeContext:
    basis = DayHourBasis(basis)
    if longitude is not None and (
        isinstance(longitude, bool) or not isinstance(longitude, (int, float))
        or not -180 <= longitude <= 180 or not isfinite(longitude)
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
    return TimeContext(timezone_name, civil, instant, basis, clock.replace(microsecond=0), longitude, equation)
