"""六爻逐盘取法。共用枚举，保留六爻自己的默认口径。"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from ..base.serialization import Serializable
from ..rules import DayRollover, TianyiMethod
from ..time_utils import ZiHourRule, normalize_calc_rules


class YangrenMethod(StrEnum):
    DIWANG = "diwang"
    AFTER_LU = "after_lu"


class EarthGrowthMethod(StrEnum):
    """土的十二长生起点。水土同宫起申，火土同宫起寅。"""

    WATER = "water"
    FIRE = "fire"


@dataclass(frozen=True, slots=True, init=False)
class SixLineRules(Serializable):
    day_rollover: DayRollover = DayRollover.ZI_HOUR
    tianyi: TianyiMethod = TianyiMethod.GENG_YIN_WU
    yangren: YangrenMethod = YangrenMethod.DIWANG
    earth_growth: EarthGrowthMethod = EarthGrowthMethod.WATER

    def __init__(
        self,
        *,
        day_rollover: DayRollover | Literal["23:00", "00:00"] = day_rollover,
        tianyi: TianyiMethod | Literal["geng_yin_wu", "geng_chou_wei"] = tianyi,
        yangren: YangrenMethod | Literal["diwang", "after_lu"] = yangren,
        earth_growth: EarthGrowthMethod | Literal["water", "fire"] = earth_growth,
    ):
        object.__setattr__(self, "day_rollover", DayRollover(day_rollover))
        object.__setattr__(self, "tianyi", TianyiMethod(tianyi))
        object.__setattr__(self, "yangren", YangrenMethod(yangren))
        object.__setattr__(self, "earth_growth", EarthGrowthMethod(earth_growth))

    @property
    def zi_hour(self) -> ZiHourRule:
        return "default_next_day" if self.day_rollover == DayRollover.ZI_HOUR else "lunar_sect2_day_same"


def resolve_rules(rules: SixLineRules | None, calc_rules: Mapping[str, str] | None) -> SixLineRules:
    if rules is not None:
        if not isinstance(rules, SixLineRules):
            raise TypeError("rules must be SixLineRules")
        if calc_rules is not None:
            raise ValueError("rules and calc_rules are mutually exclusive")
        return rules
    legacy = normalize_calc_rules(calc_rules)
    return SixLineRules(day_rollover="23:00" if legacy["zi_hour"] == "default_next_day" else "00:00")
