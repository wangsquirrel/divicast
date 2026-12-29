"""八字标准报告 1.1。报告只组合本盘的查询结果，不持有计算器。"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, fields
from fractions import Fraction
from typing import TYPE_CHECKING, Annotated, Any, Literal, Self, TypeVar

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    WrapSerializer,
    model_serializer,
    model_validator,
)

from .. import __version__
from ..base.serialization import optional_section
from .analysis_enums import Geju
from .analysis_models import ChartAnalysis
from .details import BirthInfo, NatalDetails
from .flow import FlowData, TargetFlowDetails
from .luck import ChildhoodYear, LuckStart, MajorCycle, PeriodDetails
from .relations import FlowRelations, PillarPosition, RelationScope
from .rules import BirthChartRules
from .serialization import Exportable
from .terms import CalendarTime

if TYPE_CHECKING:
    from .birth import BirthChart


class _Report(Exportable, BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LuckReport(_Report):
    """首运、童限和指定步数的大运表。"""

    start: LuckStart
    childhood: tuple[ChildhoodYear, ...]
    major_cycles: tuple[MajorCycle, ...] = Field(min_length=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class FlowReport(FlowData):
    """目标时刻的流运和指定范围的动态关系。"""

    relations: FlowRelations

    @classmethod
    def from_flow(cls, flow: TargetFlowDetails, through: RelationScope) -> FlowReport:
        return cls(
            **{f.name: getattr(flow, f.name) for f in fields(FlowData)},
            relations=flow.relations(through),
        )


class ElementScore(_Report):
    stem_and_hidden_count: int
    score: float
    percentage: float
    balance_label: str


_Score = TypeVar("_Score")


@dataclass(frozen=True, slots=True, eq=False)
class _ScoreMap(Mapping[str, _Score]):
    """每表只有五或十项。不可变键值对支持共享缓存，也允许调用者深拷贝报告。"""

    _pairs: tuple[tuple[str, _Score], ...]

    def __getitem__(self, key: str) -> _Score:
        for name, value in self._pairs:
            if name == key:
                return value
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        return (name for name, _ in self._pairs)

    def __len__(self) -> int:
        return len(self._pairs)


_Scores = Annotated[
    Mapping[str, _Score],
    AfterValidator(lambda scores: _ScoreMap(tuple(scores.items()))),
    WrapSerializer(lambda scores, handler: handler(dict(scores))),
]


class WuxingAnalysis(_Report):
    items: _Scores[ElementScore]
    month_zhi_wuxing: str
    strongest: str
    total_score: float


class ScoredRoot(_Report):
    pillar: PillarPosition
    branch: str
    stem: str
    role: str
    score: float


class StrengthAnalysis(_Report):
    day_master_wuxing: str
    month_ling_shishen_family: str
    support_score: float
    opposition_score: float
    support_ratio: float
    day_master_has_root: bool
    day_master_root_count: int
    day_master_root_score: float
    day_master_roots: tuple[ScoredRoot, ...]
    day_master_strength: str | None


class TenGodAnalysis(_Report):
    scores: _Scores[float]
    family_scores: _Scores[float]


class FavorabilityAnalysis(_Report):
    favorable_elements: tuple[str, ...]
    unfavorable_elements: tuple[str, ...]
    useful_element: str | None
    taboo_element: str | None


class GejuAnalysis(_Report):
    candidate: Geju | None
    basis: tuple[str, ...]


def _wuxing_percentage(score: Fraction, total_score: Fraction) -> Fraction:
    return score * 100 / total_score if total_score > 0 else Fraction(0)


def _wuxing_balance_label(score: Fraction, total_score: Fraction) -> str:
    percentage = _wuxing_percentage(score, total_score)
    if percentage < 12:
        return "明显偏弱"
    if percentage < 16:
        return "偏弱"
    if percentage <= 24:
        return "均衡"
    if percentage < 30:
        return "偏旺"
    return "明显偏旺"


def _rounded(value: Fraction, digits: int) -> float:
    """在公共模型边界转为数字，保留已有 JSON 字段与小数位数。"""
    return float(round(value, digits))


class HeuristicAnalysis(_Report):
    """按需输出的启发式参考。分值反映本库权重，格局为规则筛选的候选，均不代表成格或吉凶结论。"""

    method: Literal["heuristic_scoring_v1"]
    wuxing: WuxingAnalysis
    strength: StrengthAnalysis
    ten_god: TenGodAnalysis
    favorability: FavorabilityAnalysis
    geju: GejuAnalysis

    @classmethod
    def from_analysis(cls, analysis: ChartAnalysis) -> HeuristicAnalysis:
        w, s = analysis.wuxing, analysis.strength
        f, ten = analysis.favorability, analysis.ten_god
        return cls(
            method="heuristic_scoring_v1",
            wuxing=WuxingAnalysis(
                items={
                    str(key): ElementScore(
                        stem_and_hidden_count=item.count,
                        score=_rounded(item.score, 3),
                        percentage=_rounded(_wuxing_percentage(item.score, w.total_score), 2),
                        balance_label=_wuxing_balance_label(item.score, w.total_score),
                    )
                    for key, item in w.items.items()
                },
                month_zhi_wuxing=str(w.month_zhi_wuxing),
                strongest=str(w.strongest),
                total_score=_rounded(w.total_score, 3),
            ),
            strength=StrengthAnalysis(
                day_master_wuxing=str(s.day_master_wuxing),
                month_ling_shishen_family=s.month_ling_shishen_family,
                support_score=_rounded(s.support_score, 3),
                opposition_score=_rounded(s.opposition_score, 3),
                support_ratio=_rounded(s.support_ratio, 4),
                day_master_has_root=s.day_master_has_root,
                day_master_root_count=s.day_master_root_count,
                day_master_root_score=_rounded(s.day_master_root_score, 3),
                day_master_roots=tuple(
                    ScoredRoot(
                        pillar=PillarPosition[item.pillar.name],
                        branch=str(item.branch),
                        stem=str(item.gan),
                        role=str(item.role),
                        score=_rounded(item.score, 3),
                    )
                    for item in s.day_master_roots
                ),
                day_master_strength=str(s.day_master_strength) if s.day_master_strength else None,
            ),
            ten_god=TenGodAnalysis(
                scores={str(k): _rounded(v, 3) for k, v in ten.scores.items()},
                family_scores={k: _rounded(v, 3) for k, v in ten.family_scores.items()},
            ),
            favorability=FavorabilityAnalysis(
                favorable_elements=tuple(map(str, f.favorable_elements)),
                unfavorable_elements=tuple(map(str, f.unfavorable_elements)),
                useful_element=str(f.useful_element) if f.useful_element else None,
                taboo_element=str(f.taboo_element) if f.taboo_element else None,
            ),
            geju=GejuAnalysis(candidate=analysis.geju.geju, basis=tuple(analysis.geju.basis)),
        )


def _rule_constraint(rule: str, required: dict[str, Any]) -> dict[str, Any]:
    return {
        "if": {"properties": {"rules": {"properties": {rule: {"type": "null"}}}}},
        "then": {"properties": {"natal": {"properties": required}}},
    }


class BirthChartReport(_Report):
    """带版本的输出。未请求的章节省略，章节内部有含义的 null 保留。"""

    model_config = ConfigDict(
        json_schema_extra={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "allOf": [
                _rule_constraint("minggua", {"minggua": {"type": "null"}}),
                _rule_constraint("minggong", {"minggong": {"type": "null"}}),
                _rule_constraint("month_commander", {"solar_month": {"properties": {"commander": {"type": "null"}}}}),
            ],
        }
    )
    schema_version: Literal["1.1"]
    library_version: str
    birth: BirthInfo
    rules: BirthChartRules
    natal: NatalDetails
    luck: LuckReport | None = Field(default=None, json_schema_extra=optional_section)
    flow: FlowReport | None = Field(default=None, json_schema_extra=optional_section)
    period: PeriodDetails | None = Field(default=None, json_schema_extra=optional_section)
    heuristic_analysis: HeuristicAnalysis | None = Field(default=None, json_schema_extra=optional_section)

    @model_validator(mode="after")
    def _consistent_sections(self) -> Self:
        if (self.natal.minggua is None) != (self.rules.minggua is None):
            raise ValueError("minggua disagrees with rules")
        if (self.natal.minggong is None) != (self.rules.minggong is None):
            raise ValueError("minggong disagrees with rules")
        if self.flow and ((self.flow.time_context is None) != (self.birth.time_context is None)):
            raise ValueError("flow time mode disagrees with birth")
        for month in (self.natal.solar_month, self.flow.solar_month if self.flow else None):
            if month is not None:
                method = month.commander.method if month.commander else None
                if method != (self.rules.month_commander if month.within_bounds else None):
                    raise ValueError("commander disagrees with rules or solar month")
        return self

    @model_serializer(mode="wrap")
    def _omit_unrequested(self, handler: SerializerFunctionWrapHandler):
        result = handler(self)
        for key in ("luck", "flow", "period", "heuristic_analysis"):
            if getattr(self, key) is None:
                result.pop(key, None)
        return result


def build_report(
    chart: BirthChart,
    target_dt: CalendarTime | None,
    cycle_count: int | None,
    flow_year: int | None,
    relations_through: RelationScope | None,
    *,
    include_cycle_relations: bool,
    include_month_relations: bool,
    include_analysis: bool,
) -> BirthChartReport:
    if type(include_analysis) is not bool:
        raise TypeError("include_analysis must be a bool")
    if type(include_cycle_relations) is not bool:
        raise TypeError("include_cycle_relations must be a bool")
    if type(include_month_relations) is not bool:
        raise TypeError("include_month_relations must be a bool")
    if include_cycle_relations and cycle_count is None:
        raise ValueError("include_cycle_relations requires cycle_count")
    if include_month_relations and flow_year is None:
        raise ValueError("include_month_relations requires flow_year")
    if cycle_count is not None and (type(cycle_count) is not int or cycle_count < 1):
        raise ValueError("cycle_count must be a positive integer")
    if relations_through is not None and target_dt is None:
        raise ValueError("relations_through requires target_dt")
    flow = None
    if target_dt is not None:
        through: RelationScope = PillarPosition.FLOW_MONTH if relations_through is None else relations_through
        flow = FlowReport.from_flow(chart.at(target_dt), through)
    luck = None
    if cycle_count is not None:
        timeline = chart.luck
        luck = LuckReport(
            start=timeline.start,
            childhood=timeline.childhood_years(),
            major_cycles=timeline.major_cycles(cycle_count, include_relations=include_cycle_relations),
        )
    return BirthChartReport(
        schema_version="1.1",
        library_version=__version__,
        birth=chart.birth,
        rules=chart.rules,
        natal=chart.natal,
        luck=luck,
        flow=flow,
        period=chart.luck.period(flow_year, include_month_relations=include_month_relations)
        if flow_year is not None
        else None,
        heuristic_analysis=chart.heuristic_analysis if include_analysis else None,
    )
