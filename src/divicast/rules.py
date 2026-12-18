"""跨术数共用的取法。默认值由各自的排盘规则决定。"""

from enum import StrEnum


class DayRollover(StrEnum):
    MIDNIGHT = "00:00"
    ZI_HOUR = "23:00"


class DayHourBasis(StrEnum):
    CIVIL = "civil"
    APPARENT_SOLAR = "apparent_solar"


class TianyiMethod(StrEnum):
    """天乙贵人口诀的庚干分歧。"""

    GENG_CHOU_WEI = "geng_chou_wei"
    GENG_YIN_WU = "geng_yin_wu"
