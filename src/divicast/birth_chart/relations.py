"""原局与岁运共用的干支组合。按位置枚举，同字在不同柱位分别参与。"""

from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations
from typing import Literal, cast, get_args

from ..entities.branch_relations import (
    DIZHI_HAI,
    DIZHI_LIUHE,
    DIZHI_PO,
    DIZHI_SANHE,
    DIZHI_SELF_XING,
    PARTIAL_SANHE,
)
from ..entities.ganzhi import Dizhi, SixtyJiazi, Tiangan
from ..entities.pillars import FourPillars
from ..entities.wuxing import Wuxing
from .analysis_enums import GanZhi
from .relation_models import (
    PillarMatchPattern,
    RelationBaseline,
    RelationChangeKind,
    RelationPattern,
    RelationQualifier,
)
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
_PARTIAL = (RelationPattern.DIZHI_BAN_HE, RelationPattern.DIZHI_GONG_HE)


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
class PillarMatchParticipant(Serializable):
    """整柱匹配的参与柱位及其完整干支。"""

    position: PillarPosition
    value: Symbol[SixtyJiazi]


def _match_pattern(left: SixtyJiazi, right: SixtyJiazi) -> PillarMatchPattern | None:
    if left == right:
        return PillarMatchPattern.SAME_GANZHI
    stems = frozenset((left.gan, right.gan))
    if stems in _TIANGAN_HE and frozenset((left.zhi, right.zhi)) in DIZHI_LIUHE:
        return PillarMatchPattern.STEM_BRANCH_COMBINATION
    if stems in _TIANGAN_CHONG and left.zhi.is_chong(right.zhi):
        return PillarMatchPattern.STEM_BRANCH_CLASH
    return None


@dataclass(frozen=True, slots=True)
class PillarMatch(Serializable):
    """两柱干支相同、天合地合或天冲地冲。"""

    __pydantic_config__ = value_config({"properties": {"participants": {"uniqueItems": True}}})
    pattern: Symbol[PillarMatchPattern]
    participants: tuple[PillarMatchParticipant, PillarMatchParticipant]

    def __post_init__(self) -> None:
        left, right = self.participants
        if left.position == right.position or _match_pattern(left.value, right.value) != self.pattern:
            raise ValueError("pillar match requires two distinct positions matching the specified pattern")

    @property
    def name(self) -> str:
        return str(self.pattern)

    @property
    def positions(self) -> tuple[PillarPosition, PillarPosition]:
        return self.participants[0].position, self.participants[1].position

    @property
    def values(self) -> tuple[SixtyJiazi, SixtyJiazi]:
        return self.participants[0].value, self.participants[1].value


@dataclass(frozen=True, slots=True)
class RelationChange(Serializable):
    """加入一个柱位后，原有半合、拱合补齐为三合，或自刑增加参与柱。"""

    __pydantic_config__ = value_config(
        when(
            "kind",
            RelationChangeKind.COMPLETED.value,
            before={"properties": {"pattern": {"enum": list(map(str, _PARTIAL))}}},
            after={"properties": {"pattern": {"const": str(RelationPattern.DIZHI_SAN_HE)}}},
        ),
        when(
            "kind",
            RelationChangeKind.EXPANDED.value,
            before={"properties": {"pattern": {"const": str(RelationPattern.DIZHI_ZI_XING)}}},
            after={
                "properties": {
                    "pattern": {"const": str(RelationPattern.DIZHI_ZI_XING)},
                    "participants": {"minItems": 3},
                }
            },
        ),
    )
    kind: RelationChangeKind
    before: Relation
    after: Relation

    def __post_init__(self) -> None:
        if self.before.participants != self.after.participants[:-1]:
            raise ValueError("a relation change must preserve previous participants and add one position")
        added = self.after.participants[-1]
        if self.kind == RelationChangeKind.COMPLETED:
            if (
                self.before.pattern not in _PARTIAL
                or self.after.pattern != RelationPattern.DIZHI_SAN_HE
                or self.before.missing_branch != added.value
                or self.before.element != self.after.element
            ):
                raise ValueError("completed requires the missing branch of a partial combination")
        elif (
            self.kind != RelationChangeKind.EXPANDED
            or self.before.pattern != RelationPattern.DIZHI_ZI_XING
            or self.after.pattern != RelationPattern.DIZHI_ZI_XING
            or len(set(self.after.values)) != 1
        ):
            raise ValueError("expanded requires another participant in the same self-punishment")


