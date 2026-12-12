"""Per-chart calculation methods. Values are stable strings for configuration files."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal


class DayRollover(StrEnum):
    MIDNIGHT = "00:00"
    ZI_HOUR = "23:00"


class DayHourBasis(StrEnum):
    CIVIL = "civil"
    APPARENT_SOLAR = "apparent_solar"


class LuckStartMethod(StrEnum):
    TYME_SECONDS = "tyme_seconds"
    TRADITIONAL_DOUBLE_HOURS = "traditional_double_hours"
    LUNAR_MINUTES = "lunar_minutes"


class MinorFortuneMethod(StrEnum):
    """旧表龄推时柱、立春年一岁推时柱、男丙寅女壬申起一岁。"""

    CHILD_LIMIT = "child_limit"
    HOUR_PILLAR = "hour_pillar"
    FIXED_START = "fixed_start"


class MinggongMethod(StrEnum):
    EIGHTCHAR_OWN_SIGN = "eightchar_own_sign"
    MONTH_HOUR_SIMPLE = "month_hour_simple"


class MingguaMethod(StrEnum):
    BAZHAI = "bazhai"
    BAZHAI_LICHUN = "bazhai_lichun"


class TaiyuanMethod(StrEnum):
    MONTH_PILLAR = "month_pillar"
    BEFORE_300_DAYS = "before_300_days"


class LifeStageMethod(StrEnum):
    TEN_STEMS = "ten_stems"
    FIVE_ELEMENTS = "five_elements"


class MonthCommanderMethod(StrEnum):
    SAN_MING_TONG_HUI = "san_ming_tong_hui"
    ZI_PING_ZHEN_QUAN_PING_ZHU = "zi_ping_zhen_quan_ping_zhu"


class SeasonMethod(StrEnum):
    FOUR_SEASONS = "four_seasons"
    EARTH_LAST_18_DAYS = "earth_last_18_days"


class TianyiMethod(StrEnum):
    """天乙贵人口诀的庚干分歧。"""

    GENG_CHOU_WEI = "geng_chou_wei"
    GENG_YIN_WU = "geng_yin_wu"


class SanqiMethod(StrEnum):
    """三奇取三干顺逆隔柱，或仅连续顺排。"""

    ORDERED_OR_REVERSED = "ordered_or_reversed"
    CONSECUTIVE_FORWARD = "consecutive_forward"


@dataclass(frozen=True, slots=True, kw_only=True)
class BirthChartRules:
    """逐盘选择算法。保留原有字符串参数，构造时校验并转换为枚举。"""

    day_rollover: DayRollover | Literal["00:00", "23:00"] = DayRollover.MIDNIGHT
    luck_start_method: LuckStartMethod | Literal["tyme_seconds", "traditional_double_hours", "lunar_minutes"] = (
        LuckStartMethod.TYME_SECONDS
    )
    minggong: MinggongMethod | Literal["eightchar_own_sign", "month_hour_simple"] | None = (
        MinggongMethod.EIGHTCHAR_OWN_SIGN
    )
    minggua: MingguaMethod | Literal["bazhai", "bazhai_lichun"] | None = MingguaMethod.BAZHAI
    minor_fortune: MinorFortuneMethod = MinorFortuneMethod.CHILD_LIMIT
    taiyuan: TaiyuanMethod = TaiyuanMethod.MONTH_PILLAR
    life_stage: LifeStageMethod = LifeStageMethod.TEN_STEMS
    month_commander: MonthCommanderMethod | None = None
    season: SeasonMethod = SeasonMethod.FOUR_SEASONS
    tianyi: TianyiMethod = TianyiMethod.GENG_CHOU_WEI
    sanqi: SanqiMethod = SanqiMethod.ORDERED_OR_REVERSED

    def __post_init__(self) -> None:
        for field, method in (
            ("day_rollover", DayRollover),
            ("luck_start_method", LuckStartMethod),
            ("minggong", MinggongMethod),
            ("minggua", MingguaMethod),
            ("minor_fortune", MinorFortuneMethod),
            ("taiyuan", TaiyuanMethod),
            ("life_stage", LifeStageMethod),
            ("month_commander", MonthCommanderMethod),
            ("season", SeasonMethod),
            ("tianyi", TianyiMethod),
            ("sanqi", SanqiMethod),
        ):
            value = getattr(self, field)
            if value is None and field in ("minggong", "minggua", "month_commander"):
                continue
            try:
                object.__setattr__(self, field, method(value))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid {field}: {value!r}") from exc

    def as_calc_rules(self) -> dict[str, str]:
        """Labels for the legacy report. The default set of keys stays unchanged."""
        labels = {
            "zi_hour": "default_next_day" if self.day_rollover == DayRollover.ZI_HOUR else "lunar_sect2_day_same",
            "minggong": str(self.minggong or "disabled"),
            "minggua": str(self.minggua or "disabled"),
            "luck_start_method": str(self.luck_start_method),
        }
        for key, default in (
            ("minor_fortune", MinorFortuneMethod.CHILD_LIMIT),
            ("taiyuan", TaiyuanMethod.MONTH_PILLAR),
            ("life_stage", LifeStageMethod.TEN_STEMS),
            ("tianyi", TianyiMethod.GENG_CHOU_WEI),
            ("sanqi", SanqiMethod.ORDERED_OR_REVERSED),
        ):
            value = getattr(self, key)
            if value != default:
                labels[key] = value.value
        return labels
