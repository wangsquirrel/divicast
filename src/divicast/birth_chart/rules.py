from dataclasses import dataclass
from typing import Literal

from .luck import LuckStartMethod


@dataclass(frozen=True, slots=True, kw_only=True)
class BirthChartRules:
    """Rules shared by the normalized-time and local-time factories."""

    day_rollover: Literal["00:00", "23:00"] = "00:00"
    luck_start_method: LuckStartMethod = "tyme_seconds"
    minggong: Literal["eightchar_own_sign", "month_hour_simple"] | None = "eightchar_own_sign"
    minggua: Literal["bazhai"] | None = "bazhai"

    def __post_init__(self):
        if self.day_rollover not in ("00:00", "23:00"):
            raise ValueError("day_rollover must be 00:00 or 23:00")
        if self.luck_start_method not in ("tyme_seconds", "traditional_double_hours"):
            raise ValueError("unknown luck_start_method")
        if self.minggong not in (None, "eightchar_own_sign", "month_hour_simple"):
            raise ValueError("unknown minggong method")
        if self.minggua not in (None, "bazhai"):
            raise ValueError("unknown minggua method")

    def as_calc_rules(self) -> dict[str, str]:
        return {
            "zi_hour": "default_next_day" if self.day_rollover == "23:00" else "lunar_sect2_day_same",
            "minggong": self.minggong or "disabled",
            "minggua": self.minggua or "disabled",
            "luck_start_method": self.luck_start_method,
        }
