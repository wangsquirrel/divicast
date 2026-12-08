"""Six-line input protocols; preserve legacy codes without guessing coin faces."""

from __future__ import annotations

import random
from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_serializer, field_validator


CoinSide = Literal["text", "back"]
_MANUAL_RANGES = {"legacy_yaogua": (0, 3), "line_values": (6, 9), "coin_counts": (0, 3)}


def _casting_schema(schema: dict[str, Any]) -> None:
    """Describe the same per-format requirements to JSON Schema consumers."""
    variants = []
    for name, (minimum, maximum) in _MANUAL_RANGES.items():
        counts_coins = name == "coin_counts"
        variants.append({
            "properties": {
                "input_format": {"const": name},
                "values": {"type": "array", "items": {"minimum": minimum, "maximum": maximum}},
                "coin_side": {"type": "string" if counts_coins else "null"},
            },
            "required": ["values", "coin_side"] if counts_coins else ["values"],
        })
    variants.append({
        "properties": {
            "input_format": {"const": "random_three_coins"},
            "values": {"type": "null"},
            "coin_side": {"type": "null"},
        },
    })
    schema["oneOf"] = variants


class CastingInput(BaseModel):
    """Immutable input provenance; JSON values preserve initial-to-top ordering."""

    model_config = ConfigDict(frozen=True, validate_default=True, json_schema_extra=_casting_schema)

    input_format: Literal["legacy_yaogua", "line_values", "coin_counts", "random_three_coins"] = Field(
        description="输入协议：旧版0–3编码、标准6–9爻值、传统铜钱计数或模拟三硬币"
    )
    values: tuple[int, ...] | None = Field(
        default=None, min_length=6, max_length=6, description="手动输入的原始六值，初爻到上爻；随机起卦不伪造此记录"
    )
    coin_side: CoinSide | None = Field(default=None, description="仅用于coin_counts：text=传统字面、back=传统背面")

    @field_validator("values", mode="before")
    @classmethod
    def _validate_values(cls, values: object, info: ValidationInfo) -> object:
        input_format = info.data.get("input_format")
        if input_format in _MANUAL_RANGES:
            return _six_values(values, input_format)
        if input_format == "random_three_coins" and values is not None:
            raise ValueError("random_three_coins cannot carry manual values")
        return values

    @field_validator("coin_side")
    @classmethod
    def _validate_coin_side(cls, side: CoinSide | None, info: ValidationInfo) -> CoinSide | None:
        if info.data.get("input_format") == "coin_counts":
            if side is None:
                raise ValueError("coin_counts requires coin_side='text' or 'back'")
        elif side is not None:
            raise ValueError("coin_side can only be used with coin_counts")
        return side

    @field_serializer("values")
    def serialize_values(self, values: tuple[int, ...] | None) -> list[int] | None:
        # Keep model_dump() compatible with JSON Schema, while storing an immutable tuple.
        return list(values) if values is not None else None


def check_legacy_code(value: int) -> None:
    if type(value) is not int or not 0 <= value <= 3:
        raise ValueError("legacy yao code must be an integer in 0..3 (bool is not accepted)")


def _six_values(values: object, input_format: str) -> tuple[int, ...]:
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        raise ValueError("casting input must be a sequence of six integers, initial line first")
    minimum, maximum = _MANUAL_RANGES[input_format]
    snapshot = tuple(values)
    if len(snapshot) != 6 or any(type(value) is not int or not minimum <= value <= maximum for value in snapshot):
        raise ValueError(f"casting input must contain exactly six integers in {minimum}..{maximum}")
    return snapshot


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
        values = _six_values(coin_counts, "coin_counts")
        # Traditional text=2 and back=3. The sum is 6..9; engine code=sum-6.
        codes = tuple(3 - count if coin_side == "text" else count for count in values)
        return codes, CastingInput(input_format="coin_counts", values=values, coin_side=coin_side)
    if coin_side is not None:
        raise ValueError("coin_side can only be used with coin_counts")
    if line_values is not None:
        values = _six_values(line_values, "line_values")
        return tuple(value - 6 for value in values), CastingInput(input_format="line_values", values=values)
    if cnts is not None:
        values = _six_values(cnts, "legacy_yaogua")
        return values, CastingInput(input_format="legacy_yaogua", values=values)
    codes = tuple(random.randrange(8).bit_count() for _ in range(6))
    return codes, CastingInput(input_format="random_three_coins")
