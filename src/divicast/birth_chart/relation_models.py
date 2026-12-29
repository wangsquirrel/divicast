from __future__ import annotations

from enum import StrEnum

from ..base.symbol import MetaphysicalSymbol
from .analysis_enums import GanZhi


class RelationType(MetaphysicalSymbol):
    """由 RelationPattern.relation_type 读取的关系大类。"""

    HE = (0, "合")
    CHONG = (1, "冲")
    XING = (2, "刑")
    HAI = (3, "害")
    PO = (4, "破")
    HUI = (5, "会")


class RelationPattern(MetaphysicalSymbol):
    """具体关系模式。

    这里表示的是“哪一种关系规则”，例如天干五合、地支三刑。
    JSON 的 `pattern` 和 Python 的 `Relation.name` 都使用本枚举的中文名称。
    """

    TIANGAN_CHONG = (0, "天干冲")
    TIANGAN_WU_HE = (1, "天干五合")
    DIZHI_XIANG_XING = (2, "地支相刑")
    DIZHI_LIU_CHONG = (3, "地支六冲")
    DIZHI_LIU_HE = (4, "地支六合")
    DIZHI_LIU_HAI = (5, "地支六害")
    DIZHI_LIU_PO = (6, "地支六破")
    DIZHI_SAN_HE = (7, "地支三合")
    DIZHI_SAN_HUI = (8, "地支三会")
    DIZHI_SAN_XING = (9, "地支三刑")
    DIZHI_ZI_XING = (10, "地支自刑")
    DIZHI_BAN_HE = (11, "地支半合")
    DIZHI_GONG_HE = (12, "地支拱合")

    @property
    def relation_type(self) -> RelationType:
        """关系大类，如合、冲、刑。"""
        return _RELATION_TYPES[self]

    @property
    def position_kind(self) -> GanZhi:
        """该关系作用于天干还是地支。"""
        return _RELATION_POSITIONS[self]


class RelationQualifier(MetaphysicalSymbol):
    """关系的细分说明，目前主要用于刑。"""

    WU_EN_ZHI_XING = (0, "无恩之刑")
    SHI_SHI_ZHI_XING = (1, "恃势之刑")
    WU_LI_ZHI_XING = (2, "无礼之刑")
    ZI_XING = (3, "自刑")


class PillarMatchPattern(MetaphysicalSymbol):
    """同一对柱位的整柱匹配，保留独立的干、支关系。"""

    SAME_GANZHI = (0, "干支相同")
    STEM_BRANCH_COMBINATION = (1, "天合地合")
    STEM_BRANCH_CLASH = (2, "天冲地冲")


class RelationBaseline(StrEnum):
    """加入本层前的有效范围。natal 表示以原局四柱整体为基准。"""

    NATAL = "natal"
    MAJOR = "major"
    FLOW_YEAR = "flow_year"
    FLOW_MONTH = "flow_month"
    FLOW_DAY = "flow_day"


class RelationChangeKind(StrEnum):
    COMPLETED = "completed"
    EXPANDED = "expanded"


_RELATION_TYPES: dict[RelationPattern, RelationType] = {
    RelationPattern.TIANGAN_CHONG: RelationType.CHONG,
    RelationPattern.TIANGAN_WU_HE: RelationType.HE,
    RelationPattern.DIZHI_XIANG_XING: RelationType.XING,
    RelationPattern.DIZHI_LIU_CHONG: RelationType.CHONG,
    RelationPattern.DIZHI_LIU_HE: RelationType.HE,
    RelationPattern.DIZHI_LIU_HAI: RelationType.HAI,
    RelationPattern.DIZHI_LIU_PO: RelationType.PO,
    RelationPattern.DIZHI_SAN_HE: RelationType.HE,
    RelationPattern.DIZHI_SAN_HUI: RelationType.HUI,
    RelationPattern.DIZHI_SAN_XING: RelationType.XING,
    RelationPattern.DIZHI_ZI_XING: RelationType.XING,
    RelationPattern.DIZHI_BAN_HE: RelationType.HE,
    RelationPattern.DIZHI_GONG_HE: RelationType.HE,
}

_RELATION_POSITIONS: dict[RelationPattern, GanZhi] = {
    RelationPattern.TIANGAN_CHONG: GanZhi.TIANGAN,
    RelationPattern.TIANGAN_WU_HE: GanZhi.TIANGAN,
    RelationPattern.DIZHI_XIANG_XING: GanZhi.DIZHI,
    RelationPattern.DIZHI_LIU_CHONG: GanZhi.DIZHI,
    RelationPattern.DIZHI_LIU_HE: GanZhi.DIZHI,
    RelationPattern.DIZHI_LIU_HAI: GanZhi.DIZHI,
    RelationPattern.DIZHI_LIU_PO: GanZhi.DIZHI,
    RelationPattern.DIZHI_SAN_HE: GanZhi.DIZHI,
    RelationPattern.DIZHI_SAN_HUI: GanZhi.DIZHI,
    RelationPattern.DIZHI_SAN_XING: GanZhi.DIZHI,
    RelationPattern.DIZHI_ZI_XING: GanZhi.DIZHI,
    RelationPattern.DIZHI_BAN_HE: GanZhi.DIZHI,
    RelationPattern.DIZHI_GONG_HE: GanZhi.DIZHI,
}
