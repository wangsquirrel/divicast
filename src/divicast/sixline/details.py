"""六爻装卦。阴阳、纳甲和归宫决定爻值，六亲始终以本卦宫为参照。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field

from ..base.serialization import (
    Serializable,
    Symbol,
    computed_property,
    value_config,
    when,
)
from ..entities.ganzhi import Dizhi, SixtyJiazi, Tiangan, TwelveZhangsheng
from ..entities.liushen import Liushen
from ..entities.relative import Relative
from ..entities.trigram import Hexagram, Line, Trigram
from ..entities.wuxing import Wuxing, YinYang
from .casting import Position, full_name, hexagram_from_bits
from .relations import (
    BranchPoint,
    BranchRelation,
    ElementRelation,
    OriginPoint,
    Progression,
    Source,
    TransformedPoint,
    branch_relation,
    progression,
    source_constraint,
)
from .rules import EarthGrowthMethod


class PalaceStage(StrEnum):
    FIRST = "一世"
    SECOND = "二世"
    THIRD = "三世"
    FOURTH = "四世"
    FIFTH = "五世"
    PURE = "本宫"
    WANDERING = "游魂"
    RETURNING = "归魂"


class LineType(StrEnum):
    OLD_YIN = "老阴"
    YOUNG_YANG = "少阳"
    YOUNG_YIN = "少阴"
    OLD_YANG = "老阳"


@dataclass(frozen=True, slots=True)
class HexagramDetails(Serializable):
    hexagram: Symbol[Hexagram]
    upper: Symbol[Trigram]
    lower: Symbol[Trigram]
    palace: Symbol[Trigram]
    stage: PalaceStage
    types: tuple[str, ...]
    relative_palace: Symbol[Trigram]

    @computed_property
    def full_name(self) -> str:
        return full_name(self.hexagram)

    @computed_property
    def upper_wuxing(self) -> Symbol[Wuxing]:
        return self.upper.wuxing

    @computed_property
    def lower_wuxing(self) -> Symbol[Wuxing]:
        return self.lower.wuxing

    @computed_property
    def palace_wuxing(self) -> Symbol[Wuxing]:
        return self.palace.wuxing

    @computed_property
    def is_pure(self) -> bool:
        return self.stage == PalaceStage.PURE


@lru_cache(maxsize=512)
def describe(hexagram: Hexagram, relative_palace: Trigram) -> HexagramDetails:
    stage = tuple(PalaceStage)[hexagram.belongs_to_trigram_seq() - 1]
    types = []
    if hexagram.is_liuhe():
        types.append("六合卦")
    if hexagram.is_liuchong():
        types.append("六冲卦")
    if stage in (PalaceStage.WANDERING, PalaceStage.RETURNING):
        types.append(f"{stage}卦")
    return HexagramDetails(
        hexagram,
        hexagram.outside_trigram(),
        hexagram.inside_trigram(),
        hexagram.belongs_to_trigram(),
        stage,
        tuple(types),
        relative_palace,
    )


_LineSource = Literal[Source.ORIGIN, Source.TRANSFORMED, Source.HIDDEN, Source.VARIANT]


@dataclass(frozen=True, slots=True)
class LineInHexagram(Serializable):
    """本爻、完整之卦同位或伏神。只有本爻带本盘世应，伏神保留来源首卦。"""

    __pydantic_config__ = value_config(
        when("source", Source.ORIGIN, is_subject={"type": "boolean"}, is_object={"type": "boolean"}),
        *(
            when("source", source, is_subject={"type": "null"}, is_object={"type": "null"}, fushen={"type": "null"})
            for source in (Source.HIDDEN, Source.TRANSFORMED, Source.VARIANT)
        ),
    )

    position: Position
    source: _LineSource
    source_hexagram: Symbol[Hexagram]
    line: Symbol[Line]
    ganzhi: Symbol[SixtyJiazi]
    relative: Symbol[Relative]
    month: BranchRelation
    day: BranchRelation
    is_void: bool
    is_subject: bool | None = None
    is_object: bool | None = None
    fushen: Annotated[LineInHexagram | None, Field(json_schema_extra=source_constraint(Source.HIDDEN))] = None
    _point: BranchPoint = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # 每个爻只产生一个定位对象，神煞、组合和用神查询可用它找回本盘的原爻。
        object.__setattr__(self, "_point", BranchPoint(self.source, self.zhi, self.position))

    @property
    def point(self) -> BranchPoint:
        return self._point

    @computed_property
    def gan(self) -> Symbol[Tiangan]:
        return self.ganzhi.gan

    @computed_property
    def zhi(self) -> Symbol[Dizhi]:
        return self.ganzhi.zhi

    @computed_property
    def wuxing(self) -> Symbol[Wuxing]:
        return self.zhi.wuxing

    @computed_property
    def yinyang(self) -> Symbol[YinYang]:
        return YinYang.Yang if self.line == Line.YangYao else YinYang.Yin

    @computed_property
    def is_month_break(self) -> bool:
        return self.month.clash

    @computed_property
    def is_day_clash(self) -> bool:
        return self.day.clash


@dataclass(frozen=True, slots=True)
class LineChange(Serializable):
    """同位明动。back 的方向为化爻对本爻。"""

    # 完整爻由 lines 保存一次，动化只导出引向相应爻位的引用。
    origin: Annotated[LineInHexagram, Field(exclude=True)]
    transformed: Annotated[LineInHexagram, Field(exclude=True)]
    back: BranchRelation
    progression: Progression | None

    @computed_property
    def origin_point(self) -> OriginPoint:
        return self.origin.point

    @computed_property
    def transformed_point(self) -> TransformedPoint:
        return self.transformed.point

    @computed_property
    def position(self) -> Position:
        return self.origin.position

    @computed_property
    def stage(self) -> Symbol[TwelveZhangsheng]:
        return self.back.stage

    @computed_property
    def returns_generation(self) -> bool:
        return self.back.element == ElementRelation.GENERATES

    @computed_property
    def returns_restraint(self) -> bool:
        return self.back.element == ElementRelation.RESTRAINS

    @computed_property
    def fanyin(self) -> bool:
        return self.back.clash

    @computed_property
    def fuyin(self) -> bool:
        return self.back.same


@dataclass(frozen=True, slots=True)
class LinePosition(Serializable):
    """六个爻位从初至上。variant 是完整之卦同位，实际化爻另见 changes。"""

    __pydantic_config__ = value_config(
        *(
            when(
                "value",
                v,
                is_changed={"const": v in (6, 9)},
                line_type={"const": label.value},
                variant=source_constraint(Source.TRANSFORMED if v in (6, 9) else Source.VARIANT),
            )
            for v, label in enumerate(LineType, 6)
        ),
    )

    value: Annotated[int, Field(ge=6, le=9)]
    liushen: Symbol[Liushen]
    origin: Annotated[LineInHexagram, Field(json_schema_extra=source_constraint(Source.ORIGIN))]
    variant: LineInHexagram
    change: Annotated[LineChange | None, Field(exclude=True)]
    flying_to_hidden: BranchRelation | None

    @computed_property
    def position(self) -> Position:
        return self.origin.position

    @computed_property
    def line_type(self) -> LineType:
        return tuple(LineType)[self.value - 6]

    @computed_property
    def is_changed(self) -> bool:
        return self.change is not None

    @property
    def transformed(self) -> LineInHexagram | None:
        return self.change.transformed if self.change else None


_SPIRITS = tuple(Liushen)


def create_first_liushen(gan: Tiangan) -> Liushen:
    return _SPIRITS[(0, 0, 1, 1, 2, 3, 4, 4, 5, 5)[gan.num]]


def create_relative(obj: Wuxing, sub: Wuxing) -> Relative:
    # 相同、我生、我克、克我、生我。
    return (Relative.Brother, Relative.Descendant, Relative.Wife, Relative.Governer, Relative.Parent)[
        (sub.num - obj.num) % 5
    ]


# 上下卦各取三支，初爻在前。首字为内卦天干，第二字为外卦天干。
_NAJIA = {
    Trigram.Qian: ("甲壬", "子寅辰午申戌"),
    Trigram.Dui: ("丁丁", "巳卯丑亥酉未"),
    Trigram.Li: ("己己", "卯丑亥酉未巳"),
    Trigram.Zhen: ("庚庚", "子寅辰午申戌"),
    Trigram.Xun: ("辛辛", "丑亥酉未巳卯"),
    Trigram.Kan: ("戊戊", "寅辰午申戌子"),
    Trigram.Gen: ("丙丙", "辰午申戌子寅"),
    Trigram.Kun: ("乙癸", "未巳卯丑亥酉"),
}


@lru_cache(maxsize=64)
def _najia(hexagram: Hexagram) -> tuple[SixtyJiazi, ...]:
    result: list[SixtyJiazi] = []
    for half, trigram in enumerate((hexagram.inside_trigram(), hexagram.outside_trigram())):
        stems, branches = _NAJIA[trigram]
        result.extend(SixtyJiazi.parse(stems[half] + z) for z in branches[half * 3 : half * 3 + 3])
    return tuple(result)


def assemble_lines(
    values: tuple[int, ...],
    origin: HexagramDetails,
    variant: HexagramDetails,
    day: SixtyJiazi,
    month: Dizhi,
    void: tuple[Dizhi, Dizhi],
    earth: EarthGrowthMethod,
) -> tuple[LinePosition, ...]:
    palace = origin.palace
    pure = hexagram_from_bits(palace.num * 9)
    present = {x.zhi.wuxing for x in _najia(origin.hexagram)}
    subject = (1, 2, 3, 4, 5, 6, 4, 3)[origin.hexagram.belongs_to_trigram_seq() - 1]
    other = (subject + 2) % 6 + 1
    first = create_first_liushen(day.gan)

    def make_line(h: Hexagram, i: int, source: _LineSource, hidden: LineInHexagram | None = None) -> LineInHexagram:
        gz = _najia(h)[i]
        line = Line.YangYao if h.num & (1 << i) else Line.YinYao
        relative = create_relative(palace.wuxing, gz.zhi.wuxing)
        m = branch_relation(month, gz.zhi, earth)
        d = branch_relation(day.zhi, gz.zhi, earth)
        return LineInHexagram(
            i + 1,
            source,
            h,
            line,
            gz,
            relative,
            m,
            d,
            gz.zhi in void,
            is_subject=i + 1 == subject if source == Source.ORIGIN else None,
            is_object=i + 1 == other if source == Source.ORIGIN else None,
            fushen=hidden,
        )

    rows = []
    for i, value in enumerate(values):
        hidden = None
        if _najia(pure)[i].zhi.wuxing not in present:
            hidden = make_line(pure, i, Source.HIDDEN)
        orig = make_line(origin.hexagram, i, Source.ORIGIN, hidden)
        moving = value in (6, 9)
        target = make_line(variant.hexagram, i, Source.TRANSFORMED if moving else Source.VARIANT)
        change = None
        if moving:
            change = LineChange(
                orig, target, branch_relation(target.zhi, orig.zhi, earth), progression(orig.zhi, target.zhi)
            )
        fly = branch_relation(orig.zhi, hidden.zhi, earth) if hidden else None
        rows.append(LinePosition(value, _SPIRITS[(first.num + i) % 6], orig, target, change, fly))
    return tuple(rows)
