"""原局与岁运共用的干支组合。按位置枚举，同字在不同柱位分别参与。"""

from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations
from typing import Literal, cast, get_args

from ..entities.ganzhi import Dizhi, SixtyJiazi, Tiangan
from ..entities.pillars import FourPillars
from ..entities.wuxing import Wuxing
from .analysis_enums import GanZhi
from .relation_models import RelationPattern, RelationQualifier
from .serialization import Serializable, Symbol, value_config, when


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

# 关系参与者可以是任意柱位，动态关系的计算终点只允许以下五层。
RelationScope = Literal[
    PillarPosition.MAJOR,
    PillarPosition.FLOW_YEAR,
    PillarPosition.FLOW_MONTH,
    PillarPosition.FLOW_DAY,
    PillarPosition.FLOW_HOUR,
]


def relation_scope(value: PillarPosition | str) -> RelationScope:
    position = PillarPosition(value)
    if position not in get_args(RelationScope):
        raise ValueError("through must be MAJOR or a flow position")
    return cast(RelationScope, position)


@dataclass(frozen=True, slots=True)
class RelationParticipant(Serializable):
    """一个参与关系的柱位及对应的天干或地支。同字不同柱位分别保留。"""

    position: PillarPosition
    value: Symbol[Tiangan] | Symbol[Dizhi]


_TRIPLES = {RelationPattern.DIZHI_SAN_HE, RelationPattern.DIZHI_SAN_HUI, RelationPattern.DIZHI_SAN_XING}
_PARTIAL = {RelationPattern.DIZHI_BAN_HE, RelationPattern.DIZHI_GONG_HE}


def _symbol_type(pattern: RelationPattern) -> type[Tiangan] | type[Dizhi]:
    return Tiangan if pattern.position_kind == GanZhi.TIANGAN else Dizhi


@dataclass(frozen=True, slots=True)
class Relation(Serializable):
    """干支组合。element 表示相关五行，不判定成化。仅半合和拱合记录缺支。"""

    __pydantic_config__ = value_config(
        *(
            when(
                "pattern",
                str(pattern),
                participants={
                    "minItems": 3 if pattern in _TRIPLES else 2,
                    "maxItems": 9 if pattern == RelationPattern.DIZHI_ZI_XING else (3 if pattern in _TRIPLES else 2),
                    "items": {"properties": {"value": {"enum": [str(x) for x in _symbol_type(pattern)]}}},
                    "uniqueItems": True,
                },
                missing_branch={"type": "string" if pattern in _PARTIAL else "null"},
            )
            for pattern in RelationPattern
        )
    )
    pattern: Symbol[RelationPattern]
    participants: tuple[RelationParticipant, ...]
    element: Symbol[Wuxing] | None = None
    qualifier: Symbol[RelationQualifier] | None = None
    missing_branch: Symbol[Dizhi] | None = None

    def __post_init__(self) -> None:
        kind = _symbol_type(self.pattern)
        if (self.pattern in _PARTIAL) != (self.missing_branch is not None):
            raise ValueError("missing_branch must be set exactly for a partial combination")
        if self.pattern != RelationPattern.DIZHI_ZI_XING and len(self.participants) != (
            3 if self.pattern in _TRIPLES else 2
        ):
            raise ValueError("participant count does not match pattern")
        if not all(isinstance(p.value, kind) for p in self.participants):
            raise ValueError("participants must match the relation's stem or branch kind")
        if len(set(self.positions)) != len(self.participants) or len(self.participants) < 2:
            raise ValueError("a relation requires at least two distinct positions")

    @property
    def positions(self) -> tuple[PillarPosition, ...]:
        return tuple(p.position for p in self.participants)

    @property
    def values(self) -> tuple[Tiangan | Dizhi, ...]:
        return tuple(p.value for p in self.participants)

    @property
    def name(self) -> str:
        return str(self.pattern)


@dataclass(frozen=True, slots=True)
class FlowRelations(Serializable):
    """按 through 指定的末层重新计算，排除纯原局关系。"""

    through: RelationScope
    events: tuple[Relation, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "through", relation_scope(self.through))


