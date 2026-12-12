"""原局与岁运共用的干支组合。按位置枚举，同字在不同柱位分别参与。"""

from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations

from ..entities.ganzhi import Dizhi, Tiangan
from ..entities.wuxing import Wuxing
from .relation_models import RelationPattern, RelationQualifier


class PillarPosition(StrEnum):
    YEAR = "year"
    MONTH = "month"
    DAY = "day"
    HOUR = "hour"
    MAJOR = "major"
    FLOW_YEAR = "flow_year"
    FLOW_MONTH = "flow_month"
    FLOW_DAY = "flow_day"
    FLOW_HOUR = "flow_hour"


NATAL_POSITIONS = (PillarPosition.YEAR, PillarPosition.MONTH, PillarPosition.DAY, PillarPosition.HOUR)


@dataclass(frozen=True, slots=True)
class Relation:
    pattern: RelationPattern
    positions: tuple[PillarPosition, ...]
    values: tuple[Tiangan | Dizhi, ...]
    element: Wuxing | None = None
    qualifier: RelationQualifier | None = None
    missing_branch: Dizhi | None = None

    @property
    def name(self) -> str:
        return str(self.pattern)


def find_relations(
    stems: dict[PillarPosition, Tiangan],
    branches: dict[PillarPosition, Dizhi],
    *,
    include_partial: bool = True,
) -> tuple[Relation, ...]:
    """合只给对应五行。完整三合优先于同组半合和拱合。"""
    events: list[Relation] = []
    for pair in combinations(stems, 2):
        stem_values = (stems[pair[0]], stems[pair[1]])
        stem_set = frozenset(stem_values)
        if stem_set in _TIANGAN_CHONG:
            events.append(Relation(RelationPattern.TIANGAN_CHONG, pair, stem_values))
        if stem_set in _TIANGAN_HE:
            events.append(Relation(RelationPattern.TIANGAN_WU_HE, pair, stem_values, _TIANGAN_HE[stem_set]))

    present = set(branches.values())
    for pair in combinations(branches, 2):
        values = (branches[pair[0]], branches[pair[1]])
        key = frozenset(values)
        if key in _DIZHI_PAIR_XING:
            events.append(Relation(RelationPattern.DIZHI_XIANG_XING, pair, values, qualifier=_DIZHI_PAIR_XING[key]))
        if values[0].is_chong(values[1]):
            events.append(Relation(RelationPattern.DIZHI_LIU_CHONG, pair, values))
        if key in _DIZHI_LIUHE:
            events.append(Relation(RelationPattern.DIZHI_LIU_HE, pair, values, _DIZHI_LIUHE[key]))
        if key in _DIZHI_HAI:
            events.append(Relation(RelationPattern.DIZHI_LIU_HAI, pair, values))
        if key in _DIZHI_PO:
            events.append(Relation(RelationPattern.DIZHI_LIU_PO, pair, values))
        if include_partial and key in _PARTIAL_SANHE:
            missing, element = _PARTIAL_SANHE[key]
            if missing not in present:
                # 子午卯酉为三合的中神。缺中神为拱合，含中神为半合。
                kind = RelationPattern.DIZHI_GONG_HE if missing.num % 3 == 0 else RelationPattern.DIZHI_BAN_HE
                events.append(Relation(kind, pair, values, element, missing_branch=missing))

    for triple in combinations(branches, 3):
        group = tuple(branches[pos] for pos in triple)
        key = frozenset(group)
        if key in _DIZHI_SANHE:
            events.append(Relation(RelationPattern.DIZHI_SAN_HE, triple, group, _DIZHI_SANHE[key]))
        if key in _DIZHI_SANHUI:
            events.append(Relation(RelationPattern.DIZHI_SAN_HUI, triple, group, _DIZHI_SANHUI[key]))
        if key in _DIZHI_SANXING:
            events.append(Relation(RelationPattern.DIZHI_SAN_XING, triple, group, qualifier=_DIZHI_SANXING[key]))
    for target in _DIZHI_SELF_XING:
        matched = tuple(pos for pos, branch in branches.items() if branch == target)
        if len(matched) >= 2:
            events.append(
                Relation(
                    RelationPattern.DIZHI_ZI_XING,
                    matched,
                    (target,) * len(matched),
                    qualifier=RelationQualifier.ZI_XING,
                )
            )
    return tuple(events)


