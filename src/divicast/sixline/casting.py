"""Six-line input protocols; preserve legacy codes without guessing coin faces."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    ValidationInfo,
    field_serializer,
    field_validator,
)

from divicast.base.serialization import (
    Exportable,
    Serializable,
    Symbol,
    computed_property,
    value_config,
    when,
)
from divicast.entities.ganzhi import Dizhi
from divicast.entities.trigram import Hexagram, Trigram
from divicast.local_time import CivilDateTime
from divicast.time_utils import to_solar_time

CoinSide = Literal["text", "back"]
Position = Annotated[int, Field(ge=1, le=6)]
Positions = Annotated[tuple[Position, ...], Field(max_length=6, json_schema_extra={"uniqueItems": True})]
_STATIC_LINE: dict[str, Any] = {"enum": [7, 8]}
_MANUAL_RANGES = {"legacy_yaogua": (0, 3), "line_values": (6, 9), "coin_counts": (0, 3)}


def _manual_record_schema(name: str, minimum: int, maximum: int) -> dict[str, Any]:
    counts_coins = name == "coin_counts"
    return {
        "properties": {
            "input_format": {"const": name},
            "values": {
                "type": "array",
                "minItems": 6,
                "maxItems": 6,
                "items": {"type": "integer", "minimum": minimum, "maximum": maximum},
            },
            "coin_side": {"type": "string" if counts_coins else "null"},
        },
        "required": ["values", "coin_side"] if counts_coins else ["values"],
    }


def _json_integer_array(values: Any, info: ValidationInfo) -> Any:
    """JSON Schema treats 7.0 and 7 as the same integer. Python casting inputs are strict."""
    if info.mode != "json" or not isinstance(values, list):
        return values
    return [int(v) if isinstance(v, float) and v.is_integer() else v for v in values]


class CastingInput(Exportable, BaseModel):
    """Immutable input provenance; JSON values preserve initial-to-top ordering."""

    model_config = ConfigDict(
        frozen=True,
        json_schema_extra={
            "if": {"properties": {"input_format": {"const": "meihua_time"}}},
            "then": {
                "required": ["values"],
                "properties": {
                    "values": {
                        "type": "array",
                        "minItems": 6,
                        "maxItems": 6,
                        "items": {"enum": [6, 7, 8, 9]},
                        "contains": {"enum": [6, 9]},
                        "minContains": 1,
                        "maxContains": 1,
                        # A yang third line makes the lower trigram number odd, so even positions must be static.
                        "if": {"prefixItems": [{}, {}, {"enum": [7, 9]}]},
                        "then": {"prefixItems": [{}, _STATIC_LINE, {}, _STATIC_LINE, {}, _STATIC_LINE]},
                        "else": {"prefixItems": [_STATIC_LINE, {}, _STATIC_LINE, {}, _STATIC_LINE]},
                    },
                    "coin_side": {"type": "null"},
                },
            },
            "else": {
                "oneOf": [
                    *(_manual_record_schema(name, *bounds) for name, bounds in _MANUAL_RANGES.items()),
                    {
                        "properties": {
                            "input_format": {"const": "random_three_coins"},
                            "values": {"type": "null"},
                            "coin_side": {"type": "null"},
                        }
                    },
                ],
            },
        },
    )

    input_format: Literal["legacy_yaogua", "line_values", "coin_counts", "random_three_coins", "meihua_time"] = Field(
        description="输入协议：旧版0–3编码、标准6–9爻值、传统铜钱计数、模拟三硬币或梅花年月日时"
    )
    values: tuple[int, ...] | None = Field(
        default=None,
        validate_default=True,
        min_length=6,
        max_length=6,
        description="手动输入的原始六值或梅花时间法导出的六爻值，初爻到上爻；随机起卦不伪造此记录",
    )
    coin_side: CoinSide | None = Field(
        default=None, validate_default=True, description="仅用于coin_counts：text=传统字面、back=传统背面"
    )

    @field_validator("values", mode="before")
    @classmethod
    def _validate_values(cls, values: Any, info: ValidationInfo) -> Any:
        input_format = info.data.get("input_format")
        values = _json_integer_array(values, info)
        if input_format in _MANUAL_RANGES:
            return _six_values(values, *_MANUAL_RANGES[input_format])
        if input_format == "random_three_coins" and values is not None:
            raise ValueError("random_three_coins cannot carry manual values")
        if input_format != "meihua_time":
            return values
        lines = _six_values(values, 6, 9)
        moving = [i for i, value in enumerate(lines, 1) if value in (6, 9)]
        if len(moving) != 1:
            raise ValueError("meihua_time requires exactly one moving line (6 or 9)")
        # The lower trigram number (mod 8) and moving position (mod 6) come from the same sum.
        lower_is_odd = lines[2] in (7, 9)
        if (moving[0] % 2 == 1) != lower_is_odd:
            raise ValueError("meihua_time moving position and lower trigram number must have the same parity")
        return lines

    @field_validator("coin_side")
    @classmethod
    def _validate_coin_side(cls, side: CoinSide | None, info: ValidationInfo) -> CoinSide | None:
        input_format = info.data.get("input_format")
        if input_format == "coin_counts" and side is None:
            raise ValueError("coin_counts requires coin_side='text' or 'back'")
        if input_format != "coin_counts" and side is not None:
            raise ValueError(f"{input_format} has no coin_side")
        return side

    @field_serializer("values", mode="wrap")
    def serialize_values(self, values: tuple[int, ...] | None, handler: SerializerFunctionWrapHandler):
        # Keep the legacy list in model_dump() and let Pydantic select indices first.
        return list(handler(values)) if values is not None else None


def check_legacy_code(value: int) -> None:
    if type(value) is not int or not 0 <= value <= 3:
        raise ValueError("legacy yao code must be an integer in 0..3 (bool is not accepted)")


def _six_values(values: Sequence[int], minimum: int, maximum: int) -> tuple[int, ...]:
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        raise ValueError("casting input must be a sequence of six integers, initial line first")  # noqa: TRY004
    snapshot = tuple(values)
    if len(snapshot) != 6 or any(type(value) is not int or not minimum <= value <= maximum for value in snapshot):
        raise ValueError(f"casting input must contain exactly six integers in {minimum}..{maximum}")
    return snapshot


def _legacy_codes(values: Sequence[int], input_format: str, coin_side: CoinSide | None = None) -> tuple[int, ...]:
    if input_format in ("line_values", "meihua_time"):
        return tuple(value - 6 for value in values)
    if coin_side == "text":
        # With n traditional text faces the line value is 9 - n, so its legacy code is 3 - n.
        return tuple(3 - count for count in values)
    return tuple(values)


def normalize_casting(
    cnts: Sequence[int] | None = None,
    *,
    line_values: Sequence[int] | None = None,
    coin_counts: Sequence[int] | None = None,
    coin_side: CoinSide | None = None,
) -> tuple[tuple[int, ...], CastingInput]:
    """Return immutable legacy codes and the actual input provenance."""
    if sum(value is not None for value in (cnts, line_values, coin_counts)) > 1:
        raise ValueError("cnts, line_values and coin_counts are mutually exclusive")
    if coin_counts is not None:
        if coin_side not in ("text", "back"):
            raise ValueError("coin_counts requires coin_side='text' or 'back'")
        values = _six_values(coin_counts, *_MANUAL_RANGES["coin_counts"])
        codes = _legacy_codes(values, "coin_counts", coin_side)
        return codes, CastingInput(input_format="coin_counts", values=values, coin_side=coin_side)
    if coin_side is not None:
        raise ValueError("coin_side can only be used with coin_counts")
    if line_values is not None:
        values = _six_values(line_values, *_MANUAL_RANGES["line_values"])
        return _legacy_codes(values, "line_values"), CastingInput(input_format="line_values", values=values)
    if cnts is not None:
        values = _six_values(cnts, *_MANUAL_RANGES["legacy_yaogua"])
        return values, CastingInput(input_format="legacy_yaogua", values=values)
    codes = tuple(random.randrange(8).bit_count() for _ in range(6))
    return codes, CastingInput(input_format="random_three_coins")


# 先天卦数与仓库的阴阳位编码不同。乾一、兑二，余零作坤八。
_EARLY_HEAVEN = (
    Trigram.Qian,
    Trigram.Dui,
    Trigram.Li,
    Trigram.Zhen,
    Trigram.Xun,
    Trigram.Kan,
    Trigram.Gen,
    Trigram.Kun,
)


_BY_BITS = {h.num: h for h in Hexagram}


def full_name(h: Hexagram) -> str:
    upper, lower = h.outside_trigram(), h.inside_trigram()
    if upper == lower:
        return f"{h}为{upper.primary_image}"
    return f"{upper.primary_image}{lower.primary_image}{h}"


_BY_NAME = {name: h for h in Hexagram for name in (str(h), full_name(h))}


def hexagram_from_bits(bits: int) -> Hexagram:
    return _BY_BITS[bits]


def parse_hexagram(value: Hexagram | str) -> Hexagram:
    if isinstance(value, Hexagram):
        return value
    if isinstance(value, str):
        try:
            return _BY_NAME[value]
        except KeyError as exc:
            raise ValueError(f"unknown hexagram: {value}") from exc
    raise TypeError("expected a Hexagram or its name")


def _position(value: int) -> int:
    if type(value) is not int or not 1 <= value <= 6:
        raise ValueError("line position must be an integer from 1 to 6")
    return value


def values_from_hexagram(origin: Hexagram, moving_lines: Sequence[int]) -> tuple[int, ...]:
    """动位从一开始，初爻在前，阴动为六、阳动为九。"""
    if not isinstance(moving_lines, Sequence) or isinstance(moving_lines, (bytes, str)):
        raise TypeError("moving_lines must be a sequence of positions")
    positions = tuple(_position(i) for i in moving_lines)
    moving = set(positions)
    if len(moving) != len(positions):
        raise ValueError("duplicate moving line position")
    return tuple(
        (9 if i + 1 in moving else 7) if origin.num & (1 << i) else (6 if i + 1 in moving else 8) for i in range(6)
    )


@dataclass(frozen=True, slots=True)
class HexagramCast(Serializable):
    __pydantic_config__ = value_config(
        when("input_format", "hexagram", variant={"type": "null"}),
        when("input_format", "hexagrams", variant={"type": "string"}),
    )

    input_format: Literal["hexagram", "hexagrams"]
    origin: Symbol[Hexagram]
    moving_lines: Positions
    variant: Symbol[Hexagram] | None


@dataclass(frozen=True, slots=True)
class NumberCast(Serializable):
    """报数起卦的原始取数和实际采用的动爻总数。"""

    __pydantic_config__ = value_config(
        # 可只报两数，也可选第三数或加时支。后两者不能同时出现。
        {"anyOf": [{"properties": {key: {"type": "null"}}} for key in ("moving_number", "hour_branch")]},
    )

    upper_number: Annotated[int, Field(gt=0)]
    lower_number: Annotated[int, Field(gt=0)]
    moving_number: Annotated[int, Field(gt=0)] | None
    hour_branch: Symbol[Dizhi] | None
    input_format: Literal["numbers"] = "numbers"

    def __post_init__(self) -> None:
        numbers = [self.upper_number, self.lower_number]
        if self.moving_number is not None:
            numbers.append(self.moving_number)
        for value in numbers:
            if type(value) is not int or value <= 0:
                raise ValueError("casting numbers must be positive integers")
        if self.hour_branch is not None and self.moving_number is not None:
            raise ValueError("choose either a third number or adding the hour")

    @computed_property
    def moving_total(self) -> int:
        if self.moving_number is not None:
            return self.moving_number
        hour = self.hour_branch.num + 1 if self.hour_branch is not None else 0
        return self.upper_number + self.lower_number + hour

    @computed_property
    def moving_position(self) -> Position:
        return (self.moving_total - 1) % 6 + 1

    @property
    def line_values(self) -> tuple[int, ...]:
        return numbered_lines(self.upper_number, self.lower_number, self.moving_total)


def numbered_lines(upper: int, lower: int, moving: int) -> tuple[int, ...]:
    outer = _EARLY_HEAVEN[(upper - 1) % 8]
    inner = _EARLY_HEAVEN[(lower - 1) % 8]
    return values_from_hexagram(hexagram_from_bits(outer.num * 8 + inner.num), ((moving - 1) % 6 + 1,))


@dataclass(frozen=True, slots=True)
class MeihuaTime(Serializable):
    year_branch: Symbol[Dizhi]
    lunar_month: Annotated[int, Field(ge=1, le=12)]
    leap_month: bool
    lunar_day: Annotated[int, Field(ge=1, le=30)]
    hour_branch: Symbol[Dizhi]

    @computed_property
    def year_number(self) -> int:
        return self.year_branch.num + 1

    @computed_property
    def hour_number(self) -> int:
        return self.hour_branch.num + 1

    @computed_property
    def upper_number(self) -> int:
        return self.year_number + self.lunar_month + self.lunar_day

    @computed_property
    def lower_number(self) -> int:
        return self.upper_number + self.hour_number

    @computed_property
    def moving_position(self) -> Position:
        return (self.lower_number - 1) % 6 + 1

    @property
    def line_values(self) -> tuple[int, ...]:
        return numbered_lines(self.upper_number, self.lower_number, self.lower_number)


def meihua_time(now: datetime) -> MeihuaTime:
    """东八区民用时间。农历午夜换日，子时从 23 点起，闰月沿本月编号。"""
    hour = to_solar_time(now).get_lunar_hour()
    day = hour.get_lunar_day()
    month = day.get_lunar_month()
    return MeihuaTime(
        Dizhi[month.get_lunar_year().get_sixty_cycle().get_earth_branch().get_name()],
        month.get_month(),
        month.is_leap(),
        day.get_day(),
        Dizhi[hour.get_sixty_cycle().get_earth_branch().get_name()],
    )


def meihua_time_line_values(now: datetime) -> tuple[int, ...]:
    return meihua_time(now).line_values


@dataclass(frozen=True, slots=True)
class GregorianTime(Serializable):
    """现代公历数字法。用当地民用钟面的完整年数、月、日、小时和分钟。"""

    at: CivilDateTime
    input_format: Literal["gregorian_time"] = "gregorian_time"

    @computed_property
    def upper_number(self) -> int:
        return self.at.year + self.at.month + self.at.day + self.at.hour

    @computed_property
    def lower_number(self) -> int:
        return self.upper_number + self.at.minute

    @computed_property
    def moving_position(self) -> Position:
        return (self.lower_number - 1) % 6 + 1

    @property
    def line_values(self) -> tuple[int, ...]:
        return numbered_lines(self.upper_number, self.lower_number, self.lower_number)


@dataclass(frozen=True, slots=True)
class YarrowCast(Serializable):
    """逐爻记录三变移出的策数。采用余数等可能的概率模型。"""

    removals: Annotated[
        tuple[tuple[Literal[5, 9], Literal[4, 8], Literal[4, 8]], ...],
        Field(min_length=6, max_length=6),
    ]
    input_format: Literal["random_yarrow"] = "random_yarrow"

    @property
    def line_values(self) -> tuple[int, ...]:
        return tuple((49 - sum(row)) // 4 for row in self.removals)


# 旧存档允许省略空值。1.0 报告始终写出完整记录，此处只约束新版导出。
_RecordedInput = Annotated[
    CastingInput,
    Field(json_schema_extra={"required": list(CastingInput.model_fields), "unevaluatedProperties": False}),
]
CastingRecord = _RecordedInput | HexagramCast | NumberCast | GregorianTime | YarrowCast


def draw_yarrow() -> YarrowCast:
    # 首变去九占 1/4，其余去五。二、三变各去八或四，概率各半。
    # 老阴、少阳、少阴、老阳分别占 1、5、7、3 份。
    return YarrowCast(
        tuple(
            (
                9 if random.randrange(4) == 0 else 5,
                8 if random.randrange(2) == 0 else 4,
                8 if random.randrange(2) == 0 else 4,
            )
            for _ in range(6)
        )
    )
