"""Six-line input protocols; preserve legacy codes without guessing coin faces."""

from __future__ import annotations

import random
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_serializer, field_validator

from divicast.time_utils import to_solar_time


CoinSide = Literal["text", "back"]
_STATIC_LINE = {"enum": [7, 8]}
_MANUAL_RANGES = {"legacy_yaogua": (0, 3), "line_values": (6, 9), "coin_counts": (0, 3)}


def _manual_record_schema(name: str, minimum: int, maximum: int) -> dict[str, Any]:
    counts_coins = name == "coin_counts"
    return {
        "properties": {
            "input_format": {"const": name},
            "values": {
                "type": "array", "minItems": 6, "maxItems": 6,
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


class CastingInput(BaseModel):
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
                    {"properties": {
                        "input_format": {"const": "random_three_coins"},
                        "values": {"type": "null"},
                        "coin_side": {"type": "null"},
                    }},
                ],
            },
        },
    )

    input_format: Literal["legacy_yaogua", "line_values", "coin_counts", "random_three_coins", "meihua_time"] = Field(
        description="输入协议：旧版0–3编码、标准6–9爻值、传统铜钱计数、模拟三硬币或梅花年月日时"
    )
    values: tuple[int, ...] | None = Field(
        default=None, validate_default=True, min_length=6, max_length=6,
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

    @field_serializer("values")
    def serialize_values(self, values: tuple[int, ...] | None) -> list[int] | None:
        # Keep model_dump() compatible with JSON Schema, while storing an immutable tuple.
        return list(values) if values is not None else None


def check_legacy_code(value: int) -> None:
    if type(value) is not int or not 0 <= value <= 3:
        raise ValueError("legacy yao code must be an integer in 0..3 (bool is not accepted)")


def _six_values(values: Sequence[int], minimum: int, maximum: int) -> tuple[int, ...]:
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        raise ValueError("casting input must be a sequence of six integers, initial line first")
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


# 先天卦数: 乾兑离震巽坎艮坤. In each trigram, read initial to top.
_TRIGRAMS = ("111", "110", "101", "100", "011", "010", "001", "000")


def meihua_time_line_values(now: datetime) -> tuple[int, ...]:
    """Return a one-moving-line cast from caller-normalized UTC+08:00 civil time.

    Lunar date changes at civil midnight. The 子 double-hour begins at 23:00.
    A leap month uses its nominal month number, not its ordinal in that year.
    """
    lunar_hour = to_solar_time(now).get_lunar_hour()
    lunar_day = lunar_hour.get_lunar_day()
    month = lunar_day.get_lunar_month()
    year_branch = month.get_lunar_year().get_sixty_cycle().get_earth_branch().get_index() + 1
    hour_branch = lunar_hour.get_sixty_cycle().get_earth_branch().get_index() + 1
    upper_total = year_branch + month.get_month() + lunar_day.get_day()
    total = upper_total + hour_branch
    upper = _TRIGRAMS[(upper_total - 1) % 8]
    lower = _TRIGRAMS[(total - 1) % 8]
    moving = (total - 1) % 6
    return tuple(
        (9 if bit == "1" else 6) if i == moving else (7 if bit == "1" else 8)
        for i, bit in enumerate(lower + upper)
    )