_TIANGAN_CHONG = {
    frozenset((Tiangan.Jia, Tiangan.Geng)),
    frozenset((Tiangan.Yi, Tiangan.Xin)),
    frozenset((Tiangan.Bing, Tiangan.Ren)),
    frozenset((Tiangan.Ding, Tiangan.Gui)),
}

_TIANGAN_HE = {
    frozenset((Tiangan.Jia, Tiangan.Ji)): Wuxing.Earth,
    frozenset((Tiangan.Yi, Tiangan.Geng)): Wuxing.Metal,
    frozenset((Tiangan.Bing, Tiangan.Xin)): Wuxing.Water,
    frozenset((Tiangan.Ding, Tiangan.Ren)): Wuxing.Wood,
    frozenset((Tiangan.Wu, Tiangan.Gui)): Wuxing.Fire,
}

_DIZHI_LIUHE = {
    frozenset((Dizhi.Zi, Dizhi.Chou)): Wuxing.Earth,
    frozenset((Dizhi.Yin, Dizhi.Hai)): Wuxing.Wood,
    frozenset((Dizhi.Mou, Dizhi.Xu)): Wuxing.Fire,
    frozenset((Dizhi.Chen, Dizhi.You)): Wuxing.Metal,
    frozenset((Dizhi.Si, Dizhi.Shen)): Wuxing.Water,
    frozenset((Dizhi.Wu, Dizhi.Wei)): Wuxing.Earth,
}

_DIZHI_HAI = {
    frozenset((Dizhi.Zi, Dizhi.Wei)),
    frozenset((Dizhi.Chou, Dizhi.Wu)),
    frozenset((Dizhi.Yin, Dizhi.Si)),
    frozenset((Dizhi.Mou, Dizhi.Chen)),
    frozenset((Dizhi.Shen, Dizhi.Hai)),
    frozenset((Dizhi.You, Dizhi.Xu)),
}

_DIZHI_PO = {
    frozenset((Dizhi.Zi, Dizhi.You)),
    frozenset((Dizhi.Mou, Dizhi.Wu)),
    frozenset((Dizhi.Chen, Dizhi.Chou)),
    frozenset((Dizhi.Wei, Dizhi.Xu)),
    frozenset((Dizhi.Yin, Dizhi.Hai)),
    frozenset((Dizhi.Si, Dizhi.Shen)),
}

_DIZHI_SANHE = {
    frozenset((Dizhi.Shen, Dizhi.Zi, Dizhi.Chen)): Wuxing.Water,
    frozenset((Dizhi.Hai, Dizhi.Mou, Dizhi.Wei)): Wuxing.Wood,
    frozenset((Dizhi.Yin, Dizhi.Wu, Dizhi.Xu)): Wuxing.Fire,
    frozenset((Dizhi.Si, Dizhi.You, Dizhi.Chou)): Wuxing.Metal,
}

_DIZHI_SANHUI = {
    frozenset((Dizhi.Hai, Dizhi.Zi, Dizhi.Chou)): Wuxing.Water,
    frozenset((Dizhi.Yin, Dizhi.Mou, Dizhi.Chen)): Wuxing.Wood,
    frozenset((Dizhi.Si, Dizhi.Wu, Dizhi.Wei)): Wuxing.Fire,
    frozenset((Dizhi.Shen, Dizhi.You, Dizhi.Xu)): Wuxing.Metal,
}

_DIZHI_SANXING = {
    frozenset((Dizhi.Yin, Dizhi.Si, Dizhi.Shen)): RelationQualifier.WU_EN_ZHI_XING,
    frozenset((Dizhi.Chou, Dizhi.Wei, Dizhi.Xu)): RelationQualifier.SHI_SHI_ZHI_XING,
}

_DIZHI_PAIR_XING = {
    frozenset((Dizhi.Zi, Dizhi.Mou)): RelationQualifier.WU_LI_ZHI_XING,
}

_DIZHI_SELF_XING = {
    Dizhi.Chen,
    Dizhi.Wu,
    Dizhi.You,
    Dizhi.Hai,
}

_PARTIAL_SANHE = {group - {missing}: (missing, element) for group, element in _DIZHI_SANHE.items() for missing in group}
