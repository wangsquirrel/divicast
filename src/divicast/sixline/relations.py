"""只记录可复核的五行、地支与动变关系，不推定成化、旺衰和吉凶。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from itertools import combinations
from typing import TYPE_CHECKING, Annotated, Any

from pydantic import Field

from ..base.serialization import (
    Serializable,
    Symbol,
    computed_property,
    value_config,
    when,
)
from ..entities.branch_relations import (
    DIZHI_HAI,
    DIZHI_LIUHE,
    DIZHI_PO,
    DIZHI_SANHE,
    DIZHI_SELF_XING,
    PARTIAL_SANHE,
)
from ..entities.ganzhi import Dizhi, TwelveZhangsheng
from ..entities.trigram import Trigram
from ..entities.wuxing import Wuxing
from .casting import Position
from .rules import EarthGrowthMethod

if TYPE_CHECKING:
    from .details import LinePosition


class ElementRelation(StrEnum):
    SAME = "比和"
    GENERATES = "生"
    RESTRAINS = "克"
    GENERATED_BY = "被生"
    RESTRAINED_BY = "被克"


class Progression(StrEnum):
    ADVANCE = "进神"
    RETREAT = "退神"


class Source(StrEnum):
    MONTH = "月建"
    DAY = "日辰"
    ORIGIN = "本爻"
    TRANSFORMED = "化爻"
    HIDDEN = "伏神"
    VARIANT = "之卦静爻同位"


class GroupKind(StrEnum):
    TRINE = "三合"
    HALF = "半合"
    ARCH = "拱合"
    PUNISHMENT = "三刑"


@dataclass(frozen=True, slots=True)
class BranchPoint(Serializable):
    """月、日没有爻位。本爻、实际化爻和伏神即使同位同支，也按来源区分。"""

    __pydantic_config__ = value_config(
        *(
            when("source", src, position={"type": "null" if src in (Source.MONTH, Source.DAY) else "integer"})
            for src in Source
        ),
    )
    source: Source
    branch: Symbol[Dizhi]
    position: Position | None = None


def source_constraint(*sources: Source) -> dict[str, Any]:
    """在引用处限定来源，保留 BranchPoint 自身支持的全部来源。"""
    allowed = {"const": sources[0]} if len(sources) == 1 else {"enum": list(sources)}
    return {"properties": {"source": allowed}}


# 限定引用的来源，不复制盘中的定位对象。
OriginPoint = Annotated[BranchPoint, Field(json_schema_extra=source_constraint(Source.ORIGIN))]
TransformedPoint = Annotated[BranchPoint, Field(json_schema_extra=source_constraint(Source.TRANSFORMED))]
_ACTUAL_SOURCES = (Source.ORIGIN, Source.TRANSFORMED, Source.HIDDEN)
ActualLinePoint = Annotated[BranchPoint, Field(json_schema_extra=source_constraint(*_ACTUAL_SOURCES))]
_GroupPoint = Annotated[
    BranchPoint, Field(json_schema_extra=source_constraint(*_ACTUAL_SOURCES, Source.MONTH, Source.DAY))
]


@dataclass(frozen=True, slots=True)
class BranchRelation(Serializable):
    """五行方向从 source 到 target。长生阶段取 target 五行在 source 地支上的位置。"""

    source: Symbol[Dizhi]
    target: Symbol[Dizhi]
    element: ElementRelation
    stage: Symbol[TwelveZhangsheng]
    same: bool
    clash: bool
    combine: bool
    harm: bool
    break_pair: bool
    punishment: bool


_LIFE_START = {
    Wuxing.Wood: Dizhi.Hai,
    Wuxing.Fire: Dizhi.Yin,
    Wuxing.Metal: Dizhi.Si,
    Wuxing.Water: Dizhi.Shen,
    Wuxing.Earth: Dizhi.Shen,
}
_PUNISHMENT = frozenset((Dizhi.Zi, Dizhi.Mou))
_TRIPLE_PUNISHMENTS = {
    frozenset((Dizhi.Yin, Dizhi.Si, Dizhi.Shen)),
    frozenset((Dizhi.Chou, Dizhi.Wei, Dizhi.Xu)),
}
_ADVANCES = frozenset(("亥子", "丑辰", "寅卯", "辰未", "巳午", "未戌", "申酉", "戌丑"))


def progression(origin: Dizhi, transformed: Dizhi) -> Progression | None:
    if f"{origin}{transformed}" in _ADVANCES:
        return Progression.ADVANCE
    if f"{transformed}{origin}" in _ADVANCES:
        return Progression.RETREAT
    return None


def element_relation(source: Wuxing, target: Wuxing) -> ElementRelation:
    if source == target:
        return ElementRelation.SAME
    if source.generate() == target:
        return ElementRelation.GENERATES
    if source.restrain() == target:
        return ElementRelation.RESTRAINS
    if target.generate() == source:
        return ElementRelation.GENERATED_BY
    return ElementRelation.RESTRAINED_BY


@lru_cache(maxsize=288)
def branch_relation(source: Dizhi, target: Dizhi, earth: EarthGrowthMethod) -> BranchRelation:
    pair = frozenset((source, target))
    start = _LIFE_START[target.wuxing]
    if target.wuxing == Wuxing.Earth and earth == EarthGrowthMethod.FIRE:
        start = Dizhi.Yin
    return BranchRelation(
        source,
        target,
        element_relation(source.wuxing, target.wuxing),
        TwelveZhangsheng.ZhangSheng.next(source.num - start.num),
        same=source == target,
        clash=source.is_chong(target),
        combine=pair in DIZHI_LIUHE,
        harm=pair in DIZHI_HAI,
        break_pair=pair in DIZHI_PO,
        punishment=pair == _PUNISHMENT or (source == target and source in DIZHI_SELF_XING),
    )


@dataclass(frozen=True, slots=True)
class LinePair(Serializable):
    first: OriginPoint
    second: OriginPoint
    relation: BranchRelation


@dataclass(frozen=True, slots=True)
class BranchGroup(Serializable):
    kind: GroupKind
    participants: Annotated[tuple[_GroupPoint, ...], Field(min_length=2, max_length=3)]
    element: Symbol[Wuxing] | None = None
    missing: Symbol[Dizhi] | None = None


_OPPOSITE_TRIGRAMS = {
    frozenset((Trigram.Qian, Trigram.Xun)),
    frozenset((Trigram.Gen, Trigram.Kun)),
    frozenset((Trigram.Kan, Trigram.Li)),
    frozenset((Trigram.Zhen, Trigram.Dui)),
}


@dataclass(frozen=True, slots=True)
class TrigramChange(Serializable):
    origin: Symbol[Trigram]
    variant: Symbol[Trigram]

    @computed_property
    def fanyin(self) -> bool:
        """卦反吟取后天方位相对，另看实际动爻的支冲。"""
        return frozenset((self.origin, self.variant)) in _OPPOSITE_TRIGRAMS

    @computed_property
    def fuyin(self) -> bool:
        """乾震互变，同位纳支相同。未变的内外卦不算伏吟。"""
        return {self.origin, self.variant} == {Trigram.Qian, Trigram.Zhen}


@dataclass(frozen=True, slots=True)
class ChartRelations(Serializable):
    pairs: Annotated[tuple[LinePair, ...], Field(min_length=15, max_length=15)]
    groups: tuple[BranchGroup, ...]
    lower: TrigramChange
    upper: TrigramChange

    @computed_property
    def fanyin(self) -> bool:
        return self.lower.fanyin and self.upper.fanyin

    @computed_property
    def fuyin(self) -> bool:
        return self.lower.fuyin and self.upper.fuyin


def _complete_group(triple: tuple[BranchPoint, ...]) -> BranchGroup | None:
    key = frozenset(p.branch for p in triple)
    if key in DIZHI_SANHE:
        return BranchGroup(GroupKind.TRINE, triple, DIZHI_SANHE[key])
    if key in _TRIPLE_PUNISHMENTS:
        return BranchGroup(GroupKind.PUNISHMENT, triple)
    return None


def _groups(points: tuple[BranchPoint, ...]) -> list[BranchGroup]:
    """在允许的参与范围内按位置枚举，同字多现分别保留。"""
    results = []
    for pair in combinations(points, 2):
        partial = PARTIAL_SANHE.get(frozenset(p.branch for p in pair))
        if partial is not None:
            missing, element = partial
            kind = GroupKind.ARCH if missing.num % 3 == 0 else GroupKind.HALF
            results.append(BranchGroup(kind, pair, element, missing))
    for triple in combinations(points, 3):
        if group := _complete_group(triple):
            results.append(group)
    return results


def branch_groups(lines: tuple[LinePosition, ...], month: Dizhi, day: Dizhi) -> tuple[BranchGroup, ...]:
    """组合仅标结构。本卦与月日同查。化爻、伏神各自查月日，禁止跨位混入静爻同位。"""
    dates = (BranchPoint(Source.MONTH, month), BranchPoint(Source.DAY, day))
    original = tuple(line.origin.point for line in lines)
    groups = [g for g in _groups(original + dates) if any(p.position for p in g.participants)]
    for base, line in zip(original, lines, strict=True):
        # 本位明动与化支可由月或日补全。两者即使同支也分别记录。
        if line.transformed is not None:
            changed = line.transformed.point
            for date in dates:
                if group := _complete_group((base, changed, date)):
                    groups.append(group)
        for extra in (line.transformed, line.origin.fushen):
            if extra is not None:
                point = extra.point
                groups.extend(g for g in _groups((point, *dates)) if point in g.participants)
    # 三合章另列初三、四上两端同动，以实际化支补全三合的结构。
    for lo, hi in ((lines[0], lines[2]), (lines[3], lines[5])):
        if lo.transformed is None or hi.transformed is None:
            continue
        for pair, other in (
            ((lo.origin, hi.origin), (lo.transformed, hi.transformed)),
            ((lo.transformed, hi.transformed), (lo.origin, hi.origin)),
        ):
            for third in other:
                members = (*pair, third)
                key = frozenset(m.zhi for m in members)
                if key in DIZHI_SANHE:
                    groups.append(BranchGroup(GroupKind.TRINE, tuple(m.point for m in members), DIZHI_SANHE[key]))
    # 只消除完整三合实际包含的两点，不按支名抹掉其他位置的半合或拱合。
    covered = {
        frozenset(pair)
        for group in groups
        if group.kind == GroupKind.TRINE
        for pair in combinations(group.participants, 2)
    }
    return tuple(g for g in groups if g.missing is None or frozenset(g.participants) not in covered)


@dataclass(frozen=True, slots=True)
class ElementMatches(Serializable):
    element: Symbol[Wuxing]
    hits: tuple[ActualLinePoint, ...]


@dataclass(frozen=True, slots=True)
class YongshenRelations(Serializable):
    """调用者指定用神五行后，按五行生克寻找各类对应爻。"""

    yongshen: ElementMatches
    yuanshen: ElementMatches
    jishen: ElementMatches
    choushen: ElementMatches

    @classmethod
    def for_element(cls, element: Wuxing, points: tuple[BranchPoint, ...]) -> YongshenRelations:
        if not isinstance(element, Wuxing):
            raise TypeError("yongshen must be a Wuxing or a chart line")

        def matches(wx: Wuxing) -> ElementMatches:
            return ElementMatches(wx, tuple(p for p in points if p.branch.wuxing == wx))

        return cls(matches(element), matches(element.next(-1)), matches(element.next(-2)), matches(element.next(-3)))
