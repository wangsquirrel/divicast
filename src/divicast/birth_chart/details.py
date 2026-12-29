"""Python 盘面值。原局和岁运都用原局日干取十神、星运。"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field

from ..entities.daemon import Daemon
from ..entities.ganzhi import CangganType, Dizhi, Nayin, Shishen, SixtyJiazi, Tiangan, TwelveZhangsheng
from ..entities.misc import Gender
from ..entities.pillars import FourPillars
from ..entities.trigram import Trigram
from ..entities.wuxing import Wuxing, YinYang
from .daemon import ShenshaHit, collect_shensha
from .local_time import UTC8, CivilDateTime, TimeContext
from .relations import NATAL_POSITIONS, PillarMatch, PillarPosition, Relation, column_relations, find_pillar_matches
from .rules import LifeStageMethod
from .serialization import Serializable, Symbol, computed_property, value_config, when
from .terms import SeasonalState, SolarMonth, solar_month

if TYPE_CHECKING:
    from .birth import BirthChart


@dataclass(frozen=True, slots=True)
class HiddenStem(Serializable):
    """按本气、中气、余气排列的单个藏干及其属性。"""

    stem: Symbol[Tiangan]
    role: Symbol[CangganType]
    ten_god: Symbol[Shishen]

    @computed_property
    def element(self) -> Symbol[Wuxing]:
        return self.stem.wuxing

    @computed_property
    def yinyang(self) -> Symbol[YinYang]:
        return self.stem.yinyang


@dataclass(frozen=True, slots=True)
class PillarDetails(Serializable):
    """原局和岁运共用的完整单柱。十神、星运以原局日主为参照，自坐以本柱天干为参照。"""

    ganzhi: Symbol[SixtyJiazi]
    ten_god: Symbol[Shishen]
    hidden_stems: Annotated[tuple[HiddenStem, ...], Field(min_length=1, max_length=3)]
    day_master_stage: Symbol[TwelveZhangsheng]
    self_stage: Symbol[TwelveZhangsheng]

    @computed_property
    def gan(self) -> Symbol[Tiangan]:
        return self.ganzhi.gan

    @computed_property
    def zhi(self) -> Symbol[Dizhi]:
        return self.ganzhi.zhi

    @computed_property
    def gan_element(self) -> Symbol[Wuxing]:
        return self.gan.wuxing

    @computed_property
    def zhi_element(self) -> Symbol[Wuxing]:
        return self.zhi.wuxing

    @computed_property
    def gan_yinyang(self) -> Symbol[YinYang]:
        return self.gan.yinyang

    @computed_property
    def zhi_yinyang(self) -> Symbol[YinYang]:
        return self.zhi.yinyang

    @property
    def main_stem(self) -> HiddenStem:
        return self.hidden_stems[0]

    @computed_property
    def nayin(self) -> Symbol[Nayin]:
        return self.ganzhi.get_nayin()

    @computed_property
    def xun(self) -> Symbol[SixtyJiazi]:
        return SixtyJiazi(Tiangan.Jia, self.zhi.next(-self.gan.num))

    @computed_property
    def xun_void(
        self,
    ) -> Annotated[tuple[Symbol[Dizhi], Symbol[Dizhi]], Field(json_schema_extra={"uniqueItems": True})]:
        return self.ganzhi.get_kongwang()

    def __str__(self) -> str:
        return str(self.ganzhi)


def life_stage(stem: Tiangan, branch: Dizhi, method: LifeStageMethod) -> TwelveZhangsheng:
    if method == LifeStageMethod.TEN_STEMS:
        return stem.get_twelve_zhangsheng(branch)
    # 五行顺行，水土同生申。借用相应阳干的十二长生顺序。
    representative = {
        Wuxing.Wood: Tiangan.Jia,
        Wuxing.Fire: Tiangan.Bing,
        Wuxing.Earth: Tiangan.Ren,
        Wuxing.Metal: Tiangan.Geng,
        Wuxing.Water: Tiangan.Ren,
    }
    return representative[stem.wuxing].get_twelve_zhangsheng(branch)


@lru_cache(maxsize=1200)
def describe(pillar: SixtyJiazi, master: Tiangan, method: LifeStageMethod) -> PillarDetails:
    if not isinstance(pillar, SixtyJiazi) or not isinstance(master, Tiangan):
        raise TypeError("expected a SixtyJiazi and Tiangan")
    # 键只有六十甲子、十个日干与两种规则。缓存中没有命盘、时间或可变藏干对象。
    return PillarDetails(
        pillar,
        master.get_shishen(pillar.gan),
        tuple(HiddenStem(c.gan, c.canggan_type, master.get_shishen(c.gan)) for c in pillar.zhi.canggan()),
        life_stage(master, pillar.zhi, method),
        life_stage(pillar.gan, pillar.zhi, method),
    )


@dataclass(frozen=True, slots=True)
class StemMatch(Serializable):
    """一处明干和同五行藏干的匹配，exact 表示天干同字。"""

    stem_position: PillarPosition
    stem: Symbol[Tiangan]
    branch_position: PillarPosition
    branch: Symbol[Dizhi]
    hidden: HiddenStem

    @computed_property
    def exact(self) -> bool:
        return self.stem == self.hidden.stem


@dataclass(frozen=True, slots=True)
class ElementCount(Serializable):
    """一个五行分别统计明干、地支和藏干。visible 只计明干和地支。"""

    element: Symbol[Wuxing]
    stems: int
    branches: int
    hidden_stems: int
    state: SeasonalState

    @computed_property
    def visible(self) -> int:
        return self.stems + self.branches


@dataclass(frozen=True, slots=True)
class BirthInfo(Serializable):
    """出生记录及时间口径，term_day 是当前节气的第几历日，从 1 起。"""

    __pydantic_config__ = value_config(
        when("time_mode", "normalized", time_context={"type": "null"}),
        when("time_mode", "local", time_context={"type": "object"}),
    )
    at: CivilDateTime
    gender: Symbol[Gender]
    time_mode: Literal["normalized", "local"]
    time_context: TimeContext | None
    lunar_date: str
    zodiac: str
    constellation: str
    term_day: Annotated[int, Field(ge=1)]

    def __post_init__(self) -> None:
        if (self.time_context is None) != (self.time_mode == "normalized"):
            raise ValueError("time_context must match time_mode")
        if self.time_context is not None:
            self.time_context.check_instant(self.at)
        elif self.at.tzinfo is not None:
            raise ValueError("normalized birth must be naive")


@dataclass(frozen=True, slots=True)
class PillarGroup(Serializable):
    """年、月、日、时四个柱位的明细，按此顺序遍历。"""

    year: PillarDetails
    month: PillarDetails
    day: PillarDetails
    hour: PillarDetails

    def __str__(self) -> str:
        return " ".join(map(str, self))

    def __iter__(self) -> Iterator[PillarDetails]:
        return iter((self.year, self.month, self.day, self.hour))

    @classmethod
    def describe(cls, pillars: FourPillars, master: Tiangan, method: LifeStageMethod) -> PillarGroup:
        return cls(*(describe(p, master, method) for p in pillars))


@dataclass(frozen=True, slots=True, kw_only=True)
class FourPillarDetails(Serializable):
    pillars: PillarGroup
    solar_month: SolarMonth

    @property
    def year(self) -> PillarDetails:
        return self.pillars.year

    @property
    def month(self) -> PillarDetails:
        return self.pillars.month

    @property
    def day(self) -> PillarDetails:
        return self.pillars.day

    @property
    def hour(self) -> PillarDetails:
        return self.pillars.hour


@dataclass(frozen=True, slots=True, kw_only=True)
class NatalDetails(FourPillarDetails):
    """原局数据。神煞按查法保留全部命中，关系只在原局四柱内求取。"""

    taiyuan: Symbol[SixtyJiazi]
    taixi: Symbol[SixtyJiazi]
    shengong: Symbol[SixtyJiazi]
    minggong: Symbol[SixtyJiazi] | Symbol[Dizhi] | None
    minggua: Symbol[Trigram] | None
    roots: tuple[StemMatch, ...]
    elements: Annotated[tuple[ElementCount, ...], Field(min_length=5, max_length=5)]
    shensha: tuple[ShenshaHit, ...]
    relations: tuple[Relation, ...]
    pillar_matches: tuple[PillarMatch, ...]

    @computed_property
    def day_master(self) -> Symbol[Tiangan]:
        return self.day.gan

    @property
    def exposures(self) -> tuple[StemMatch, ...]:
        """原局全部同字透干，包含日干。"""
        return tuple(match for match in self.roots if match.exact)

    @property
    def void_hits(self) -> tuple[ShenshaHit, ...]:
        return tuple(hit for hit in self.shensha if hit.star == Daemon.Kongwang)


def build_natal(chart: BirthChart) -> NatalDetails:
    rules = chart.rules
    columns = PillarGroup.describe(chart.pillars, chart.pillars.day.gan, rules.life_stage)
    solar = solar_month(
        chart._solar_time,
        columns.month.zhi,
        UTC8 if chart.time_context else None,
        rules.month_commander,
        rules.season,
        microsecond=chart.birth_datetime.microsecond,
    )
    by_position = dict(zip(NATAL_POSITIONS, columns, strict=True))
    roots = tuple(
        StemMatch(stem_pos, source.gan, branch_pos, target.zhi, hidden)
        for stem_pos, source in by_position.items()
        for branch_pos, target in by_position.items()
        for hidden in target.hidden_stems
        if hidden.stem.wuxing == source.gan.wuxing
    )
    elements = tuple(
        ElementCount(
            element,
            sum(col.gan.wuxing == element for col in columns),
            sum(col.zhi.wuxing == element for col in columns),
            sum(h.stem.wuxing == element for col in columns for h in col.hidden_stems),
            solar.state_of(element),
        )
        for element in Wuxing
    )
    ganzhi = dict(zip(NATAL_POSITIONS, chart.pillars, strict=True))
    return NatalDetails(
        pillars=columns,
        solar_month=solar,
        taiyuan=chart._calc_taiyuan(),
        taixi=SixtyJiazi.parse(chart._bazi.get_fetal_breath().get_name()),
        minggong=chart._calc_minggong(),
        shengong=SixtyJiazi.parse(chart._bazi.get_body_sign().get_name()),
        minggua=chart._calc_minggua(),
        roots=roots,
        elements=elements,
        shensha=collect_shensha(chart.pillars, chart.gender, rules.tianyi, rules.sanqi),
        relations=column_relations(ganzhi),
        pillar_matches=find_pillar_matches(ganzhi),
    )