def dynamic_relations(
    natal: FourPillars,
    major: SixtyJiazi | None,
    year: SixtyJiazi,
    *,
    through: RelationScope,
    month: SixtyJiazi | None = None,
    day: SixtyJiazi | None = None,
    hour: SixtyJiazi | None = None,
) -> tuple[Relation, ...]:
    # 必须在选定范围内重新求组合。加入流月后，原有半合或拱合可能变成三合。
    columns = dict(zip(NATAL_POSITIONS, natal, strict=True))
    for pos, value in (
        (PillarPosition.MAJOR, major),
        (PillarPosition.FLOW_YEAR, year),
        (PillarPosition.FLOW_MONTH, month),
        (PillarPosition.FLOW_DAY, day),
        (PillarPosition.FLOW_HOUR, hour),
    ):
        if value is not None:
            columns[pos] = value
        if pos == through:
            break
    events = find_relations(
        {pos: col.gan for pos, col in columns.items()}, {pos: col.zhi for pos, col in columns.items()}
    )
    return tuple(e for e in events if any(p.position not in NATAL_POSITIONS for p in e.participants))


def _participants(
    positions: tuple[PillarPosition, ...], values: tuple[Tiangan | Dizhi, ...]
) -> tuple[RelationParticipant, ...]:
    return tuple(RelationParticipant(p, v) for p, v in zip(positions, values, strict=True))


def find_relations(
    stems: dict[PillarPosition, Tiangan],
    branches: dict[PillarPosition, Dizhi],
) -> tuple[Relation, ...]:
    """合只给对应五行。完整三合优先于同组半合和拱合。"""
    events: list[Relation] = []
    for pair in combinations(stems, 2):
        stem_values = (stems[pair[0]], stems[pair[1]])
        stem_set = frozenset(stem_values)
        if stem_set in _TIANGAN_CHONG:
            events.append(Relation(RelationPattern.TIANGAN_CHONG, _participants(pair, stem_values)))
        if stem_set in _TIANGAN_HE:
            events.append(
                Relation(RelationPattern.TIANGAN_WU_HE, _participants(pair, stem_values), _TIANGAN_HE[stem_set])
            )

    present = set(branches.values())
    for pair in combinations(branches, 2):
        values = (branches[pair[0]], branches[pair[1]])
        key = frozenset(values)
        if key in _DIZHI_PAIR_XING:
            events.append(
                Relation(RelationPattern.DIZHI_XIANG_XING, _participants(pair, values), qualifier=_DIZHI_PAIR_XING[key])
            )
        if values[0].is_chong(values[1]):
            events.append(Relation(RelationPattern.DIZHI_LIU_CHONG, _participants(pair, values)))
        if key in _DIZHI_LIUHE:
            events.append(Relation(RelationPattern.DIZHI_LIU_HE, _participants(pair, values), _DIZHI_LIUHE[key]))
        if key in _DIZHI_HAI:
            events.append(Relation(RelationPattern.DIZHI_LIU_HAI, _participants(pair, values)))
        if key in _DIZHI_PO:
            events.append(Relation(RelationPattern.DIZHI_LIU_PO, _participants(pair, values)))
        if key in _PARTIAL_SANHE:
            missing, element = _PARTIAL_SANHE[key]
            if missing not in present:
                # 子午卯酉为三合的中神。缺中神为拱合，含中神为半合。
                kind = RelationPattern.DIZHI_GONG_HE if missing.num % 3 == 0 else RelationPattern.DIZHI_BAN_HE
                events.append(Relation(kind, _participants(pair, values), element, missing_branch=missing))

    for triple in combinations(branches, 3):
        group = tuple(branches[pos] for pos in triple)
        key = frozenset(group)
        if key in _DIZHI_SANHE:
            events.append(Relation(RelationPattern.DIZHI_SAN_HE, _participants(triple, group), _DIZHI_SANHE[key]))
        if key in _DIZHI_SANHUI:
            events.append(Relation(RelationPattern.DIZHI_SAN_HUI, _participants(triple, group), _DIZHI_SANHUI[key]))
        if key in _DIZHI_SANXING:
            events.append(
                Relation(RelationPattern.DIZHI_SAN_XING, _participants(triple, group), qualifier=_DIZHI_SANXING[key])
            )
    for target in _DIZHI_SELF_XING:
        matched = tuple(pos for pos, branch in branches.items() if branch == target)
        if len(matched) >= 2:
            events.append(
                Relation(
                    RelationPattern.DIZHI_ZI_XING,
                    tuple(RelationParticipant(pos, target) for pos in matched),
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
