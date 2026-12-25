"""六爻标准报告 1.0。导出已有的排盘结果，不保留起卦器或重建历史盘。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    field_serializer,
    model_serializer,
)

from .. import __version__
from ..base.serialization import (
    Exportable,
    Serializable,
    Symbol,
    optional_section,
    value_config,
    when,
)
from ..entities.ganzhi import Dizhi, SixtyJiazi
from ..entities.relative import Relative
from ..entities.wuxing import Wuxing
from ..local_time import CivilDateTime, TimeContext
from ..time_utils import CalendarConvention, TimeBasis, ZiHourRule
from .calendar import SolarMonth
from .casting import CastingRecord, MeihuaTime, Position, Positions
from .details import HexagramDetails, LineChange, LineInHexagram, LinePosition
from .relations import BranchPoint, ChartRelations, YongshenRelations
from .rules import SixLineRules
from .stars import Shensha

if TYPE_CHECKING:
    from .divinatory_symbol import DivinatorySymbol

_Branches = tuple[Symbol[Dizhi], ...]
_Casting = Annotated[CastingRecord, Field(discriminator="input_format")]


@dataclass(frozen=True, slots=True, kw_only=True)
class SixLineCalendar(Serializable):
    """起卦时间与历法依据。月日古例只给月支和日柱，外部给定的干支不推断日界。"""

    __pydantic_config__ = value_config(
        when(
            "pillar_source",
            "month_day",
            cast_at={"type": "null"},
            time_basis={"type": "null"},
            year={"type": "null"},
            month={"type": "null"},
            hour={"type": "null"},
        ),
        *(
            when(
                "pillar_source",
                source,
                solar_terms={"type": "null"},
                year_boundary={"type": "null"},
                month_boundary={"type": "null"},
                day_boundary={"type": "null"},
                zi_hour={"type": "null"},
                solar_month={"type": "null"},
                time_context={"type": "null"},
            )
            for source in ("provided", "month_day")
        ),
        *(
            when(
                "pillar_source",
                source,
                cast_at={"type": "string"},
                time_basis={"type": "string"},
                year={"type": "string"},
                month={"type": "string"},
                hour={"type": "string"},
            )
            for source in ("time", "provided")
        ),
        when(
            "pillar_source",
            "time",
            solar_terms={"type": "string"},
            year_boundary={"type": "string"},
            month_boundary={"type": "string"},
            day_boundary={"type": "string"},
            zi_hour={"type": "string"},
            solar_month={"type": "object"},
        ),
        when("time_basis", "local", time_context={"type": "object"}),
        when("time_basis", "caller_normalized_naive", time_context={"type": "null"}),
        when("time_basis", "system_clock_utc8", time_context={"type": "null"}),
    )

    cast_at: CivilDateTime | None
    time_basis: TimeBasis | Literal["local"] | None
    time_context: TimeContext | None
    pillar_source: Literal["time", "provided", "month_day"]
    year: Symbol[SixtyJiazi] | None
    month: Symbol[SixtyJiazi] | None
    day: Symbol[SixtyJiazi]
    hour: Symbol[SixtyJiazi] | None
    month_branch: Symbol[Dizhi]
    day_branch: Symbol[Dizhi]
    xun_start: Symbol[SixtyJiazi]
    kongwang: tuple[Symbol[Dizhi], Symbol[Dizhi]]
    solar_terms: Literal["tyme_UTC+08:00"] | None
    year_boundary: Literal["lichun"] | None
    month_boundary: Literal["jie"] | None
    day_boundary: Literal["00:00", "23:00"] | None
    zi_hour: ZiHourRule | None
    solar_month: SolarMonth | None

    @classmethod
    def from_chart(cls, chart: DivinatorySymbol) -> SixLineCalendar:
        pillars = chart.bazi
        convention = chart.calendar
        source: Literal["time", "provided", "month_day"]
        basis: TimeBasis | Literal["local"] | None
        if convention is not None:
            source = convention.pillar_source
            basis = convention.time_basis
        elif chart.time_context is not None:
            source, basis = "time", "local"
            convention = CalendarConvention.from_rules({"zi_hour": chart.rules.zi_hour})
        else:
            source, basis = "month_day", None
        return cls(
            cast_at=chart.cast_at,
            time_basis=basis,
            time_context=chart.time_context,
            pillar_source=source,
            year=pillars.year if pillars else None,
            month=pillars.month if pillars else None,
            day=chart.day,
            hour=pillars.hour if pillars else None,
            month_branch=chart.month_branch,
            day_branch=chart.day_branch,
            xun_start=chart.xun_start,
            kongwang=chart.kongwang,
            solar_terms=convention.solar_terms if convention else None,
            year_boundary=convention.year_boundary if convention else None,
            month_boundary=convention.month_boundary if convention else None,
            day_boundary=convention.day_boundary if convention else None,
            zi_hour=convention.zi_hour if convention else None,
            solar_month=chart.solar_month,
        )


@dataclass(frozen=True, slots=True)
class BodyDetails(Serializable):
    """月卦身、床帐、香闺的候选支及其在本卦中的实际落位。世身单独取位。"""

    guashen: Symbol[Dizhi]
    guashen_positions: Positions
    shi_body_position: Position
    chuangzhang: _Branches
    chuangzhang_positions: Positions
    xianggui: _Branches
    xianggui_positions: Positions


@dataclass(frozen=True, slots=True)
class YongshenSelection(Serializable):
    """按五行查询时 selected 为空。按具体爻查询时保留本爻、化爻或伏神的来源。"""

    selected: BranchPoint | None
    relations: YongshenRelations


class SixLineReport(Exportable, BaseModel):
    """六爻标准报告。六个爻位从初到上，changes 只含明动。"""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "if": {"properties": {"casting": {"properties": {"input_format": {"const": "meihua_time"}}}}},
            "then": {"required": ["meihua"]},
            "else": {"not": {"required": ["meihua"]}},
        },
    )

    schema_version: Literal["1.0"]
    library_version: str
    casting: _Casting
    line_values: tuple[Annotated[int, Field(ge=6, le=9)], ...] = Field(min_length=6, max_length=6)
    meihua: MeihuaTime | None = Field(default=None, json_schema_extra=optional_section)
    rules: SixLineRules
    calendar: SixLineCalendar
    origin: HexagramDetails
    variant: HexagramDetails
    subject_position: Position
    object_position: Position
    intervening_positions: tuple[Position, Position]
    moving_positions: Positions
    lines: tuple[LinePosition, ...] = Field(min_length=6, max_length=6)
    changes: tuple[LineChange, ...] = Field(max_length=6)
    missing_relatives: tuple[Symbol[Relative], ...]
    transformed_missing_relatives: tuple[Symbol[Relative], ...]
    body: BodyDetails
    shensha: tuple[Shensha, ...]
    relations: ChartRelations
    yongshen: YongshenSelection | None = Field(default=None, json_schema_extra=optional_section)

    @field_serializer("casting", mode="wrap")
    def _serialize_casting(self, value: _Casting, handler: SerializerFunctionWrapHandler, info: SerializationInfo):
        # Pydantic 2.11 may fall back to untyped enum tuples when projecting a tagged union.
        # Project with the concrete record's adapter so a partial result uses the same encoding.
        if info.include is None and info.exclude is None:
            return handler(value)
        return value._adapter().dump_python(
            value,
            mode="json" if info.mode_is_json() else "python",
            include=cast(Any, info.include),
            exclude=cast(Any, info.exclude),
            by_alias=info.by_alias,
            exclude_none=info.exclude_none,
            exclude_defaults=info.exclude_defaults,
            exclude_unset=info.exclude_unset,
        )

    @model_serializer(mode="wrap")
    def _omit_unrequested(self, handler: SerializerFunctionWrapHandler):
        result = handler(self)
        for section in ("meihua", "yongshen"):
            if getattr(self, section) is None:
                result.pop(section, None)
        return result


def build_report(
    chart: DivinatorySymbol,
    yongshen: Wuxing | LineInHexagram | LinePosition | BranchPoint | None,
) -> SixLineReport:
    selection = None
    if yongshen is not None:
        relations = chart.for_yongshen(yongshen)
        if isinstance(yongshen, LinePosition):
            yongshen = yongshen.origin
        point = yongshen.point if isinstance(yongshen, LineInHexagram) else yongshen
        selection = YongshenSelection(point if isinstance(point, BranchPoint) else None, relations)

    body = BodyDetails(
        chart.guashen,
        chart.guashen_positions,
        chart.shi_body_position,
        tuple(chart.chuangzhang),
        chart.chuangzhang_positions,
        tuple(chart.xianggui),
        chart.xianggui_positions,
    )
    first, second = chart.intervening_lines
    return SixLineReport(
        schema_version="1.0",
        library_version=__version__,
        casting=chart.casting,
        line_values=chart.line_values,
        meihua=chart.meihua,
        rules=chart.rules,
        calendar=SixLineCalendar.from_chart(chart),
        origin=chart.origin,
        variant=chart.variant,
        subject_position=chart.subject.position,
        object_position=chart.object.position,
        intervening_positions=(first.position, second.position),
        moving_positions=chart.moving_positions,
        lines=chart.lines,
        changes=chart.changes,
        missing_relatives=chart.missing_relatives,
        transformed_missing_relatives=chart.transformed_missing_relatives,
        body=body,
        shensha=chart.shensha,
        relations=chart.relations,
        yongshen=selection,
    )