@dataclass(frozen=True, slots=True)
class RelationComparison(Serializable):
    """与上一有效计算层级比较，普通新增关系由 FlowRelations.direct 读取。"""

    against: RelationBaseline
    changes: tuple[RelationChange, ...]


_BASELINES = {
    PillarPosition.MAJOR: (RelationBaseline.NATAL,),
    PillarPosition.FLOW_YEAR: (RelationBaseline.NATAL, RelationBaseline.MAJOR),
    PillarPosition.FLOW_MONTH: (RelationBaseline.FLOW_YEAR,),
    PillarPosition.FLOW_DAY: (RelationBaseline.FLOW_MONTH,),
    PillarPosition.FLOW_HOUR: (RelationBaseline.FLOW_DAY,),
}


@dataclass(frozen=True, slots=True)
class FlowRelations(Serializable):
    """计算至 through 的全部动态关系。comparison 只比较最后加入的一层。"""

    __pydantic_config__ = value_config(
        when("comparison", None, events={"maxItems": 0}, pillar_matches={"maxItems": 0}),
        *(
            when("through", scope.value, comparison={"properties": {"against": {"enum": [b.value for b in bases]}}})
            for scope, bases in _BASELINES.items()
        ),
    )

    through: RelationScope
    events: tuple[Relation, ...]
    pillar_matches: tuple[PillarMatch, ...] = ()
    comparison: RelationComparison | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "through", relation_scope(self.through))
        if self.comparison is None:
            if self.events or self.pillar_matches:
                raise ValueError("an inactive layer cannot contain dynamic relations")
        elif self.comparison.against not in _BASELINES[self.through]:
            raise ValueError("comparison must use the preceding active layer")
        elif any(change.after not in self.direct for change in self.comparison.changes):
            raise ValueError("a changed combination must belong to this layer's direct events")

    @property
    def direct(self) -> tuple[Relation, ...]:
        return tuple(event for event in self.events if self.through in event.positions)

    @property
    def background(self) -> tuple[Relation, ...]:
        return tuple(event for event in self.events if self.through not in event.positions)

    @property
    def direct_matches(self) -> tuple[PillarMatch, ...]:
        return tuple(match for match in self.pillar_matches if self.through in match.positions)

    @property
    def background_matches(self) -> tuple[PillarMatch, ...]:
        return tuple(match for match in self.pillar_matches if self.through not in match.positions)


def find_pillar_matches(columns: dict[PillarPosition, SixtyJiazi]) -> tuple[PillarMatch, ...]:
    matches = []
    for (p, left), (q, right) in combinations(columns.items(), 2):
        pattern = _match_pattern(left, right)
        if pattern is not None:
            matches.append(PillarMatch(pattern, (PillarMatchParticipant(p, left), PillarMatchParticipant(q, right))))
    return tuple(matches)


def column_relations(columns: dict[PillarPosition, SixtyJiazi]) -> tuple[Relation, ...]:
    return find_relations(
        {pos: col.gan for pos, col in columns.items()}, {pos: col.zhi for pos, col in columns.items()}
    )


def _changes(
    previous: tuple[Relation, ...], current: tuple[Relation, ...], through: RelationScope
) -> tuple[RelationChange, ...]:
    # 按柱位顺序枚举，新加入的柱一定排在最后。同字出现在多个位置时，分别匹配原有组合。
    eligible = {
        e.participants: e for e in previous if e.pattern in _PARTIAL or e.pattern == RelationPattern.DIZHI_ZI_XING
    }
    changes = []
    for event in current:
        if event.participants[-1].position != through:
            continue
        if event.pattern == RelationPattern.DIZHI_SAN_HE:
            kind = RelationChangeKind.COMPLETED
        elif event.pattern == RelationPattern.DIZHI_ZI_XING:
            kind = RelationChangeKind.EXPANDED
        else:
            continue
        before = eligible.get(event.participants[:-1])
        if before is not None:
            changes.append(RelationChange(kind, before, event))
    return tuple(changes)


def dynamic_relations(
    natal: FourPillars,
    major: SixtyJiazi | None,
    year: SixtyJiazi | None = None,
    *,
    through: RelationScope,
    month: SixtyJiazi | None = None,
    day: SixtyJiazi | None = None,
    hour: SixtyJiazi | None = None,
) -> FlowRelations:
    """原局、实际大运、流年、流月、流日、流时依次加入。童限没有大运柱。"""
    through = relation_scope(through)
    layers = {
        PillarPosition.MAJOR: major,
        PillarPosition.FLOW_YEAR: year,
        PillarPosition.FLOW_MONTH: month,
        PillarPosition.FLOW_DAY: day,
        PillarPosition.FLOW_HOUR: hour,
    }
    added = layers[through]
    if added is None:
        if through == PillarPosition.MAJOR:
            return FlowRelations(through, ())
        raise ValueError(f"missing pillar for {through}")
    columns = dict(zip(NATAL_POSITIONS, natal, strict=True))
    against = RelationBaseline.NATAL
    for pos, value in layers.items():
        if pos == through:
            break
        if value is None:
            if pos != PillarPosition.MAJOR:
                raise ValueError(f"missing pillar for {pos}")
            continue
        columns[pos] = value
        against = RelationBaseline(pos.value)

    # 比较前保留纯原局事件，否则原局半合被补齐时会丢失 before。
    previous = column_relations(columns)
    columns[through] = added
    current = column_relations(columns)
    comparison = RelationComparison(against, _changes(previous, current, through))
    return FlowRelations(
        through=through,
        events=tuple(e for e in current if any(p not in NATAL_POSITIONS for p in e.positions)),
        pillar_matches=tuple(
            m for m in find_pillar_matches(columns) if any(p not in NATAL_POSITIONS for p in m.positions)
        ),
        comparison=comparison,
    )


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
        if key in DIZHI_LIUHE:
            events.append(Relation(RelationPattern.DIZHI_LIU_HE, _participants(pair, values), DIZHI_LIUHE[key]))
        if key in DIZHI_HAI:
            events.append(Relation(RelationPattern.DIZHI_LIU_HAI, _participants(pair, values)))
        if key in DIZHI_PO:
            events.append(Relation(RelationPattern.DIZHI_LIU_PO, _participants(pair, values)))
        if key in PARTIAL_SANHE:
            missing, element = PARTIAL_SANHE[key]
            if missing not in present:
                # 子午卯酉为三合的中神。缺中神为拱合，含中神为半合。
                kind = RelationPattern.DIZHI_GONG_HE if missing.num % 3 == 0 else RelationPattern.DIZHI_BAN_HE
                events.append(Relation(kind, _participants(pair, values), element, missing_branch=missing))

    for triple in combinations(branches, 3):
        group = tuple(branches[pos] for pos in triple)
        key = frozenset(group)
        if key in DIZHI_SANHE:
            events.append(Relation(RelationPattern.DIZHI_SAN_HE, _participants(triple, group), DIZHI_SANHE[key]))
        if key in _DIZHI_SANHUI:
            events.append(Relation(RelationPattern.DIZHI_SAN_HUI, _participants(triple, group), _DIZHI_SANHUI[key]))
        if key in _DIZHI_SANXING:
            events.append(
                Relation(RelationPattern.DIZHI_SAN_XING, _participants(triple, group), qualifier=_DIZHI_SANXING[key])
            )
    for target in _SELF_XING_ORDER:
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


_SELF_XING_ORDER = tuple(sorted(DIZHI_SELF_XING, key=lambda branch: branch.num))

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
